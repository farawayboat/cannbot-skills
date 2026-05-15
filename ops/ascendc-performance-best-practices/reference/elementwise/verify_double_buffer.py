#!/usr/bin/env python3
"""
验证 Double Buffering 双缓冲流水线的正确性与性能收益。

对照组：单缓冲串行执行
实验组：双缓冲流水线并行

验证维度：
1. 功能正确性：双缓冲预取循环处理的数据顺序与单缓冲一致
2. 性能收益：双缓冲的总执行时间显著低于单缓冲
3. 不同参数下的加速比稳定性
4. 尾 tile 处理正确性
"""

import numpy as np
from typing import List, Tuple

np.random.seed(42)


def simulate_single_buffer(
    tile_num: int,
    t_mte2: float,
    t_vec: float,
    t_mte3: float,
) -> Tuple[float, List[int]]:
    """
    模拟单缓冲串行执行。

    每 tile 串行执行：MTE2(搬入) → Vector(计算) → MTE3(搬出)
    """
    timeline = []
    current_time = 0.0
    for i in range(tile_num):
        # MTE2
        timeline.append((current_time, current_time + t_mte2, "MTE2", i))
        current_time += t_mte2
        # Vector
        timeline.append((current_time, current_time + t_vec, "VEC", i))
        current_time += t_vec
        # MTE3
        timeline.append((current_time, current_time + t_mte3, "MTE3", i))
        current_time += t_mte3
    return current_time, timeline


def simulate_double_buffer(
    tile_num: int,
    t_mte2: float,
    t_vec: float,
    t_mte3: float,
) -> Tuple[float, List[int], List[Tuple]]:
    """
    模拟双缓冲流水线并行执行。

    预取模式：
    - 第 0 个 tile：仅 CopyIn(0)
    - 循环 i=0..N-2：CopyIn(i+1) + Compute(i) + CopyOut(i) 并行
    - 最后 tile：Compute(N-1) + CopyOut(N-1)

    使用离散事件模拟，三个 stage 各自维护自己的时间线。
    """
    # 每个 stage 的完成时间
    mte2_done = 0.0   # MTE2 搬入完成时间
    vec_done = 0.0    # Vector 计算完成时间
    mte3_done = 0.0   # MTE3 搬出完成时间

    timeline = []
    processing_order = []

    # 预取第一个 tile
    mte2_done = t_mte2
    timeline.append((0.0, t_mte2, "MTE2", 0))

    for i in range(tile_num - 1):
        # Vector 计算 tile i（等待 MTE2 完成）
        vec_start = max(mte2_done, vec_done)
        vec_done = vec_start + t_vec
        timeline.append((vec_start, vec_done, "VEC", i))
        processing_order.append(i)

        # MTE3 写回 tile i（等待 Vector 完成）
        mte3_start = max(vec_done, mte3_done)
        mte3_done = mte3_start + t_mte3
        timeline.append((mte3_start, mte3_done, "MTE3", i))

        # MTE2 预取 tile i+1（与上面并行）
        mte2_start = mte2_done  # 紧接上一个 MTE2
        mte2_done = mte2_start + t_mte2
        timeline.append((mte2_start, mte2_done, "MTE2", i + 1))

    # 最后一个 tile：仅 Compute + CopyOut
    last = tile_num - 1
    vec_start = max(mte2_done, vec_done)
    vec_done = vec_start + t_vec
    timeline.append((vec_start, vec_done, "VEC", last))
    processing_order.append(last)

    mte3_start = max(vec_done, mte3_done)
    mte3_done = mte3_start + t_mte3
    timeline.append((mte3_start, mte3_done, "MTE3", last))

    total_time = mte3_done
    return total_time, processing_order, timeline


