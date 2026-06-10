"""
Conversion Tiling Algorithm — Small-Channel Transpose.

Covers: Transpose, Permute, NCHW→NHWC small-channel data rearrangement.
Models problem as [C, N] → [N, C] with small C and large N.
"""

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
ALIGN_ELEM = 32         # tileN alignment (32 elements for 32B/FP32 compatibility)
REPEAT_MAX = 255         # TransDataTo5HD repeats上限
VNCHWCONV_BLOCK = 16     # vnchwconv half block size
MIN_TILE_BYTES = 1024    # minimum per-tile data


@dataclass
class ConversionTilingData:
    """Small-channel transpose tiling output."""

    # Problem model: [C, N] → [N, C]
    C: int                          # small channel count
    N: int                          # flattened long axis length

    # Tile parameters
    tile_N: int                     # effective elements per tile
    tile_NA: int                    # aligned tile width (32-align)
    repeats: int                    # TransDataTo5HD repeats (= tile_NA / 16)
    total_tiles: int                # total tile count
    block_dim: int                  # actual vector cores used

    # Buffer sizes
    ub_bytes_per_tile: int          # UB budget per tile
    ub_size: int                    # total UB size
    reserved_bytes: int             # reserved bytes

    # Per-tile loop info
    tiles_per_core: int = 0
    core_num: int = 0

    def to_dict(self) -> dict:
        return {
            "C": self.C,
            "N": self.N,
            "tile_N": self.tile_N,
            "tile_NA": self.tile_NA,
            "repeats": self.repeats,
            "total_tiles": self.total_tiles,
            "block_dim": self.block_dim,
            "ub_bytes_per_tile": self.ub_bytes_per_tile,
            "tiles_per_core": self.tiles_per_core,
            "core_num": self.core_num,
        }


# ---------------------------------------------------------------------------
# Axis collapse: reshape any permute into [C, N] → [N, C]
# ---------------------------------------------------------------------------

def collapse_to_c_n(
    input_shape: List[int],
    perm: List[int],
) -> Tuple[int, int]:
    """
    Collapse a transpose into [C, N]→[N, C] form.

    C = product of all channel-like dimensions being moved
    N = product of all remaining dimensions kept in order

    The target is to ensure C <= 16 (small channel) for this branch.
    """
    rank = len(input_shape)
    output_shape = [input_shape[p] for p in perm]

    # Find the axis(s) that move to innermost in output
    # Simplification: if the last axis of output was inner in input,
    #   then we have a simple case.
    # For small-channel transpose: identify C as the dimensions being
    #   permuted to the outermost, N as everything else.

    # Detect: find which input axes end up in last position in output
    moved_to_last = perm[-1]
    # The dimensions that were NOT at position moved_to_last but got moved
    # are the channel axes.

    # Pragmatic: assume first K axes in output or a single small axis
    # Actually, follow the doc: preserve the small channel axis as C,
    # flatten everything else as N.

    # Find the smallest dimension that gets transposed
    # For now, use a simple heuristic: the minimal dimension is C
    c_candidates = []
    for i, p in enumerate(perm):
        if p != i:  # this axis moves
            c_candidates.append((input_shape[i], i))

    if c_candidates:
        C = min(c_candidates)[0]
    else:
        C = 1

    N = 1
    for s in input_shape:
        N *= s
    N //= C

    return C, N


# ---------------------------------------------------------------------------
# UB budget calculation
# ---------------------------------------------------------------------------

def calc_ub_budget(C: int, tile_NA: int) -> int:
    """
    UB budget formula: tile_NA * (16 * C + 32) bytes.

    Breakdown:
      - 2*C*tile_NA*sizeof(float)     : VECIN double buffer
      - 2*C*tile_NA*sizeof(uint8)     : VECOUT double buffer
      - C*tile_NA*sizeof(half)        : half intermediate buffer
      - 16*tile_NA*sizeof(half)       : vnchwconv output buffer
      - C*tile_NA*sizeof(uint32_t)    : offset table buffer
    = tile_NA * (8*C + 2*C + 2*C + 32 + 4*C)  — simplified to 16*C+32

    For C=3: ub_bytes = tile_NA * 80
    """
    return tile_NA * (16 * C + 32)


# ---------------------------------------------------------------------------
# Tile size calculation
# ---------------------------------------------------------------------------

