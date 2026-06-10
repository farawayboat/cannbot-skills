"""
Sort Tiling Algorithm — Fallback Reference Implementation.

Covers: Top-K Sort with M-way merge sort.
Patterns: A (single-core) / B (multi-core one-level merge) / C (multi-core two-level merge).
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
M = 4                          # M-way merge (MrgSort API constant)
PROPOSAL_SIZE = 8              # proposal format: 4B value + 4B index
TOPK_SORT_NUM = 32             # Sort API alignment granularity
PROPOSAL_FACTOR = 4            # proposal size factor
DEFAULT_TILE_SIZE = 4096       # empirically optimal tile size


@dataclass
class SortTilingData:
    """Sort tiling output."""

    # Problem
    N: int                       # total element count
    K: int                       # Top-K value
    dtype: str = "fp16"
    dtype_bytes: int = 2

    # Routing
    pattern: str = "A"           # "A" | "B" | "C"
    tile_size: int = 0          # elements per tile
    total_tiles: int = 0         # total tile count
    core_num: int = 0            # actual cores used

    # Per-core parameters
    tiles_per_core: int = 0      # tiles per core (= S_c for Pattern C)
    elements_per_core: int = 0   # elements per core (= E_c)
    front_core_tiles: int = 0    # tile count for first (coreNum-1) cores
    last_core_tiles: int = 0     # tile count for last core
    last_tile_size: int = 0      # last tile may be partial

    # Merge parameters
    merge_rounds_phase2: int = 0     # ceil(log_M(S_c))
    merge_rounds_phase3: int = 0     # ceil(log_M(coreNum)) - 1
    once_max_merge: int = 0          # max elements per merge batch (Phase 2/3)
    once_max_output: int = 0         # max elements per output batch (Phase 4)

    # Workspace
    workspace_bytes: int = 0

    # UB budget
    ub_size: int = 0
    sort_bytes_per_elem: int = 0    # Phase 1: ~34B (fp16) / ~32B (fp32)
    merge_bytes_per_elem: int = 64   # Phase 2/3: 2*M*8B = 64B
    output_bytes_per_elem: int = 0   # Phase 4: varies by dtype

    def to_dict(self) -> dict:
        return {
            "N": self.N, "K": self.K, "dtype": self.dtype,
            "pattern": self.pattern,
            "tile_size": self.tile_size,
            "total_tiles": self.total_tiles,
            "core_num": self.core_num,
            "tiles_per_core": self.tiles_per_core,
            "elements_per_core": self.elements_per_core,
            "front_core_tiles": self.front_core_tiles,
            "last_core_tiles": self.last_core_tiles,
            "last_tile_size": self.last_tile_size,
            "merge_rounds_phase2": self.merge_rounds_phase2,
            "merge_rounds_phase3": self.merge_rounds_phase3,
            "once_max_merge": self.once_max_merge,
            "once_max_output": self.once_max_output,
            "workspace_bytes": self.workspace_bytes,
        }


# ---------------------------------------------------------------------------
# Step 1: Calculate tile_size from UB constraints
# ---------------------------------------------------------------------------

def calc_sort_bytes_per_elem(dtype: str) -> int:
    """
    Per-element UB cost for Phase 1 sort operation.

    For FP16: sizeof(dtype) + sizeof(float) + sizeof(uint32) + PROPOSAL_SIZE
              + concatTmpPerElem + sortTmpPerElem
              ≈ 2 + 4 + 4 + 8 + 8 + 8 = 34B
    For FP32: sizeof(float) + sizeof(uint32) + PROPOSAL_SIZE
              + concatTmpPerElem + sortTmpPerElem
              ≈ 4 + 4 + 8 + 8 + 8 = 32B (no Cast needed)
    """
    dtype_sizes = {"fp16": 2, "bf16": 2, "fp32": 4, "float": 4}
    dsize = dtype_sizes.get(dtype, 2)

    if dsize <= 2:
        # Need Cast to float
        return dsize + 4 + 4 + PROPOSAL_SIZE + 8 + 8  # ≈ 34
    else:
        # No Cast needed
        return dsize + 4 + PROPOSAL_SIZE + 8 + 8      # ≈ 32


def calc_merge_bytes_per_elem() -> int:
    """Phase 2/3 merge: 2 * M * 8B = 64B."""
    return 2 * M * PROPOSAL_SIZE  # 64


def calc_output_bytes_per_elem(dtype: str) -> int:
    """
    Phase 4 output: 2*M*8B (merge I/O) + M*(4B value + 4B index + sizeof(dtype))
    """
    dsize_map = {"fp16": 2, "bf16": 2, "fp32": 4, "float": 4}
    dsize = dsize_map.get(dtype, 2)
    return 2 * M * PROPOSAL_SIZE + M * (4 + 4 + dsize)


def calc_tile_size(ub_size: int, dtype: str) -> int:
    """
    Calculate tile_size from UB capacity.

    tileSize = floor(ubSize / sortBytesPerElem / 32) * 32
    Engineering optimum: typically 4096.
    """
    sort_bpe = calc_sort_bytes_per_elem(dtype)
    theoretical = (ub_size // sort_bpe // TOPK_SORT_NUM) * TOPK_SORT_NUM
    # Use engineering optimum if it's within limits
    return min(DEFAULT_TILE_SIZE, theoretical)


# ---------------------------------------------------------------------------
# Step 2: Pattern routing
# ---------------------------------------------------------------------------

def route_pattern(
    N: int,
    tile_size: int,
    core_num: int,
) -> Tuple[str, int, int]:
    """
    Route to Pattern A / B / C based on N vs tile_size * core_num.

    Returns: (pattern, total_tiles, elements_per_core)
    """
    tile_product = tile_size * core_num

    if N <= tile_size:
        return "A", 1, N

    total_tiles = math.ceil(N / tile_size)

    if N <= tile_product:
        return "B", total_tiles, total_tiles * tile_size // core_num + tile_size

    return "C", total_tiles, 0  # E_c calculated separately for Pattern C


# ---------------------------------------------------------------------------
# Step 3: Pattern C — tile distribution
# ---------------------------------------------------------------------------

def calc_pattern_c_tiling(
    N: int,
    tile_size: int,
    core_num: int,
) -> Tuple[int, int, int, int, int]:
    """
    Pattern C: distribute tiles across cores for two-level merge.

    Returns: (total_tiles, front_core_tiles, last_core_tiles, used_cores, last_tile_size)
    """
    total_tiles = math.ceil(N / tile_size)
    front_core_tiles = math.ceil(total_tiles / core_num)
    used_cores = math.ceil(total_tiles / front_core_tiles)
    last_core_tiles = total_tiles - (used_cores - 1) * front_core_tiles
    last_tile_size = N - tile_size * (total_tiles - 1)

    return total_tiles, front_core_tiles, last_core_tiles, used_cores, last_tile_size


# ---------------------------------------------------------------------------
# Step 4: Workspace calculation
# ---------------------------------------------------------------------------

def calc_workspace_size(
    elements_per_core: int,
    used_cores: int,
) -> int:
    """
    Workspace for two-level merge sort.

    Double-buffered per-core proposal space, 32B aligned.
    """
    ws_per_core = ((elements_per_core * PROPOSAL_SIZE * 2 + 31) // 32) * 32
    return used_cores * ws_per_core


# ---------------------------------------------------------------------------
# Step 5: Merge batch sizes
# ---------------------------------------------------------------------------

def calc_batch_sizes(
    ub_size: int,
    dtype: str,
) -> Tuple[int, int]:
    """
    Calculate onceMaxElements for merge (Phase 2/3) and output (Phase 4).

    Returns: (once_max_merge, once_max_output)
    """
    merge_bpe = calc_merge_bytes_per_elem()
    output_bpe = calc_output_bytes_per_elem(dtype)

    once_max_merge = (ub_size // merge_bpe // TOPK_SORT_NUM) * TOPK_SORT_NUM
    once_max_output = (ub_size // output_bpe // TOPK_SORT_NUM) * TOPK_SORT_NUM

    return once_max_merge, once_max_output


# ---------------------------------------------------------------------------
# Step 6: Merge rounds
# ---------------------------------------------------------------------------

def calc_merge_rounds(S_c: int, core_num: int) -> Tuple[int, int]:
    """
    Calculate merge rounds for Phase 2 and Phase 3.

    Phase 2: intra-core merge → ceil(log_M(S_c))
    Phase 3: inter-core merge → ceil(log_M(core_num)) - 1 (last round by Phase 4)

    Returns: (phase2_rounds, phase3_rounds)
    """
    if S_c <= 0:
        return 0, 0
    p2 = math.ceil(math.log(max(S_c, 2), M))
    p3 = max(0, math.ceil(math.log(max(core_num, 2), M)) - 1)
    return p2, p3


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def compute_sort_tiling(
    N: int,
    K: int,
    dtype: str = "fp16",
    ub_size: int = 248 * 1024,           # DAV_3510: 248KB
    core_num: int = 64,                  # DAV_3510 Vec: 64 AI Cores
) -> SortTilingData:
    """
    Compute sort (Top-K) tiling.

    Args:
        N: Total element count
        K: Top-K value (number of largest elements to return)
        dtype: Data type
        ub_size: Unified Buffer size in bytes
        core_num: Available AI Core count

    Returns:
        SortTilingData with all tiling parameters
    """
    dtype_map = {"fp16": 2, "float16": 2, "bf16": 2, "bfloat16": 2,
                 "fp32": 4, "float32": 4, "float": 4}
    dtype_bytes = dtype_map.get(dtype, 2)
    sort_bpe = calc_sort_bytes_per_elem(dtype)

    # Step 1: Tile size
    tile_size = calc_tile_size(ub_size, dtype)

    # Step 2: Pattern routing
    pattern, total_tiles, _ = route_pattern(N, tile_size, core_num)
    tile_product = tile_size * core_num

    # Initialize result
    result = SortTilingData(
        N=N, K=K, dtype=dtype, dtype_bytes=dtype_bytes,
        ub_size=ub_size,
        sort_bytes_per_elem=sort_bpe,
        merge_bytes_per_elem=calc_merge_bytes_per_elem(),
        output_bytes_per_elem=calc_output_bytes_per_elem(dtype),
        tile_size=tile_size,
        total_tiles=total_tiles,
    )

    if pattern == "A":
        result.core_num = 1
        result.tiles_per_core = 1
        result.elements_per_core = N
        result.front_core_tiles = 1
        result.last_core_tiles = 1
        result.last_tile_size = N
        result.merge_rounds_phase2 = 0
        result.merge_rounds_phase3 = 0
        result.pattern = "A"

    elif pattern == "B":
        result.core_num = min(core_num, total_tiles)
        result.tiles_per_core = 1
        result.elements_per_core = tile_size
        result.front_core_tiles = 1
        result.last_core_tiles = 1
        result.last_tile_size = N - (total_tiles - 1) * tile_size
        result.merge_rounds_phase2 = 0
        result.merge_rounds_phase3 = math.ceil(math.log(max(total_tiles, 2), M)) - 1
        result.pattern = "B"

    else:  # Pattern C
        total_tiles, front_core_tiles, last_core_tiles, used_cores, last_tile_size = \
            calc_pattern_c_tiling(N, tile_size, core_num)

        elements_per_core = front_core_tiles * tile_size
        S_c = front_core_tiles  # tiles per core (for non-last cores)

        p2_rounds, p3_rounds = calc_merge_rounds(S_c, used_cores)

        once_max_merge, once_max_output = calc_batch_sizes(ub_size, dtype)

        workspace_bytes = calc_workspace_size(elements_per_core, used_cores)

        result.core_num = used_cores
        result.tiles_per_core = S_c
        result.elements_per_core = elements_per_core
        result.front_core_tiles = front_core_tiles
        result.last_core_tiles = last_core_tiles
        result.last_tile_size = last_tile_size
        result.total_tiles = total_tiles
        result.merge_rounds_phase2 = p2_rounds
        result.merge_rounds_phase3 = p3_rounds
        result.once_max_merge = once_max_merge
        result.once_max_output = once_max_output
        result.workspace_bytes = workspace_bytes
        result.pattern = "C"

    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import json

    # Example: Pattern C — 500K elements, Top-100
    tiling = compute_sort_tiling(N=500000, K=100, dtype="fp16")
    print("=== Sort(N=500000, K=100, fp16) ===")
    print(json.dumps(tiling.to_dict(), indent=2))

    # Example: Pattern B — 50K elements
    tiling2 = compute_sort_tiling(N=50000, K=50, dtype="fp16")
    print("\n=== Sort(N=50000, K=50, fp16) ===")
    print(json.dumps(tiling2.to_dict(), indent=2))

    # Example: Pattern A — 2K elements
    tiling3 = compute_sort_tiling(N=2000, K=10, dtype="fp32")
    print("\n=== Sort(N=2000, K=10, fp32) ===")
    print(json.dumps(tiling3.to_dict(), indent=2))