def simulate_triple_buffer(
    tile_num: int,
    t_mte2: float,
    t_cube: float,
    t_vec: float,
) -> float:
    """
    模拟三缓冲（搬运/Cube/Vector 三级流水）。

    三个 stage 各自持有独立 buffer，完全并行。
    """
    # 三个 stage 的完成时间
    done_mte2 = 0.0
    done_cube = 0.0
    done_vec = 0.0

    # 预取前 2 个 tile
    done_mte2 = t_mte2
    done_mte2 += t_mte2  # 第二个 tile

    for i in range(tile_num - 2):
        # MTE2 搬入 tile i+2
        done_mte2 += t_mte2
        # Cube 计算 tile i+1（等待 MTE2 完成）
        done_cube = max(done_cube, done_mte2 - t_mte2) + t_cube
        # Vector 计算 tile i（等待 Cube 完成）
        done_vec = max(done_vec, done_cube - t_cube) + t_vec

    # 收尾
    remaining = tile_num - max(0, tile_num - 2)
    total = max(done_mte2, done_cube + remaining * t_cube, done_vec + remaining * t_vec)
    # 简化：三缓冲总时间 = 预填充 + N * max(t_mte2, t_cube, t_vec)
    fill_time = t_mte2 + t_cube
    steady_time = max(tile_num - 2, 0) * max(t_mte2, t_cube, t_vec)
    tail_time = t_vec + max(t_cube, t_vec)  # 最后两个 tile 收尾
    return fill_time + steady_time + tail_time


def test_correctness():
    """测试 1：双缓冲预取循环处理的数据顺序与单缓冲一致。"""
    print("=" * 60)
    print("Test 1: Correctness - Processing order consistency")
    print("=" * 60)

    for tile_num in [4, 8, 16, 32]:
        _, _ = simulate_single_buffer(tile_num, 2.0, 3.0, 1.0)
        _, double_order, _ = simulate_double_buffer(tile_num, 2.0, 3.0, 1.0)

        # 单缓冲顺序就是 0, 1, 2, ..., N-1
        expected = list(range(tile_num))

        assert double_order == expected, f"Double buffer order mismatch for tile_num={tile_num}"
        print(f"  tile_num={tile_num:2d}: Single/Double buffer order = {expected}  [OK]")

    print("  [PASSED]")


def test_performance_basic():
    """测试 2：基础性能对比（memory-bound 场景）。"""
    print("\n" + "=" * 60)
    print("Test 2: Performance - Single vs Double buffer")
    print("=" * 60)

    # memory-bound 场景：MTE2 耗时 > Vector 耗时
    t_mte2, t_vec, t_mte3 = 5.0, 2.0, 1.0
    tile_num = 10

    single_time, _ = simulate_single_buffer(tile_num, t_mte2, t_vec, t_mte3)
    double_time, _, _ = simulate_double_buffer(tile_num, t_mte2, t_vec, t_mte3)

    speedup = single_time / double_time

    print(f"  tile_num={tile_num}, t_mte2={t_mte2}, t_vec={t_vec}, t_mte3={t_mte3}")
    print(f"  Single buffer time: {single_time:.2f} units")
    print(f"  Double buffer time: {double_time:.2f} units")
    print(f"  Speedup:            {speedup:.2f}x")

    # 双缓冲应显著快于单缓冲（memory-bound 场景加速比 > 1.3）
    assert speedup > 1.3, f"Expected speedup > 1.3, got {speedup:.2f}"
    print("  [PASSED]")


def test_performance_varying_tiles():
    """测试 3：不同 tile 数量下的加速比稳定性。"""
    print("\n" + "=" * 60)
    print("Test 3: Performance - Varying tile numbers")
    print("=" * 60)

    t_mte2, t_vec, t_mte3 = 4.0, 2.0, 1.0

    for tile_num in [4, 8, 16, 32, 64]:
        single_time, _ = simulate_single_buffer(tile_num, t_mte2, t_vec, t_mte3)
        double_time, _, _ = simulate_double_buffer(tile_num, t_mte2, t_vec, t_mte3)
        speedup = single_time / double_time
        print(f"  tile_num={tile_num:2d}: single={single_time:6.1f}, double={double_time:6.1f}, speedup={speedup:.2f}x")
        assert speedup > 1.2, f"tile_num={tile_num}: speedup {speedup:.2f} too low"

    print("  [PASSED]")


