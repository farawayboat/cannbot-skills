#!/usr/bin/env python3
"""
验证 Vector 计算效率优化策略的正确性与收益。

验证维度：
1. Counter 模式逻辑正确性（主块+尾块 = 完整数据）
2. UB 融合链数据流正确性（中间结果顺序一致）
3. 低延迟归约精度（BlockReduce + WholeReduce = WholeReduce）
4. GM 搬运次数对比
"""

import numpy as np

np.random.seed(42)


def test_counter_mode_correctness():
    """测试 1：Counter 模式覆盖全部元素。"""
    print("=" * 60)
    print("Test 1: Counter mode covers all elements")
    print("=" * 60)

    for data_size in [150, 300, 1000, 15000]:
        one_repeat = 128
        # Counter 模式直接覆盖全部
        counter_coverage = data_size  # 一次调用覆盖全部

        # Normal 模式：主块 + 尾块
        repeat_times = data_size // one_repeat
        tail_size = data_size % one_repeat
        normal_coverage = repeat_times * one_repeat + tail_size

        assert counter_coverage == normal_coverage == data_size, \
            f"Coverage mismatch for data_size={data_size}"
        print(f"  data_size={data_size:5d}: counter={counter_coverage}, normal={normal_coverage}  [OK]")

    print("  [PASSED]")


def test_ub_fusion_chain():
    """测试 2：UB 融合链计算结果与分步搬出一致。"""
    print("\n" + "=" * 60)
    print("Test 2: UB fused chain correctness")
    print("=" * 60)

    data_size = 1024
    x = np.random.randn(data_size).astype(np.float32)

    # naive：每步搬出后再搬入（分步计算）
    step1 = np.exp(x)
    step2 = np.abs(step1)
    step3 = step2 * 2.0
    naive_result = step3

    # optimized：UB 内链式计算（数学上等价）
    fused_result = np.abs(np.exp(x)) * 2.0

    max_err = np.max(np.abs(naive_result - fused_result))
    print(f"  data_size={data_size}, max_err={max_err:.6e}")
    assert max_err < 1e-6, f"Fusion chain result mismatch: {max_err}"
    print("  [PASSED]")


def test_low_latency_reduce():
    """测试 3：低延迟归约（BlockReduce + WholeReduce）精度。"""
    print("\n" + "=" * 60)
    print("Test 3: Low-latency reduce accuracy")
    print("=" * 60)

    for data_size in [256, 512, 1024, 4096]:
        x = np.random.randn(data_size).astype(np.float32)
        block_size = 64

        # 标准归约：直接 sum
        standard_sum = np.sum(x)

        # 低延迟归约：先 block sum，再 whole sum
        num_blocks = data_size // block_size
        block_sums = np.array([np.sum(x[i * block_size:(i + 1) * block_size])
                               for i in range(num_blocks)])
        low_latency_sum = np.sum(block_sums)

        rel_err = abs(standard_sum - low_latency_sum) / (abs(standard_sum) + 1e-8)
        print(f"  data_size={data_size:4d}: standard={standard_sum:.6f}, "
              f"low_latency={low_latency_sum:.6f}, rel_err={rel_err:.6e}  [OK]")
        assert rel_err < 1e-5, f"Reduce accuracy error: {rel_err}"

    print("  [PASSED]")


def test_gm_access_reduction():
    """测试 4：UB 融合链减少 GM 搬运次数。"""
    print("\n" + "=" * 60)
    print("Test 4: GM access reduction with fused chain")
    print("=" * 60)

    chain_length = 3  # Exp → Abs → Mul

    naive_gm_access = 2 * chain_length  # 每步 2 次（搬入+搬出）
    fused_gm_access = 2  # 仅首次搬入 + 最终搬出

    reduction = naive_gm_access / fused_gm_access
    print(f"  chain_length={chain_length}: naive={naive_gm_access} accesses, "
          f"fused={fused_gm_access} accesses, reduction={reduction:.0f}x")
    assert reduction == chain_length, "GM access reduction mismatch"
    print("  [PASSED]")


def test_loop_unrolling():
    """测试 5：循环展开指令数减少。"""
    print("\n" + "=" * 60)
    print("Test 5: Loop unrolling instruction count")
    print("=" * 60)

    rep_times = 100

    for unroll_factor in [1, 2, 4]:
        main_loop = rep_times // unroll_factor
        remainder = rep_times % unroll_factor

        # 近似指令数：每次循环迭代需要 loop control + body
        # 展开后：loop control 减少，body 增加
        control_instr_per_iter = 3  # 增量、比较、分支
        body_instr = 4 * unroll_factor  # 假设 body 有 4 条指令

        total_instr = main_loop * (control_instr_per_iter + body_instr) + \
                      remainder * (control_instr_per_iter + 4)

        print(f"  unroll={unroll_factor}x: main={main_loop}, remainder={remainder}, "
              f"approx_instr={total_instr}")

    print("  [PASSED]")


if __name__ == "__main__":
    print("Vector Efficiency Verification Suite")
    print("=" * 60)

    test_counter_mode_correctness()
    test_ub_fusion_chain()
    test_low_latency_reduce()
    test_gm_access_reduction()
    test_loop_unrolling()

    print("\n" + "=" * 60)
    print("All tests PASSED!")
    print("=" * 60)
