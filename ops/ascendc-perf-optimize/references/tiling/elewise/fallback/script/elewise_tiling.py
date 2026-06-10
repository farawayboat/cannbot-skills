"""
Elementwise Tiling Algorithm — Fallback Reference Implementation.

Covers: Sin, Cos, Abs, Exp and other 1D elementwise ops.
All inputs/outputs share identical shape, no cross-element dependency.
"""

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
MIN_TILING_BITS = 32768      # 4KB per core minimum (bits)
ELEM_ALIGN_FACTOR = 512      # multi-core element alignment
ALIGN_256 = 256              # UB alignment (bytes)


@dataclass
class ElewiseTilingData:
    """Elementwise tiling output."""

    # Problem
    dim0: int                    # total element count (flattened)
    dtype: str = "fp16"
    elem_bytes: int = 2

    # Multi-core split
    core_num: int = 0            # actual cores used
    block_former: int = 0         # elements per core (512-aligned)
    block_num: int = 0            # virtual block count
    block_tail: int = 0           # tail block elements

    # UB split
    ub_former: int = 0            # elements per UB tile (256B-aligned)
    ub_loop_former: int = 0       # UB loops for first block
    ub_tail_former: int = 0       # tail size for first block's last UB
    ub_loop_tail: int = 0         # UB loops for tail block
    ub_tail_tail: int = 0         # tail size for tail block's last UB

    # Precision branch
    use_fp32_cast: bool = False   # True when FP16/BF16 Add/Sub needs FP32 intermediate
    K_extra_buffers: int = 0       # extra FP32 buffers for precision path

    # Buffer info
    buffer_num: int = 0
    ub_size: int = 0
    extra_size: int = 0

    def to_dict(self) -> dict:
        return {
            "dim0": self.dim0,
            "dtype": self.dtype,
            "elem_bytes": self.elem_bytes,
            "core_num": self.core_num,
            "block_former": self.block_former,
            "block_num": self.block_num,
            "block_tail": self.block_tail,
            "ub_former": self.ub_former,
            "ub_loop_former": self.ub_loop_former,
            "ub_tail_former": self.ub_tail_former,
            "ub_loop_tail": self.ub_loop_tail,
            "ub_tail_tail": self.ub_tail_tail,
            "use_fp32_cast": self.use_fp32_cast,
        }


# ---------------------------------------------------------------------------
# Precision branch: determine if FP32 cast is needed
# ---------------------------------------------------------------------------

def check_fp32_cast(
    op_type: str,
    dtype: str,
    input_same_magnitude: bool = False,
) -> Tuple[bool, int]:
    """
    Check if the operation needs FP32 intermediate to avoid precision loss.

    Applies to FP16/BF16 Add/Sub where "big eats small" can occur.

    Args:
        op_type: "add", "sub", "mul", etc.
        dtype: "fp16", "bf16", "fp32"
        input_same_magnitude: If True, inputs are known same-order magnitude

    Returns:
        (use_fp32_cast, K_extra_buffers)
    """
    if dtype not in ("fp16", "bf16"):
        return False, 0
    if op_type not in ("add", "sub"):
        return False, 0
    if input_same_magnitude:
        return False, 0
    # K depends on API alias constraints, typically 1-3
    K = 2  # default: need scratch + output in FP32
    return True, K


# ---------------------------------------------------------------------------
# Multi-core split
# ---------------------------------------------------------------------------

