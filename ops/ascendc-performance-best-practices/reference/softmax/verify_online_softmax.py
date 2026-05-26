#!/usr/bin/env python3
"""
Online Softmax / Tiled Softmax A/B 验证脚本
对比 naive softmax（全量矩阵）与 online softmax（逐 tile 增量算法）
验证内容：数值精度一致性、内存占用差异、causal mask skip 正确性
"""

import numpy as np
import sys

np.random.seed(42)

# ---------------------------------------------------------------------------
# 配置参数
# ---------------------------------------------------------------------------
DTYPE = np.float32
EPS = 1e-5 if DTYPE == np.float32 else 1e-3

TEST_CONFIGS = [
    # (B, S, D, tile_B)  -- batch, seq_len, head_dim, tile_size
    (1, 512, 64, 64),
    (1, 1024, 64, 64),
    (1, 2048, 64, 128),
    (2, 512, 128, 64),
    (4, 1024, 64, 128),
]

# ---------------------------------------------------------------------------
# Naive Softmax（3-pass，全量 QK^T）
# ---------------------------------------------------------------------------
def naive_softmax(Q, K, V, causal=False):
    """
    标准 Safe Softmax：
    1. 计算完整 S = Q @ K^T / sqrt(D)
    2. 应用 causal mask
    3. 逐行 max -> exp -> sum -> prob
    4. O = prob @ V
    返回 O, max_val, sum_val
    """
    B, S, D = Q.shape
    scale = 1.0 / np.sqrt(D)

    # Step 1: 全量 score 矩阵 [B, S, S]
    S_mat = np.matmul(Q, K.transpose(0, 2, 1)) * scale

    # Step 2: causal mask（上三角置为 -inf）
    if causal:
        mask = np.triu(np.full((S, S), -np.inf, dtype=DTYPE), k=1)
        S_mat = S_mat + mask

    # Step 3: Safe Softmax（双 pass）
    row_max = np.max(S_mat, axis=2, keepdims=True)          # [B, S, 1]
    S_shifted = S_mat - row_max
    exp_mat = np.exp(S_shifted)
    row_sum = np.sum(exp_mat, axis=2, keepdims=True)        # [B, S, 1]
    prob = exp_mat / row_sum                                # [B, S, S]

    # Step 4: O = prob @ V
    O = np.matmul(prob, V)                                  # [B, S, D]

    return O, row_max.squeeze(-1), row_sum.squeeze(-1), S_mat.nbytes

