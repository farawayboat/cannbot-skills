#!/usr/bin/env python3
"""Verify tail block handling logic correctness."""

import math


def ceil_div(a, b):
    """Ceiling division."""
    return (a + b - 1) // b


def calc_tail_block_params(total_elements, tile_size, core_num):
    """Calculate norm/tail block parameters.

    Returns:
        dict with normBlockLoop, normBlockTailLoopSize,
        tailBlockLoop, tailBlockTailLoopSize, defaultValueUsedCoreNum
    """
    elements_per_core = ceil_div(total_elements, core_num)
    norm_core_handle = elements_per_core * (core_num - 1)
    tail_core_handle = total_elements - norm_core_handle

    norm_block_loop = ceil_div(norm_core_handle, tile_size)
    norm_block_tail = norm_core_handle - tile_size * (norm_block_loop - 1) if norm_block_loop > 0 else 0
    if norm_block_tail == 0 and norm_core_handle > 0:
        norm_block_tail = tile_size

    tail_block_loop = ceil_div(tail_core_handle, tile_size)
    tail_block_tail = tail_core_handle - tile_size * (tail_block_loop - 1) if tail_block_loop > 0 else 0
    if tail_block_tail == 0 and tail_core_handle > 0:
        tail_block_tail = tile_size

    return {
        "total_elements": total_elements,
        "tile_size": tile_size,
        "core_num": core_num,
        "norm_core_handle": norm_core_handle,
        "tail_core_handle": tail_core_handle,
        "norm_block_loop": norm_block_loop,
        "norm_block_tail_loop_size": norm_block_tail,
        "tail_block_loop": tail_block_loop,
        "tail_block_tail_loop_size": tail_block_tail,
        "default_value_used_core_num": core_num,
    }


def verify_align_up(size, align_bytes, dtype_size):
    """Verify alignment calculation."""
    num_per_block = align_bytes // dtype_size
    aligned = ceil_div(size, num_per_block) * num_per_block
    return aligned


def test_basic_tail_block():
    """Test basic tail block calculation."""
    params = calc_tail_block_params(1000, 256, 4)
    assert params["norm_block_loop"] == 3
    assert params["norm_block_tail_loop_size"] == 238
    assert params["tail_block_loop"] == 1
    assert params["tail_block_tail_loop_size"] == 250
    # Verify: 3 norm cores process 750 total, last norm loop handles 238
    # 1 tail core processes 250 total
    # All elements covered
    assert params["norm_core_handle"] + params["tail_core_handle"] == params["total_elements"]
    print("test_basic_tail_block: PASSED")


def test_exact_divisible():
    """Test when total is exactly divisible."""
    params = calc_tail_block_params(1024, 256, 4)
    assert params["norm_core_handle"] == 768
    assert params["tail_core_handle"] == 256
    assert params["norm_block_loop"] == 3
    assert params["tail_block_loop"] == 1
    print("test_exact_divisible: PASSED")


def test_single_core():
    """Test single core scenario."""
    params = calc_tail_block_params(100, 256, 1)
    # With 1 core, all elements go to tail core (no norm cores)
    assert params["norm_core_handle"] == 0
    assert params["tail_core_handle"] == 100
    assert params["tail_block_loop"] == 1
    assert params["tail_block_tail_loop_size"] == 100
    print("test_single_core: PASSED")


def test_alignment():
    """Test alignment calculations."""
    # FP16 (2 bytes), 32B align
    assert verify_align_up(100, 32, 2) == 112  # 56 * 2 = 112
    # FP32 (4 bytes), 32B align
    assert verify_align_up(100, 32, 4) == 104  # 26 * 4 = 104
    # FP32 (4 bytes), 64B align
    assert verify_align_up(100, 64, 4) == 112  # 28 * 4 = 112 (ceil(100/16)*16=112)
    print("test_alignment: PASSED")


def test_gather_mask_pattern():
    """Test GatherMask pattern calculation."""
    num_per_block = 8  # 32B / 4B float
    valid_data_len = 5
    last_left_shift = num_per_block - valid_data_len
    pre_left_shift = num_per_block + last_left_shift
    pattern = (1 << pre_left_shift) - (1 << last_left_shift)
    # Pattern creates a mask for valid_data_len elements
    # Verify pattern is non-zero and has expected structure
    assert pattern > 0
    assert pattern == 0b11111111000
    print("test_gather_mask_pattern: PASSED")


def test_load_balance():
    """Test load balance across cores."""
    total = 1000
    core_num = 4
    tile_size = 256
    params = calc_tail_block_params(total, tile_size, core_num)

    # Verify all elements are covered
    # norm cores each handle norm_core_handle elements
    # tail core handles tail_core_handle elements
    norm_total = params["norm_core_handle"]
    tail_total = params["tail_core_handle"]
    assert norm_total + tail_total == total
    print("test_load_balance: PASSED")


if __name__ == "__main__":
    test_basic_tail_block()
    test_exact_divisible()
    test_single_core()
    test_alignment()
    test_gather_mask_pattern()
    test_load_balance()
    print("\nAll tests PASSED!")
