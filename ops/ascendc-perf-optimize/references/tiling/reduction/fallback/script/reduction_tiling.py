"""
Reduction Tiling Algorithm — Fallback Reference Implementation.

Covers: ReduceSum, ReduceMax, Softmax, LayerNorm, ArgMax.
Supports: Axis collapse → AR/ARA mode routing → FullLoad/ColSplit/RowSplit.
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
VECTOR_REG_WIDTH = 256           # vector register width (bits)
A0_TILE_BASE_FP32 = 64           # minimal A0 alignment (FP32 = 256/32)
A0_TILE_BASE_FP16 = 128          # minimal A0 alignment (FP16 = 256/16)
REPEAT_MAX = 255                 # Reduce API repeatTimes上限


@dataclass
class ReductionTilingData:
    """Reduction tiling output."""

    # Problem shape after collapse
    mode: str = "AR"                     # "AR" or "ARA"
    sub_mode: str = "FullLoad"            # "FullLoad" / "ColSplit" / "RowSplit"
    A1: int = 1                          # outer A axis
    R: int = 0                           # reduce axis
    A0: int = 1                          # inner A axis (ARA only)

    # Multi-core
    core_num: int = 0
    used_core_num: int = 0
    tiles_per_core: int = 0

    # UB split
    tile_a0_len: int = 0                 # A0 inner split size (ARA)
    r_chunk_size: int = 0                # R chunk size (ColSplit/RowSplit)
    ub_former: int = 0                   # UB elements per tile
    row_per_loop: int = 0                # rows per UB loop (ARA)

    # tmpBuffer
    tmp_buf_size: int = 0

    # Branch flags
    is_full_load: bool = True
    use_pattern_ra: bool = False         # Pattern::Reduce::RA
    enable_group_reduce: bool = False
    enable_welford: bool = False
    enable_dichotomy: bool = False
    with_index: bool = False

    # Workspace (Group Reduce)
    workspace_size: int = 0

    dtype: str = "fp32"
    dtype_bytes: int = 4

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "sub_mode": self.sub_mode,
            "A1": self.A1, "R": self.R, "A0": self.A0,
            "core_num": self.core_num,
            "tile_a0_len": self.tile_a0_len,
            "r_chunk_size": self.r_chunk_size,
            "ub_former": self.ub_former,
            "row_per_loop": self.row_per_loop,
            "tmp_buf_size": self.tmp_buf_size,
            "is_full_load": self.is_full_load,
            "use_pattern_ra": self.use_pattern_ra,
            "enable_group_reduce": self.enable_group_reduce,
            "workspace_size": self.workspace_size,
        }


# ---------------------------------------------------------------------------
# Step 0: Axis collapse — flatten shape into A/R alternating sequence
# ---------------------------------------------------------------------------

def collapse_axes(
    shape: List[int],
    axes: List[int],
) -> Tuple[List[int], List[str]]:
    """
    Collapse N-d shape + axes into A/R alternating sequence.

    Returns: (collapsed_dims, type_tags) where type_tags[i] ∈ {"A", "R"}
    """
    rank = len(shape)
    # Mark each axis as A (keep) or R (reduce)
    is_reduce = [False] * rank
    for ax in axes:
        is_reduce[ax] = True

    # Remove redundant axes (size=1 and memory-contiguous)
    # Simplification: keep all for now, merge neighbors

    # Merge adjacent same-type axes
    merged_dims = [shape[0]]
    merged_tags = ["R" if is_reduce[0] else "A"]

    for i in range(1, rank):
        tag = "R" if is_reduce[i] else "A"
        if tag == merged_tags[-1]:
            merged_dims[-1] *= shape[i]
        else:
            merged_dims.append(shape[i])
            merged_tags.append(tag)

    return merged_dims, merged_tags


# ---------------------------------------------------------------------------
# Step 1: Mode routing — AR vs ARA
# ---------------------------------------------------------------------------

def route_mode(
    collapsed_dims: List[int],
    collapsed_tags: List[str],
) -> Tuple[str, int, int, int]:
    """
    Determine AR vs ARA mode from collapsed axes.

    Returns: (mode, A1, R, A0)
      - AR mode: (A1, R) with A0=1
      - ARA mode: (A1, R, A0)
    """
    n = len(collapsed_dims)
    if n == 1:
        if collapsed_tags[0] == "R":
            # All-reduce: reshape as (1, R)
            return "AR", 1, collapsed_dims[0], 1
        else:
            raise ValueError("Single axis must be reduce axis")

    # Find first R
    r_idx = None
    for i, tag in enumerate(collapsed_tags):
        if tag == "R":
            r_idx = i
            break

    if r_idx is None:
        raise ValueError("No reduce axis found")

    if r_idx == n - 1:
        # R is the last axis → AR mode
        A1 = 1
        for i in range(r_idx):
            A1 *= collapsed_dims[i]
        return "AR", A1, collapsed_dims[r_idx], 1
    elif r_idx == 0:
        # R is the first axis → ARA mode (A1=1)
        A0 = 1
        for i in range(r_idx + 1, n):
            A0 *= collapsed_dims[i]
        return "ARA", 1, collapsed_dims[r_idx], A0
    else:
        # R in middle → ARA mode
        A1 = 1
        for i in range(r_idx):
            A1 *= collapsed_dims[i]
        A0 = 1
        for i in range(r_idx + 1, n):
            A0 *= collapsed_dims[i]
        return "ARA", A1, collapsed_dims[r_idx], A0


# ---------------------------------------------------------------------------
# Step 2: tmpBufSize calculation
# ---------------------------------------------------------------------------

def calc_tmp_buf_size(r_length_align: int, type_size: int) -> int:
    """Calculate sharedTmpBuffer size for Reduce API."""
    per_repeat = VECTOR_REG_WIDTH // (type_size * 8)  # e.g. 64 for FP32
    per_block = 32 // type_size                         # e.g. 8 for FP32
    repeats = (r_length_align + per_repeat - 1) // per_repeat
    tmp_buf = ((repeats + per_block - 1) // per_block) * per_block * type_size
    return max(tmp_buf, 4096)


# ---------------------------------------------------------------------------
# Step 3: AR mode tiling
# ---------------------------------------------------------------------------

def tiling_ar(
    A1: int, R: int,
    dtype_bytes: int,
    ub_size: int,
    core_num: int,
) -> ReductionTilingData:
    """
    AR mode: A0=1, R is the innermost axis, use Level 2 Reduce API.

    Two sub-modes: FullLoad (R fits in UB) vs ColSplit (R needs chunking).
    """
    # FullLoad threshold: 2DB*R*dtype + 2DB*1*dtype + tmpBuf ≤ UB
    tmp_buf = calc_tmp_buf_size(R, dtype_bytes)
    # 2 * R * sizeof(dtype) + 2 * 32 + tmpBuf ≤ ubSize
    overhead = 2 * 32 + tmp_buf  # output double buffer (32B) + tmpBuf
    r_max = (ub_size - overhead) // (2 * dtype_bytes)
    r_max = min(r_max, REPEAT_MAX)
    r_max = max(r_max, 1)

    is_full_load = R <= r_max

    # Multi-core: split along A1
    rows_per_core = math.ceil(A1 / core_num)
    used_cores = math.ceil(A1 / rows_per_core) if rows_per_core > 0 else 1
    tail_core_rows = A1 % rows_per_core
    if tail_core_rows == 0 and A1 > 0:
        tail_core_rows = rows_per_core

    if is_full_load:
        return ReductionTilingData(
            mode="AR", sub_mode="FullLoad",
            A1=A1, R=R, A0=1,
            core_num=core_num, used_core_num=used_cores,
            tiles_per_core=rows_per_core,
            ub_former=R,
            tmp_buf_size=tmp_buf,
            is_full_load=True,
            use_pattern_ra=False,
            dtype_bytes=dtype_bytes,
        )
    else:
        # ColSplit: chunk along R
        # chunkCols = max elements that fit in UB for 1 row
        chunk_overhead = 32 + 32 + tmp_buf  # inQueue + outQueue + chunkResult + tmpBuf
        chunk_cols = (ub_size - chunk_overhead) // dtype_bytes
        chunk_cols = min(chunk_cols, R)

        return ReductionTilingData(
            mode="AR", sub_mode="ColSplit",
            A1=A1, R=R, A0=1,
            core_num=core_num, used_core_num=used_cores,
            tiles_per_core=rows_per_core,
            r_chunk_size=chunk_cols,
            ub_former=chunk_cols,
            tmp_buf_size=tmp_buf,
            is_full_load=False,
            use_pattern_ra=False,
            dtype_bytes=dtype_bytes,
        )


# ---------------------------------------------------------------------------
# Step 4: ARA mode tiling
# ---------------------------------------------------------------------------

def tiling_ara(
    A1: int, R: int, A0: int,
    dtype_bytes: int,
    ub_size: int,
    core_num: int,
) -> ReductionTilingData:
    """
    ARA mode: A0 > 1, R is not the innermost axis.
    Uses Pattern::Reduce::RA.
    """
    a0_tile_base = A0_TILE_BASE_FP32 if dtype_bytes == 4 else A0_TILE_BASE_FP16

    tmp_buf = calc_tmp_buf_size(R * a0_tile_base, dtype_bytes)

    # FullLoad threshold: 2*R*a0TileBase*sizeof + 2*a0TileBase*sizeof + tmpBuf ≤ ubSize
    overhead = 2 * a0_tile_base * dtype_bytes + tmp_buf
    r_max = (ub_size - overhead) // (2 * a0_tile_base * dtype_bytes)
    r_max = min(r_max, REPEAT_MAX)
    r_max = max(r_max, 1)

    is_full_load = R <= r_max

    if is_full_load:
        # FullLoad: all R rows fit in UB
        # A0Inner = min(UB容量约束, A0维度约束, 多核均衡约束)
        ub_per_tile = 2 * R * a0_tile_base * dtype_bytes + tmp_buf
        fixed_overhead_cost = 2 * a0_tile_base * dtype_bytes + tmp_buf
        factor_max = (ub_size - fixed_overhead_cost) // ub_per_tile if ub_per_tile > 0 else 0
        factor_max = max(factor_max, 1)

        a0_factor_max = (A0 + a0_tile_base - 1) // a0_tile_base
        total_tiles_max = A1 * a0_factor_max
        a0_inner_max = (total_tiles_max + core_num - 1) // core_num if core_num > 0 else 1

        a0_inner = min(a0_inner_max, factor_max, a0_factor_max)
        a0_inner = max(a0_inner, 1)

        tile_a0_len = a0_inner * a0_tile_base

        # Multi-core
        a0_outer = (A0 + tile_a0_len - 1) // tile_a0_len
        total_tiles = A1 * a0_outer
        tiles_per_core = (total_tiles + core_num - 1) // core_num
        used_cores = (total_tiles + tiles_per_core - 1) // tiles_per_core if tiles_per_core > 0 else 1

        return ReductionTilingData(
            mode="ARA", sub_mode="FullLoad",
            A1=A1, R=R, A0=A0,
            core_num=core_num, used_core_num=used_cores,
            tiles_per_core=tiles_per_core,
            tile_a0_len=tile_a0_len,
            ub_former=tile_a0_len,
            row_per_loop=R,
            tmp_buf_size=tmp_buf,
            is_full_load=True,
            use_pattern_ra=True,
            dtype_bytes=dtype_bytes,
        )
    else:
        # RowSplit: only r < R rows fit in UB at a time
        r_per_loop = max(r_max, 1)
        r_chunks = math.ceil(R / r_per_loop)

        a0_tile_align = a0_tile_base
        tile_a0_len = min(A0, a0_tile_align * ((ub_size - tmp_buf) // (2 * r_per_loop * a0_tile_align * dtype_bytes)))
        tile_a0_len = max(tile_a0_len, a0_tile_base)

        a0_outer = (A0 + tile_a0_len - 1) // tile_a0_len
        total_tiles = A1 * a0_outer
        tiles_per_core = (total_tiles + core_num - 1) // core_num
        used_cores = (total_tiles + tiles_per_core - 1) // tiles_per_core if tiles_per_core > 0 else 1

        return ReductionTilingData(
            mode="ARA", sub_mode="RowSplit",
            A1=A1, R=R, A0=A0,
            core_num=core_num, used_core_num=used_cores,
            tiles_per_core=tiles_per_core,
            tile_a0_len=tile_a0_len,
            r_chunk_size=r_per_loop,
            row_per_loop=r_per_loop,
            tmp_buf_size=tmp_buf,
            is_full_load=False,
            use_pattern_ra=True,
            dtype_bytes=dtype_bytes,
        )


# ---------------------------------------------------------------------------
# Step 5: Group Reduce (R跨核)
# ---------------------------------------------------------------------------

def check_group_reduce(
    R: int, A_dims_product: int,
    ub_size: int, dtype_bytes: int, core_num: int,
) -> Tuple[bool, int, int]:
    """
    Check if Group Reduce is needed: R too large for single core,
    and A dims are too small for multi-core parallelism.

    Returns: (enable, workspace_size, group_r)
    """
    # Simplified threshold: if R can't fit in UB and core_num > A_dims_product
    max_r_single_core = (ub_size - 4096) // (2 * dtype_bytes)
    if R <= max_r_single_core:
        return False, 0, 1

    if A_dims_product >= core_num:
        return False, 0, 1  # A can provide enough parallelism

    # Group Reduce: split R among cores
    group_r = min(core_num, R // max_r_single_core + 1)
    workspace_size = core_num * 256 * 4  # partial results buffer (simplified)
    return True, workspace_size, group_r


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def compute_reduction_tiling(
    shape: List[int],
    axes: List[int],
    dtype: str = "fp32",
    op_type: str = "sum",            # sum, max, mean, var, argmax ...
    ub_size: int = 248 * 1024,           # DAV_3510: 248KB
    core_num: int = 64,                  # DAV_3510 Vec: 64 AI Cores
    extra_flags: Optional[dict] = None,
) -> ReductionTilingData:
    """
    Compute reduction tiling.

    Args:
        shape: Input tensor shape
        axes: Reduction axes (0-indexed), e.g. [1,2] for keepdims=False on axes 1,2
        dtype: Data type
        op_type: Reduction operation type
        ub_size: Unified Buffer size in bytes
        core_num: Available AI Core count
        extra_flags: Optional dict with:
          - force_group_reduce: bool
          - force_welford: bool
          - force_dichotomy: bool
          - with_index: bool

    Returns:
        ReductionTilingData
    """
    dtype_map = {"fp16": 2, "float16": 2, "bf16": 2, "bfloat16": 2,
                 "fp32": 4, "float32": 4, "float": 4}
    dtype_bytes = dtype_map.get(dtype, 4)

    extra = extra_flags or {}

    # Step 0: Axis collapse
    collapsed_dims, collapsed_tags = collapse_axes(shape, axes)

    # Step 1: Route mode
    mode, A1, R, A0 = route_mode(collapsed_dims, collapsed_tags)

    # Step 2: Compute tiling based on mode
    if mode == "AR":
        result = tiling_ar(A1, R, dtype_bytes, ub_size, core_num)
    else:
        result = tiling_ara(A1, R, A0, dtype_bytes, ub_size, core_num)

    # Step 3: Check for algorithm variants
    # Group Reduce
    A_product = 1
    for i, tag in enumerate(collapsed_tags):
        if tag == "A":
            A_product *= collapsed_dims[i]

    enable_gr, ws_size, group_r = check_group_reduce(
        R, A_product, ub_size, dtype_bytes, core_num
    )
    if extra.get("force_group_reduce", False) or enable_gr:
        result.enable_group_reduce = True
        result.workspace_size = ws_size

    # Welford Online: for var/std with split mode
    if op_type in ("var", "std") and not result.is_full_load:
        result.enable_welford = extra.get("force_welford", True)

    # Dichotomy: for precision-sensitive sum
    if op_type == "sum" and extra.get("force_dichotomy", False):
        result.enable_dichotomy = True

    # With-index: for argmax/argmin
    if op_type in ("argmax", "argmin") or extra.get("with_index", False):
        result.with_index = True

    result.dtype = dtype
    result.dtype_bytes = dtype_bytes
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import json

    # Example 1: ReduceSum on axis=0, shape=[1000, 256]
    tiling = compute_reduction_tiling(
        shape=[1000, 256], axes=[0], dtype="fp32",
    )
    print("=== ReduceSum([1000,256], axis=0) ===")
    print(json.dumps(tiling.to_dict(), indent=2))

    # Example 2: ReduceMax with ARA mode
    tiling2 = compute_reduction_tiling(
        shape=[2, 100, 4], axes=[1], dtype="fp32",
    )
    print("\n=== ReduceMax([2,100,4], axis=1) ===")
    print(json.dumps(tiling2.to_dict(), indent=2))