# ---------------------------------------------------------------------------
# Online Softmax（单 pass，逐 tile 增量算法）
# ---------------------------------------------------------------------------
def online_softmax(Q, K, V, tile_B, causal=False):
    """
    Tiled Online Softmax：
    - 沿 S2 维度分 tile
    - 每 tile 内维护 running max / running sum / O_acc
    - 单 pass 完成，内存 O(S) 而非 O(S^2)
    """
    B, S, D = Q.shape
    scale = 1.0 / np.sqrt(D)
    s2TileNum = (S + tile_B - 1) // tile_B

    # running 状态 [B, S]
    m = np.full((B, S), -np.inf, dtype=DTYPE)   # running max
    l = np.zeros((B, S), dtype=DTYPE)           # running sum
    O = np.zeros((B, S, D), dtype=DTYPE)        # output accumulator

    total_score_bytes = 0

    for j in range(s2TileNum):
        s2_start = j * tile_B
        s2_end = min(s2_start + tile_B, S)
        s2_len = s2_end - s2_start

        # 加载 K_j, V_j tiles
        K_j = K[:, s2_start:s2_end, :]            # [B, tile_B, D]
        V_j = V[:, s2_start:s2_end, :]            # [B, tile_B, D]

        # 计算 S_ij = Q_i @ K_j^T  [B, S, tile_B]
        S_ij = np.matmul(Q, K_j.transpose(0, 2, 1)) * scale
        total_score_bytes += S_ij.nbytes

        # 应用 causal mask（tile 级别 + element 级别）
        if causal:
            for b in range(B):
                for s1 in range(S):
                    for s2_idx in range(s2_len):
                        s2 = s2_start + s2_idx
                        if s2 > s1:
                            S_ij[b, s1, s2_idx] = -np.inf

        # Online Softmax Update（逐行）
        for b in range(B):
            for r in range(S):
                row = S_ij[b, r, :s2_len]

                # Step 1: m_new = max(m_old, rowmax)
                m_old = m[b, r]
                m_local = np.max(row)
                m_new = max(m_old, m_local)

                # 若整行全 -inf（causal skip），跳过
                if m_new == -np.inf:
                    continue

                # Step 2: scale = exp(m_old - m_new)
                scale_ml = np.exp(m_old - m_new) if m_old != -np.inf else 0.0

                # Step 3: P_ij = exp(row - m_new), sum_exp
                p_row = np.exp(row - m_new)
                sum_exp = np.sum(p_row)

                # Step 4: l_new = l_old * scale + sum_exp
                l_old = l[b, r]
                l_new = l_old * scale_ml + sum_exp

                # Step 5: O rescale and accumulate
                rescale_o = (l_old * scale_ml) / l_new if l_new > 0 else 0.0
                rescale_p = 1.0 / l_new if l_new > 0 else 0.0

                # O = O * rescale_o + P_ij @ V_j * rescale_p
                pv = np.dot(p_row, V_j[b, :s2_len, :])   # [D]
                O[b, r, :] = O[b, r, :] * rescale_o + pv * rescale_p

                # 更新 running 状态
                m[b, r] = m_new
                l[b, r] = l_new

    # 最终输出 = O_acc / l_final（已在上面的 rescale 中隐含，这里确保）
    # 实际上上面的 O 已经是正确值，因为每一步都用了 rescale_p = 1/l_new
    return O, m, l, total_score_bytes

# ---------------------------------------------------------------------------
# Causal Mask Skip 统计验证
# ---------------------------------------------------------------------------
def causal_skip_stats(S, tile_B):
    """统计 causal mask 下可跳过的 tile 比例"""
    s2TileNum = (S + tile_B - 1) // tile_B
    total_tiles = s2TileNum * s2TileNum
    skip_tiles = 0
    full_tiles = 0
    partial_tiles = 0

    for i in range(s2TileNum):
        s1_start = i * tile_B
        s1_end = min(s1_start + tile_B, S)
        for j in range(s2TileNum):
            s2_start = j * tile_B
            s2_end = min(s2_start + tile_B, S)

            if s2_start > s1_end - 1:
                skip_tiles += 1
            elif s2_end <= s1_start:
                full_tiles += 1
            else:
                partial_tiles += 1

    return skip_tiles, full_tiles, partial_tiles, total_tiles

# ---------------------------------------------------------------------------
# 测试框架
# ---------------------------------------------------------------------------
def run_test(batch, S, D, tile_B, causal=False):
    """运行一组 A/B 对比测试"""
    label = f"B={batch}, S={S}, D={D}, tile={tile_B}, causal={causal}"

    # 生成测试数据
    Q = np.random.randn(batch, S, D).astype(DTYPE)
    K = np.random.randn(batch, S, D).astype(DTYPE)
    V = np.random.randn(batch, S, D).astype(DTYPE)

    # Naive
    O_naive, m_naive, l_naive, mem_naive = naive_softmax(Q, K, V, causal=causal)

    # Online
    O_online, m_online, l_online, mem_online = online_softmax(Q, K, V, tile_B, causal=causal)

    # 精度对比
    max_diff_O = np.max(np.abs(O_naive - O_online))
    max_diff_m = np.max(np.abs(m_naive - m_online))
    max_diff_l = np.max(np.abs(l_naive - l_online))

    # O: 直接输出，误差小; m: max 比较，精确匹配; l: sum 累积，误差稍大
    passed = (max_diff_O < EPS and max_diff_m < 1e-3 and max_diff_l < 1e-3)

    mem_ratio = mem_naive / mem_online if mem_online > 0 else float('inf')

    return {
        'label': label,
        'passed': passed,
        'max_diff_O': max_diff_O,
        'max_diff_m': max_diff_m,
        'max_diff_l': max_diff_l,
        'mem_naive': mem_naive,
        'mem_online': mem_online,
        'mem_ratio': mem_ratio,
    }