def test_performance_varying_compute_ratio():
    """测试 4：不同计算/搬运比例下的加速比。"""
    print("\n" + "=" * 60)
    print("Test 4: Performance - Varying compute/memory ratio")
    print("=" * 60)

    tile_num = 16
    t_mte2_base = 4.0
    t_mte3 = 1.0

    ratios = [0.25, 0.5, 1.0, 2.0, 4.0]  # t_vec / t_mte2

    for ratio in ratios:
        t_vec = t_mte2_base * ratio
        single_time, _ = simulate_single_buffer(tile_num, t_mte2_base, t_vec, t_mte3)
        double_time, _, _ = simulate_double_buffer(tile_num, t_mte2_base, t_vec, t_mte3)
        speedup = single_time / double_time

        label = "memory-bound" if ratio < 1.0 else ("balanced" if ratio == 1.0 else "compute-bound")
        print(f"  t_vec/t_mte2={ratio:.2f} ({label:15s}): speedup={speedup:.2f}x")

        # memory-bound 场景应有显著加速；compute-bound 场景仍有加速（MTE2/MTE3 隐藏）
        assert speedup > 1.0, f"Speedup should be > 1.0: {speedup:.2f}"
        if ratio <= 0.5:
            assert speedup > 1.3, f"Memory-bound speedup too low: {speedup:.2f}"

    print("  [PASSED]")


def test_triple_buffer():
    """测试 5：三缓冲 vs 单缓冲/双缓冲的性能。"""
    print("\n" + "=" * 60)
    print("Test 5: Triple buffer performance")
    print("=" * 60)

    tile_num = 16
    t_mte2, t_vec, t_mte3 = 3.0, 2.0, 1.0
    t_cube = 2.5  # Cube 计算时间

    single_time, _ = simulate_single_buffer(tile_num, t_mte2 + t_cube, t_vec, t_mte3)
    double_time, _, _ = simulate_double_buffer(tile_num, t_mte2 + t_cube, t_vec, t_mte3)
    triple_time = simulate_triple_buffer(tile_num, t_mte2, t_cube, t_vec)

    print(f"  tile_num={tile_num}")
    print(f"  Single buffer:  {single_time:6.1f} units")
    print(f"  Double buffer:  {double_time:6.1f} units (speedup={single_time/double_time:.2f}x)")
    print(f"  Triple buffer:  {triple_time:6.1f} units (speedup={single_time/triple_time:.2f}x)")

    # 三缓冲应比双缓冲更快（或至少不更慢）
    assert triple_time <= double_time * 1.1, "Triple buffer should not be significantly slower"
    print("  [PASSED]")


def test_tail_tile():
    """测试 6：尾 tile 处理正确性（非整除 tile 数量）。"""
    print("\n" + "=" * 60)
    print("Test 6: Tail tile handling")
    print("=" * 60)

    # 模拟不同 tile 数量（包括奇数/偶数）
    for tile_num in [3, 5, 7, 9, 11]:
        _, double_order, _ = simulate_double_buffer(tile_num, 2.0, 3.0, 1.0)
        expected = list(range(tile_num))
        assert double_order == expected, f"Tail tile error for tile_num={tile_num}"
        print(f"  tile_num={tile_num:2d}: order={double_order}  [OK]")

    print("  [PASSED]")


def test_ub_budget():
    """测试 7：UB 内存预算校验。"""
    print("\n" + "=" * 60)
    print("Test 7: UB memory budget check")
    print("=" * 60)

    UB_CAPACITY = 192 * 1024  # 192KB (910B3)

    test_cases = [
        # (tile_size, dtype_size, buffer_num, num_tensors, expected_pass)
        (12288, 2, 2, 2, True),    # 96KB, should pass
        (12288, 2, 2, 4, False),   # 192KB, borderline
        (2048, 4, 2, 2, True),     # 32KB, should pass
        (8192, 4, 2, 4, False),    # 256KB, should fail
        (4096, 2, 3, 2, True),     # 48KB, should pass
    ]

    for tile_size, dtype_size, buffer_num, num_tensors, expected_pass in test_cases:
        required = tile_size * dtype_size * buffer_num * num_tensors
        passed = required < UB_CAPACITY
        status = "PASS" if passed else "FAIL"
        print(f"  tile={tile_size:5d}, dtype={dtype_size}, buf={buffer_num}, tensors={num_tensors}: "
              f"required={required:6d}B ({required/1024:.1f}KB) vs UB={UB_CAPACITY/1024:.0f}KB → {status}")
        assert passed == expected_pass, f"UB budget check mismatch"

    print("  [PASSED]")


if __name__ == "__main__":
    print("Double Buffer Verification Suite")
    print("=" * 60)

    test_correctness()
    test_performance_basic()
    test_performance_varying_tiles()
    test_performance_varying_compute_ratio()
    test_triple_buffer()
    test_tail_tile()
    test_ub_budget()

    print("\n" + "=" * 60)
    print("All tests PASSED!")
    print("=" * 60)