def calc_tile_size(
    C: int, N: int,
    ub_size: int, reserved_bytes: int,
    core_num: int,
) -> Tuple[int, int, int, int]:
    """
    Calculate tile_N / tile_NA / repeats / total_tiles.

    Strategy: maximize single tile size while spreading tiles across all cores.
    """
    per_elem_bytes = 16 * C + 32
    ub_budget = ub_size - reserved_bytes

    # Maximum tile size from UB constraint
    tile_n_max = (ub_budget // per_elem_bytes // ALIGN_ELEM) * ALIGN_ELEM

    # Also bound by repeats <= 255
    repeats_max_bytes = 255 * VNCHWCONV_BLOCK
    tile_n_max = min(tile_n_max, repeats_max_bytes)

    # Try to evenly distribute across cores
    tile_n = ((N + core_num - 1) // core_num + ALIGN_ELEM - 1) // ALIGN_ELEM * ALIGN_ELEM

    if tile_n > tile_n_max:
        # Need more tiles than cores
        min_tiles = math.ceil(N / tile_n_max)
        # Align total tiles to be close to core_num multiples
        aligned_tiles = ((min_tiles + core_num - 1) // core_num) * core_num
        tile_n = ((N + aligned_tiles - 1) // aligned_tiles + ALIGN_ELEM - 1) // ALIGN_ELEM * ALIGN_ELEM

    tile_na = tile_n  # after alignment, tile_na = tile_n (already 32-aligned)
    if tile_na % VNCHWCONV_BLOCK != 0:
        tile_na = ((tile_na + VNCHWCONV_BLOCK - 1) // VNCHWCONV_BLOCK) * VNCHWCONV_BLOCK

    repeats = tile_na // VNCHWCONV_BLOCK
    total_tiles = math.ceil(N / tile_n)

    return tile_n, tile_na, repeats, total_tiles


# ---------------------------------------------------------------------------
# Multi-core split
# ---------------------------------------------------------------------------

def calc_multicore(
    total_tiles: int, core_num: int,
) -> Tuple[int, int, int]:
    """
    Multi-core allocation: distribute tiles evenly.

    Returns: (block_dim, tiles_per_core, used_cores)
    """
    block_dim = min(core_num, total_tiles)
    tiles_per_core = math.ceil(total_tiles / block_dim)
    return block_dim, tiles_per_core, block_dim


# ---------------------------------------------------------------------------
# Offset table generation
# ---------------------------------------------------------------------------

def generate_offset_table(tile_na: int, C: int) -> List[int]:
    """
    Generate Gather offset table for TransDataTo5HD output.

    Formula: offset[p * C + c] = (p * 16 + c) * sizeof(half)

    For each 16-half block, only the first C positions are valid.
    """
    offsets = [0] * (tile_na * C)
    for p in range(tile_na):
        for c in range(C):
            offsets[p * C + c] = (p * VNCHWCONV_BLOCK + c) * 2  # sizeof(half)=2
    return offsets


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def compute_conversion_tiling(
    input_shape: List[int],
    perm: List[int],
    dtype: str = "fp16",
    ub_size: int = 248 * 1024,           # DAV_3510: 248KB
    core_num: int = 64,                  # DAV_3510 Vec: 64 AI Cores
    reserved_bytes: int = 0,
) -> ConversionTilingData:
    """
    Compute small-channel transpose tiling.

    Args:
        input_shape: Input tensor shape
        perm: Permutation (axis mapping), e.g. [0,2,1] for transpose
        dtype: Data type
        ub_size: Unified Buffer size in bytes
        core_num: Available AI Core count
        reserved_bytes: Extra UB reservation

    Returns:
        ConversionTilingData with all tiling parameters
    """
    # Step 1: Collapse to [C, N]
    C, N = collapse_to_c_n(input_shape, perm)

    # Step 2: Validate small-channel assumption
    if C > 16:
        # This branch targets small-channel transpose
        raise ValueError(
            f"C={C} > 16, small-channel transpose may not be optimal. "
            f"Consider a general transpose approach."
        )

    # Step 3: Calculate tile size
    tile_n, tile_na, repeats, total_tiles = calc_tile_size(
        C, N, ub_size, reserved_bytes, core_num
    )

    # Step 4: Multi-core split
    block_dim, tiles_per_core, used_cores = calc_multicore(total_tiles, core_num)

    # Step 5: UB budget
    ub_bytes = calc_ub_budget(C, tile_na)

    return ConversionTilingData(
        C=C,
        N=N,
        tile_N=tile_n,
        tile_NA=tile_na,
        repeats=repeats,
        total_tiles=total_tiles,
        block_dim=block_dim,
        ub_bytes_per_tile=ub_bytes,
        ub_size=ub_size,
        reserved_bytes=reserved_bytes,
        tiles_per_core=tiles_per_core,
        core_num=used_cores,
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import json

    # Example: Transpose [3, H, W] → [H, W, 3]
    H, W = 224, 224
    tiling = compute_conversion_tiling(
        input_shape=[3, H, W],
        perm=[1, 2, 0],   # channels last
        dtype="fp16",
    )
    print(json.dumps(tiling.to_dict(), indent=2))