# ---------------------------------------------------------------------------
# 主函数
# ---------------------------------------------------------------------------
def main():
    print("=" * 70)
    print("Online Softmax A/B 验证")
    print("=" * 70)

    all_passed = True
    results = []

    # 1. 基础精度验证（non-causal）
    print("\n[Test 1] 基础精度验证（non-causal）")
    print("-" * 50)
    for batch, S, D, tile_B in TEST_CONFIGS:
        r = run_test(batch, S, D, tile_B, causal=False)
        results.append(r)
        status = "PASS" if r['passed'] else "FAIL"
        print(f"  [{status}] {r['label']}")
        print(f"         max_diff_O={r['max_diff_O']:.6e}, max_diff_m={r['max_diff_m']:.6e}, max_diff_l={r['max_diff_l']:.6e}")
        print(f"         mem: naive={r['mem_naive']/1024:.1f}KB, online={r['mem_online']/1024:.1f}KB, ratio={r['mem_ratio']:.1f}x")
        if not r['passed']:
            all_passed = False

    # 2. Causal 精度验证
    print("\n[Test 2] Causal Mask 精度验证")
    print("-" * 50)
    for batch, S, D, tile_B in TEST_CONFIGS:
        r = run_test(batch, S, D, tile_B, causal=True)
        results.append(r)
        status = "PASS" if r['passed'] else "FAIL"
        print(f"  [{status}] {r['label']}")
        print(f"         max_diff_O={r['max_diff_O']:.6e}, max_diff_m={r['max_diff_m']:.6e}, max_diff_l={r['max_diff_l']:.6e}")
        if not r['passed']:
            all_passed = False

    # 3. Causal Skip 统计
    print("\n[Test 3] Causal Mask Tile Skip 统计")
    print("-" * 50)
    for S, tile_B in [(512, 64), (1024, 64), (2048, 128), (8192, 128), (32768, 128)]:
        skip, full, partial, total = causal_skip_stats(S, tile_B)
        skip_rate = skip / total * 100
        print(f"  S={S:5d}, tile={tile_B:3d}: skip={skip:4d}/{total:4d} ({skip_rate:5.1f}%), full={full:4d}, partial={partial:4d}")

    # 4. Edge case: 小序列 S < tile_B
    print("\n[Test 4] Edge Case: 小序列 S < tile_B")
    print("-" * 50)
    r = run_test(1, 32, 64, 64, causal=False)
    status = "PASS" if r['passed'] else "FAIL"
    print(f"  [{status}] S=32 < tile=64: max_diff_O={r['max_diff_O']:.6e}, max_diff_m={r['max_diff_m']:.6e}, max_diff_l={r['max_diff_l']:.6e}")
    if not r['passed']:
        all_passed = False

    # 5. Edge case: S 不是 tile 整数倍
    print("\n[Test 5] Edge Case: S 非 tile 整数倍")
    print("-" * 50)
    r = run_test(1, 100, 64, 64, causal=True)
    status = "PASS" if r['passed'] else "FAIL"
    print(f"  [{status}] S=100, tile=64: max_diff_O={r['max_diff_O']:.6e}, max_diff_m={r['max_diff_m']:.6e}, max_diff_l={r['max_diff_l']:.6e}")
    if not r['passed']:
        all_passed = False

    # 汇总
    print("\n" + "=" * 70)
    passed_count = sum(1 for r in results if r['passed'])
    total_count = len(results)
    if all_passed:
        print(f"ALL TESTS PASSED ({passed_count}/{total_count})")
    else:
        print(f"SOME TESTS FAILED ({passed_count}/{total_count} passed)")
        sys.exit(1)
    print("=" * 70)

if __name__ == "__main__":
    main()