def calc_multicore_split(
    dim0: int,
    min_dtype_bits: int,
    available_cores: int,
) -> Tuple[int, int, int, int]:
    """
    Multi-core split with minimum 4KB per core.

    Returns: (core_num, block_former, block_num, block_tail)
    """
    # Step 1: Calculate core count ensuring ≥4KB per core
    core_num = (dim0 * min_dtype_bits + MIN_TILING_BITS - 1) // MIN_TILING_BITS
    core_num = min(core_num, available_cores)
    core_num = max(core_num, 1)

    # Step 2: Elements per core, aligned to 512
    block_former = ((dim0 + core_num - 1) // core_num + ELEM_ALIGN_FACTOR - 1)
    block_former = (block_former // ELEM_ALIGN_FACTOR) * ELEM_ALIGN_FACTOR

    # Step 3: Virtual block count
    block_num = (dim0 + block_former - 1) // block_former
    block_tail = dim0 - (block_num - 1) * block_former
    if block_tail <= 0:
        block_tail = block_former

    return core_num, block_former, block_num, block_tail


# ---------------------------------------------------------------------------
# UB split
# ---------------------------------------------------------------------------

def calc_ub_split(
    ub_size: int,
    extra_size: int,
    buffer_num: int,
    elem_bytes: int,
    min_dtype_bits: int,
    K_extra: int = 0,
) -> Tuple[int, int, int, int, int, int]:
    """
    UB split with 256B alignment. Double-buffered queues (DB=2).

    Returns: (ub_former, loop_former, tail_former, loop_tail, tail_tail, max_elem_num)
    """
    DOUBLE_BUFFER = 2

    # UB capacity with double buffering
    if K_extra > 0:
        # Precision path: half-precision queues (DB) + K FP32 intermediates
        buffer_divisor = DOUBLE_BUFFER * buffer_num * elem_bytes + K_extra * 4
    else:
        buffer_divisor = DOUBLE_BUFFER * buffer_num * elem_bytes

    max_elem_num = (ub_size - extra_size) // buffer_divisor

    # Align to 256B
    align_factor = ALIGN_256 // elem_bytes
    ub_former = (max_elem_num // align_factor) * align_factor
    if ub_former <= 0:
        ub_former = align_factor

    return ub_former


def calc_loop_info(
    block_former: int,
    block_tail: int,
    ub_former: int,
) -> Tuple[int, int, int, int]:
    """Calculate UB loop counts and tail sizes for first and tail blocks."""
    # First block
    ub_loop_former = (block_former + ub_former - 1) // ub_former
    ub_tail_former = block_former - (ub_loop_former - 1) * ub_former
    if ub_tail_former <= 0:
        ub_tail_former = ub_former

    # Tail block
    ub_loop_tail = (block_tail + ub_former - 1) // ub_former
    ub_tail_tail = block_tail - (ub_loop_tail - 1) * ub_former
    if ub_tail_tail <= 0:
        ub_tail_tail = ub_former

    return ub_loop_former, ub_tail_former, ub_loop_tail, ub_tail_tail


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def compute_elewise_tiling(
    shape: List[int],
    dtype: str = "fp16",
    op_type: str = "add",
    ub_size: int = 248 * 1024,           # DAV_3510: 248KB
    core_num: int = 64,                  # DAV_3510 Vec: 64 AI Cores
    buffer_num: int = 3,            # 2 inputs + 1 output
    extra_size: int = 0,
    input_same_magnitude: bool = False,
) -> ElewiseTilingData:
    """
    Compute elementwise tiling for 1D elementwise ops.

    Args:
        shape: All inputs/output share this shape (must be identical)
        dtype: Data type (fp16, bf16, fp32, float)
        op_type: Operation type (add, sub, mul, sin, cos, abs, exp ...)
        ub_size: Unified Buffer size in bytes
        core_num: Available AI Core count
        buffer_num: Number of alive buffers (inputs + outputs)
        extra_size: Extra UB reservation
        input_same_magnitude: If True, skip precision cast

    Returns:
        ElewiseTilingData with all tiling parameters
    """
    dtype_map = {"fp16": 2, "float16": 2, "bf16": 2, "bfloat16": 2,
                 "fp32": 4, "float32": 4, "float": 4, "int8": 1}
    elem_bytes = dtype_map.get(dtype, 2)
    min_dtype_bits = elem_bytes * 8

    # Flatten shape
    dim0 = 1
    for d in shape:
        dim0 *= d

    # Step 1: Precision branch
    use_fp32, K_extra = check_fp32_cast(op_type, dtype, input_same_magnitude)

    # Step 2: Multi-core split
    used_cores, block_former, block_num, block_tail = calc_multicore_split(
        dim0, min_dtype_bits, core_num
    )

    # Step 3: UB split
    ub_former = calc_ub_split(
        ub_size, extra_size, buffer_num, elem_bytes, min_dtype_bits, K_extra
    )

    # Step 4: Loop info
    ub_loop_former, ub_tail_former, ub_loop_tail, ub_tail_tail = calc_loop_info(
        block_former, block_tail, ub_former
    )

    return ElewiseTilingData(
        dim0=dim0,
        dtype=dtype,
        elem_bytes=elem_bytes,
        core_num=used_cores,
        block_former=block_former,
        block_num=block_num,
        block_tail=block_tail,
        ub_former=ub_former,
        ub_loop_former=ub_loop_former,
        ub_tail_former=ub_tail_former,
        ub_loop_tail=ub_loop_tail,
        ub_tail_tail=ub_tail_tail,
        use_fp32_cast=use_fp32,
        K_extra_buffers=K_extra,
        buffer_num=buffer_num,
        ub_size=ub_size,
        extra_size=extra_size,
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import json

    # Example: Add two tensors of shape [1000, 256]
    tiling = compute_elewise_tiling(
        shape=[1000, 256],
        dtype="fp16",
        op_type="add",
    )
    print(json.dumps(tiling.to_dict(), indent=2))
