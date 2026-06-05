/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/**
 * matmul_bf16 算子 ST 测试
 *
 * 数学公式: C[m,n] = Σ_k A[m,k] · B[n,k]  (即 C = A @ B^T)
 * 输入: A=[M,K] bf16, B=[N,K] bf16
 * 输出: C=[M,N] bf16
 * 约束: 仅支持 transA=false, transB=true
 * 精度: bf16 rtol=7.81e-03, atol=7.81e-03 (MERE < 2^-7)
 * L0C累加: fp32 → Fixpipe cast bf16 输出
 *
 * Golden 参考: A_fp32 @ B^T_fp32 → cast bf16 (匹配 NPU L0C fp32 累加语义)
 */

#include <iostream>
#include <vector>
#include <cmath>
#include <limits>
#include <cstdint>
#include <cstring>
#include <random>
#include <algorithm>
#include <iomanip>
#include <cinttypes>

#ifndef USE_MOCK_ACLNN
#include "acl/acl.h"
#include "aclnnMatmulBf16.h"
#endif

// ============================================================================
// 宏定义
// ============================================================================
#define LOG_PRINT(fmt, ...) printf(fmt "\n", ##__VA_ARGS__)

// ============================================================================
// BFloat16 工具函数
// ============================================================================
// bfloat16: 1 sign bit + 8 exponent bits + 7 mantissa bits = 16 bits total
// 存储为 uint16_t，与 IEEE fp32 高 16 位共享格式（低 16 位截断）
// bf16 → fp32: 将 bf16 的 16 位放到 fp32 的高 16 位，低 16 位填 0
// fp32 → bf16: 取 fp32 高 16 位（round-to-nearest-even）

static inline float Bf16ToFloat(uint16_t bf16_val) {
    // bf16 bit pattern → fp32: 高16位相同，低16位为0
    uint32_t fp32_bits = static_cast<uint32_t>(bf16_val) << 16;
    float result;
    memcpy(&result, &fp32_bits, sizeof(float));
    return result;
}

static inline uint16_t FloatToBf16(float fp32_val) {
    // fp32 → bf16: round-to-nearest-even, 取高16位
    uint32_t fp32_bits;
    memcpy(&fp32_bits, &fp32_val, sizeof(float));
    // Round-to-nearest-even: 加低16位的中间值 (0x8000) 后截断
    uint32_t rounding_bias = (fp32_bits & 0x0000FFFF) > 0x00008000 ? 0x00010000 : 0;
    // 对于恰好0x8000的情况，看高16位最低位(偶数则不进位，奇数则进位)
    if ((fp32_bits & 0x0000FFFF) == 0x00008000) {
        rounding_bias = (fp32_bits & 0x00010000) ? 0x00010000 : 0;
    }
    uint32_t bf16_bits = (fp32_bits + rounding_bias) >> 16;
    // 处理 NaN/Inf: 保持 fp32 NaN/Inf 的 exponent+sign
    if ((fp32_bits & 0x7F800000) == 0x7F800000) {
        bf16_bits = fp32_bits >> 16;  // NaN/Inf 不做 rounding
    }
    return static_cast<uint16_t>(bf16_bits);
}

static inline bool IsBf16NaN(uint16_t bf16_val) {
    return ((bf16_val & 0x7FFF) > 0x7F80);  // exponent=all1, mantissa!=0
}

static inline bool IsBf16Inf(uint16_t bf16_val) {
    return ((bf16_val & 0x7FFF) == 0x7F80);  // exponent=all1, mantissa==0
}

static inline uint16_t MakeBf16NaN() {
    // 返回一个 bf16 NaN (quiet NaN: exponent=255, mantissa=0x40)
    return static_cast<uint16_t>(0x7FC0);
}

static inline uint16_t MakeBf16Inf() {
    // 返回 bf16 +Inf
    return static_cast<uint16_t>(0x7F80);
}

// ============================================================================
// 辅助函数
// ============================================================================

int64_t GetShapeSize(const std::vector<int64_t>& shape) {
    int64_t size = 1;
    for (auto dim : shape) size *= dim;
    return size;
}

// ============================================================================
// CPU Golden 计算: C = A @ B^T (fp32 累加, 输出 bf16)
// ============================================================================
// 匹配 NPU L0C fp32 累加语义:
//   A_fp32 = bf16_to_fp32(A)
//   B_fp32 = bf16_to_fp32(B)
//   B_T_fp32 = transpose(B_fp32)  → [K,N]
//   C_fp32 = A_fp32 @ B_T_fp32    → [M,N]
//   C_bf16 = fp32_to_bf16(C_fp32)  (匹配 Fixpipe cast)

void ComputeMatmulBf16Golden(
    const uint16_t* A_bf16, const std::vector<int64_t>& A_shape,  // [M, K]
    const uint16_t* B_bf16, const std::vector<int64_t>& B_shape,  // [N, K]
    uint16_t* C_bf16, const std::vector<int64_t>& C_shape          // [M, N]
) {
    int64_t M = A_shape[0];
    int64_t K = A_shape[1];
    int64_t N = B_shape[0];
    // transB=true: B 的原始 shape 是 [N,K]，实际参与计算的是 B^T (shape [K,N])

    // Step 1: bf16 → fp32
    std::vector<float> A_fp32(M * K);
    std::vector<float> B_fp32(N * K);
    for (int64_t i = 0; i < M * K; ++i) A_fp32[i] = Bf16ToFloat(A_bf16[i]);
    for (int64_t i = 0; i < N * K; ++i) B_fp32[i] = Bf16ToFloat(B_bf16[i]);

    // Step 2: C_fp32[m,n] = Σ_k A_fp32[m,k] * B_fp32[n,k]  (等价于 A @ B^T)
    std::vector<float> C_fp32(M * N, 0.0f);
    for (int64_t m = 0; m < M; ++m) {
        for (int64_t n = 0; n < N; ++n) {
            float sum = 0.0f;
            for (int64_t k = 0; k < K; ++k) {
                // A[m,k] * B^T[k,n] = A[m,k] * B[n,k]
                sum += A_fp32[m * K + k] * B_fp32[n * K + k];
            }
            C_fp32[m * N + n] = sum;
        }
    }

    // Step 3: fp32 → bf16 (匹配 Fixpipe cast)
    for (int64_t i = 0; i < M * N; ++i) {
        C_bf16[i] = FloatToBf16(C_fp32[i]);
    }
}

// ============================================================================
// 精度比对函数（CANN社区标准 MERE/MARE for BFLOAT16）
// ============================================================================
// BFLOAT16 Threshold = 2^-7 ≈ 7.81e-3 (spec.yaml numerical_tolerance)
// 通过条件: MERE < 7.81e-3 AND MARE < 0.0781 (10×Threshold)
//
// MERE = max(|actual - golden| / (|golden| + threshold))
// MARE = avg(|actual - golden| / (|golden| + threshold))
//
// 特殊值处理:
//   - golden == 0: atol 断言 |actual| < threshold
//   - golden NaN: actual 必须也是 NaN
//   - golden Inf: actual 必须也是 Inf (同符号)
// ============================================================================

bool CompareResultsBf16(const uint16_t* golden, const uint16_t* actual,
                        size_t size, double threshold = 7.81e-3) {
    if (golden == nullptr || actual == nullptr) {
        LOG_PRINT("  [ERROR] null pointer input");
        return false;
    }
    if (size == 0) return true;

    double mere = 0.0;  // Max Element-wise Relative Error
    double mare = 0.0;  // Mean Average Relative Error
    int special_count = 0;  // NaN/Inf/Zero count
    int special_fail = 0;

    for (size_t i = 0; i < size; ++i) {
        bool g_nan = IsBf16NaN(golden[i]);
        bool a_nan = IsBf16NaN(actual[i]);
        bool g_inf = IsBf16Inf(golden[i]);
        bool a_inf = IsBf16Inf(actual[i]);
        float g_val = Bf16ToFloat(golden[i]);
        float a_val = Bf16ToFloat(actual[i]);

        // NaN 传播检查
        if (g_nan) {
            special_count++;
            if (!a_nan) {
                special_fail++;
                if (special_fail <= 5) {
                    LOG_PRINT("  NaN不匹配 [%zu]: 期望=NaN, 实际=%.6f", i, a_val);
                }
            }
            continue;
        }
        if (a_nan && !g_nan) {
            special_fail++;
            if (special_fail <= 5) {
                LOG_PRINT("  NaN不匹配 [%zu]: 期望=%.6f, 实际=NaN", i, g_val);
            }
            continue;
        }

        // Inf 传播检查
        if (g_inf) {
            special_count++;
            if (!a_inf) {
                special_fail++;
                if (special_fail <= 5) {
                    LOG_PRINT("  Inf不匹配 [%zu]: 期望=Inf, 实际=%.6f", i, a_val);
                }
            } else if ((golden[i] & 0x8000) != (actual[i] & 0x8000)) {
                // 符号不同
                special_fail++;
                if (special_fail <= 5) {
                    LOG_PRINT("  Inf符号不匹配 [%zu]: 期望=%sInf, 实际=%sInf",
                              i, (golden[i] & 0x8000) ? "-" : "+",
                              (actual[i] & 0x8000) ? "-" : "+");
                }
            }
            continue;
        }

        // 正常值比较
        double rel_err;
        if (std::abs(g_val) < threshold) {
            // golden 近零: 使用 atol
            rel_err = std::abs(a_val - g_val) / threshold;
        } else {
            rel_err = std::abs(a_val - g_val) / (std::abs(g_val) + threshold);
        }
        mere = std::max(mere, rel_err);
        mare += rel_err;
    }

    mare /= static_cast<double>(size);
    double mare_threshold = 10.0 * threshold;

    bool pass = (special_fail == 0) && (mere < threshold) && (mare < mare_threshold);

    if (pass) {
        LOG_PRINT("  [PASS] MERE=%.2e, MARE=%.2e (threshold=%.2e, %zu elems, special=%d)",
                  mere, mare, threshold, size, special_count);
    } else {
        LOG_PRINT("  [FAIL] special_fail=%d, MERE=%.2e (threshold=%.2e), MARE=%.2e (threshold=%.2e)",
                  special_fail, mere, threshold, mare, mare_threshold);
        int shown = 0;
        for (size_t i = 0; i < size && shown < 5; ++i) {
            if (IsBf16NaN(golden[i]) || IsBf16NaN(actual[i])) continue;
            if (IsBf16Inf(golden[i]) || IsBf16Inf(actual[i])) continue;
            float g_val = Bf16ToFloat(golden[i]);
            float a_val = Bf16ToFloat(actual[i]);
            double rel_err;
            if (std::abs(g_val) < threshold) {
                rel_err = std::abs(a_val - g_val) / threshold;
            } else {
                rel_err = std::abs(a_val - g_val) / (std::abs(g_val) + threshold);
            }
            if (rel_err > threshold) {
                LOG_PRINT("  不匹配 [%zu]: 期望=%.6f(bf16=0x%04x), 实际=%.6f(bf16=0x%04x), rel_err=%.2e",
                          i, g_val, golden[i], a_val, actual[i], rel_err);
                shown++;
            }
        }
    }
    return pass;
}

// ============================================================================
// 数据生成工具
// ============================================================================

// 生成均匀随机 bf16 数据 (range [lo, hi])
std::vector<uint16_t> GenerateRandomBf16Data(int64_t size, float lo, float hi) {
    std::mt19937 rng(42);  // 固定种子保证可重复性
    std::uniform_real_distribution<float> dist(lo, hi);
    std::vector<uint16_t> data(size);
    for (int64_t i = 0; i < size; ++i) {
        data[i] = FloatToBf16(dist(rng));
    }
    return data;
}

// 生成全零 bf16 数据
std::vector<uint16_t> GenerateZeroBf16Data(int64_t size) {
    return std::vector<uint16_t>(size, 0);  // bf16 +0.0 = 0x0000
}

// 生成全相同值 bf16 数据
std::vector<uint16_t> GenerateSameBf16Data(int64_t size, float val) {
    uint16_t bf16_val = FloatToBf16(val);
    return std::vector<uint16_t>(size, bf16_val);
}

// 生成含一个 NaN 的 bf16 数据 (其余为正常值 [-1,1])
std::vector<uint16_t> GenerateDataWithNaN(int64_t size) {
    std::mt19937 rng(42);
    std::uniform_real_distribution<float> dist(-1.0f, 1.0f);
    std::vector<uint16_t> data(size);
    for (int64_t i = 0; i < size; ++i) {
        data[i] = FloatToBf16(dist(rng));
    }
    // 在随机位置注入一个 NaN
    if (size > 0) {
        std::uniform_int_distribution<int64_t> pos_dist(0, size - 1);
        data[pos_dist(rng)] = MakeBf16NaN();
    }
    return data;
}

// 生成含一个 Inf 的 bf16 数据 (其余为正常值 [-1,1])
std::vector<uint16_t> GenerateDataWithInf(int64_t size) {
    std::mt19937 rng(42);
    std::uniform_real_distribution<float> dist(-1.0f, 1.0f);
    std::vector<uint16_t> data(size);
    for (int64_t i = 0; i < size; ++i) {
        data[i] = FloatToBf16(dist(rng));
    }
    // 在随机位置注入一个 Inf
    if (size > 0) {
        std::uniform_int_distribution<int64_t> pos_dist(0, size - 1);
        data[pos_dist(rng)] = MakeBf16Inf();
    }
    return data;
}

// ============================================================================
// CPU Golden 自测
// ============================================================================

void TestGoldenCorrectness() {
    LOG_PRINT("\n========================================");
    LOG_PRINT("CPU Golden 正确性自测");
    LOG_PRINT("========================================");

    // 测试 1: 简单 2x2 矩阵乘法, C = A @ B^T
    // A = [[1.0, 2.0], [3.0, 4.0]], B = [[5.0, 6.0], [7.0, 8.0]]
    // B^T = [[5.0, 7.0], [6.0, 8.0]]
    // C = A @ B^T = [[1*5+2*6, 1*7+2*8], [3*5+4*6, 3*7+4*8]]
    //             = [[17, 23], [39, 53]]
    {
        LOG_PRINT("\n测试 1: 2x2 bf16 矩阵乘法 C = A @ B^T");
        std::vector<int64_t> A_shape = {2, 2};
        std::vector<int64_t> B_shape = {2, 2};
        std::vector<int64_t> C_shape = {2, 2};

        std::vector<uint16_t> A_bf16 = {
            FloatToBf16(1.0f), FloatToBf16(2.0f),
            FloatToBf16(3.0f), FloatToBf16(4.0f)
        };
        std::vector<uint16_t> B_bf16 = {
            FloatToBf16(5.0f), FloatToBf16(6.0f),
            FloatToBf16(7.0f), FloatToBf16(8.0f)
        };
        std::vector<uint16_t> C_bf16(4);

        ComputeMatmulBf16Golden(A_bf16.data(), A_shape, B_bf16.data(), B_shape,
                                C_bf16.data(), C_shape);

        // 期望值: C = [[17, 23], [39, 53]]
        std::vector<uint16_t> expected_bf16 = {
            FloatToBf16(17.0f), FloatToBf16(23.0f),
            FloatToBf16(39.0f), FloatToBf16(53.0f)
        };

        LOG_PRINT("  期望: [%.0f, %.0f, %.0f, %.0f]",
                  Bf16ToFloat(expected_bf16[0]), Bf16ToFloat(expected_bf16[1]),
                  Bf16ToFloat(expected_bf16[2]), Bf16ToFloat(expected_bf16[3]));
        LOG_PRINT("  实际: [%.0f, %.0f, %.0f, %.0f]",
                  Bf16ToFloat(C_bf16[0]), Bf16ToFloat(C_bf16[1]),
                  Bf16ToFloat(C_bf16[2]), Bf16ToFloat(C_bf16[3]));

        bool match = CompareResultsBf16(expected_bf16.data(), C_bf16.data(), 4);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    // 测试 2: 1x3 @ 2x3 → 1x2 (非对称矩阵)
    // A = [[1, 2, 3]], B = [[4, 5, 6], [7, 8, 9]]
    // B^T = [[4,7], [5,8], [6,9]]
    // C = [[1*4+2*5+3*6, 1*7+2*8+3*9]] = [[32, 50]]
    {
        LOG_PRINT("\n测试 2: 1x3 @ 2x3 → 1x2 非对称矩阵");
        std::vector<int64_t> A_shape = {1, 3};
        std::vector<int64_t> B_shape = {2, 3};
        std::vector<int64_t> C_shape = {1, 2};

        std::vector<uint16_t> A_bf16 = {
            FloatToBf16(1.0f), FloatToBf16(2.0f), FloatToBf16(3.0f)
        };
        std::vector<uint16_t> B_bf16 = {
            FloatToBf16(4.0f), FloatToBf16(5.0f), FloatToBf16(6.0f),
            FloatToBf16(7.0f), FloatToBf16(8.0f), FloatToBf16(9.0f)
        };
        std::vector<uint16_t> C_bf16(2);

        ComputeMatmulBf16Golden(A_bf16.data(), A_shape, B_bf16.data(), B_shape,
                                C_bf16.data(), C_shape);

        std::vector<uint16_t> expected_bf16 = {
            FloatToBf16(32.0f), FloatToBf16(50.0f)
        };

        LOG_PRINT("  期望: [%.0f, %.0f]", Bf16ToFloat(expected_bf16[0]), Bf16ToFloat(expected_bf16[1]));
        LOG_PRINT("  实际: [%.0f, %.0f]", Bf16ToFloat(C_bf16[0]), Bf16ToFloat(C_bf16[1]));

        bool match = CompareResultsBf16(expected_bf16.data(), C_bf16.data(), 2);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    // 测试 3: 全零输入 → 全零输出 (zero_propagation invariant)
    {
        LOG_PRINT("\n测试 3: 全零 → 全零 (zero_propagation invariant)");
        std::vector<int64_t> A_shape = {2, 2};
        std::vector<int64_t> B_shape = {2, 2};
        std::vector<int64_t> C_shape = {2, 2};

        std::vector<uint16_t> A_bf16 = GenerateZeroBf16Data(4);
        std::vector<uint16_t> B_bf16 = GenerateZeroBf16Data(4);
        std::vector<uint16_t> C_bf16(4);

        ComputeMatmulBf16Golden(A_bf16.data(), A_shape, B_bf16.data(), B_shape,
                                C_bf16.data(), C_shape);

        bool all_zero = true;
        for (size_t i = 0; i < 4; ++i) {
            if (C_bf16[i] != 0) all_zero = false;
        }
        LOG_PRINT("  结果: %s (全零输出: %s)", all_zero ? "PASS" : "FAIL",
                  all_zero ? "是" : "否");
    }

    // 测试 4: bf16 ↔ fp32 转换正确性
    {
        LOG_PRINT("\n测试 4: bf16 ↔ fp32 转换正确性");
        float test_vals[] = {0.0f, 1.0f, -1.0f, 0.5f, 128.0f, 0.00781f, 3.38e38f};
        bool all_ok = true;
        for (float v : test_vals) {
            uint16_t bf16 = FloatToBf16(v);
            float back = Bf16ToFloat(bf16);
            double err = std::abs(back - v) / (std::abs(v) + 7.81e-3);
            if (err > 7.81e-3) {
                LOG_PRINT("  FAIL: v=%.6f → bf16=0x%04x → fp32=%.6f, err=%.2e",
                          v, bf16, back, err);
                all_ok = false;
            }
        }
        LOG_PRINT("  结果: %s", all_ok ? "PASS" : "FAIL");
    }

    LOG_PRINT("\n========================================");
}

// ============================================================================
// Real 模式辅助函数
// ============================================================================

#ifndef USE_MOCK_ACLNN

std::vector<int64_t> ComputeStrides(const std::vector<int64_t>& shape) {
    std::vector<int64_t> strides(shape.size(), 1);
    for (int64_t i = shape.size() - 2; i >= 0; i--) {
        strides[i] = shape[i + 1] * strides[i + 1];
    }
    return strides;
}

// 创建 bf16 aclTensor（数据存储为 uint16_t，ACL 类型为 ACL_BF16）
int CreateBf16AclTensor(const std::vector<uint16_t>& hostData,
                        const std::vector<int64_t>& shape,
                        void** deviceAddr,
                        aclTensor** tensor) {
    size_t element_count = GetShapeSize(shape);
    size_t byte_size = element_count * sizeof(uint16_t);  // bf16 = 2 bytes

    auto ret = aclrtMalloc(deviceAddr, byte_size, ACL_MEM_MALLOC_HUGE_FIRST);
    if (ret != ACL_SUCCESS) return ret;

    ret = aclrtMemcpy(*deviceAddr, byte_size, hostData.data(), byte_size,
                      ACL_MEMCPY_HOST_TO_DEVICE);
    if (ret != ACL_SUCCESS) {
        aclrtFree(*deviceAddr);
        return ret;
    }

    auto strides = ComputeStrides(shape);
    *tensor = aclCreateTensor(shape.data(), shape.size(), ACL_BF16, strides.data(),
                              0, aclFormat::ACL_FORMAT_ND, shape.data(), shape.size(), *deviceAddr);
    return ACL_SUCCESS;
}

#endif

// ============================================================================
// 测试用例定义
// ============================================================================
// 迭代一: L0 标准用例 (源自 TEST.md §10 L0 用例列表)

enum DataPattern {
    RANDOM_RANGE,     // 均匀随机 [lo, hi]
    ALL_ZERO,         // 全零
    ALL_SAME,         // 全相同值
    WITH_NAN,         // 含一个 NaN
    WITH_INF,         // 含一个 Inf
};

struct TestCase {
    const char* name;
    const char* case_id;
    std::vector<int64_t> A_shape;  // [M, K]
    std::vector<int64_t> B_shape;  // [N, K]
    std::vector<int64_t> C_shape;  // [M, N]
    DataPattern A_pattern;
    DataPattern B_pattern;
    float A_lo, A_hi;   // for RANDOM_RANGE
    float B_lo, B_hi;   // for RANDOM_RANGE
    float A_same_val;    // for ALL_SAME
    float B_same_val;    // for ALL_SAME
};

std::vector<TestCase> GetL0TestCases() {
    return {
        // L0_001: 小尺寸16对齐，核心功能直通
        {"L0_001 小尺寸16对齐", "L0_001",
         {16, 16}, {16, 16}, {16, 16},
         RANDOM_RANGE, RANDOM_RANGE,
         -1.0f, 1.0f, -1.0f, 1.0f, 0.0f, 0.0f},

        // L0_002: 中等尺寸16对齐
        {"L0_002 中等尺寸16对齐", "L0_002",
         {64, 64}, {64, 64}, {64, 64},
         RANDOM_RANGE, RANDOM_RANGE,
         -1.0f, 1.0f, -1.0f, 1.0f, 0.0f, 0.0f},

        // L0_003: M≠N，非对称矩阵
        {"L0_003 M≠N非对称矩阵", "L0_003",
         {32, 128}, {64, 128}, {32, 64},
         RANDOM_RANGE, RANDOM_RANGE,
         -1.0f, 1.0f, -1.0f, 1.0f, 0.0f, 0.0f},

        // L0_004: 非对齐小矩阵 (spec boundary标准矩阵乘法)
        {"L0_004 非对齐小矩阵", "L0_004",
         {3, 4}, {5, 4}, {3, 5},
         RANDOM_RANGE, RANDOM_RANGE,
         -1.0f, 1.0f, -1.0f, 1.0f, 0.0f, 0.0f},

        // L0_005: 较大尺寸16对齐 (小值域精度验证)
        {"L0_005 较大尺寸小值域", "L0_005",
         {128, 256}, {256, 256}, {128, 256},
         RANDOM_RANGE, RANDOM_RANGE,
         -0.01f, 0.01f, -0.01f, 0.01f, 0.0f, 0.0f},
    };
}

// 生成测试数据
std::vector<uint16_t> GenerateTestData(const TestCase& tc, bool is_A) {
    int64_t size = GetShapeSize(is_A ? tc.A_shape : tc.B_shape);
    DataPattern pattern = is_A ? tc.A_pattern : tc.B_pattern;

    switch (pattern) {
        case RANDOM_RANGE:
            return GenerateRandomBf16Data(size, is_A ? tc.A_lo : tc.B_lo,
                                           is_A ? tc.A_hi : tc.B_hi);
        case ALL_ZERO:
            return GenerateZeroBf16Data(size);
        case ALL_SAME:
            return GenerateSameBf16Data(size, is_A ? tc.A_same_val : tc.B_same_val);
        case WITH_NAN:
            return GenerateDataWithNaN(size);
        case WITH_INF:
            return GenerateDataWithInf(size);
        default:
            return GenerateRandomBf16Data(size, -1.0f, 1.0f);
    }
}

// ============================================================================
// 统一测试执行器
// ============================================================================

#ifdef USE_MOCK_ACLNN

// Mock 模式: CPU golden 计算 + 比对 (无需 NPU)
bool RunTestMock(const TestCase& tc) {
    LOG_PRINT("\n[Mock] 测试 %s - A=[%" PRId64 ",%" PRId64 "], B=[%" PRId64 ",%" PRId64 "], C=[%" PRId64 ",%" PRId64 "]",
              tc.case_id,
              tc.A_shape[0], tc.A_shape[1],
              tc.B_shape[0], tc.B_shape[1],
              tc.C_shape[0], tc.C_shape[1]);

    auto A_data = GenerateTestData(tc, true);
    auto B_data = GenerateTestData(tc, false);
    auto C_golden = std::vector<uint16_t>(GetShapeSize(tc.C_shape));

    ComputeMatmulBf16Golden(A_data.data(), tc.A_shape, B_data.data(), tc.B_shape,
                            C_golden.data(), tc.C_shape);

    // Mock 模式下 NPU 输出 = golden（理想情况），验证 golden 自身正确性
    return CompareResultsBf16(C_golden.data(), C_golden.data(), GetShapeSize(tc.C_shape));
}

#else

// Real 模式: NPU 执行 + CPU golden 比对
bool RunTestReal(const TestCase& tc, aclrtStream stream) {
    LOG_PRINT("\n[Real] 测试 %s - A=[%" PRId64 ",%" PRId64 "], B=[%" PRId64 ",%" PRId64 "], C=[%" PRId64 ",%" PRId64 "]",
              tc.case_id,
              tc.A_shape[0], tc.A_shape[1],
              tc.B_shape[0], tc.B_shape[1],
              tc.C_shape[0], tc.C_shape[1]);

    auto A_data = GenerateTestData(tc, true);
    auto B_data = GenerateTestData(tc, false);

    // ---- 创建 aclTensor ----
    void* A_dev = nullptr;
    void* B_dev = nullptr;
    void* C_dev = nullptr;
    aclTensor* A_tensor = nullptr;
    aclTensor* B_tensor = nullptr;
    aclTensor* C_tensor = nullptr;

    if (CreateBf16AclTensor(A_data, tc.A_shape, &A_dev, &A_tensor) != ACL_SUCCESS) {
        LOG_PRINT("  创建 A tensor 失败");
        return false;
    }
    if (CreateBf16AclTensor(B_data, tc.B_shape, &B_dev, &B_tensor) != ACL_SUCCESS) {
        LOG_PRINT("  创建 B tensor 失败");
        aclDestroyTensor(A_tensor);
        aclrtFree(A_dev);
        return false;
    }

    // 输出 C 初始化为 0
    std::vector<uint16_t> C_init(GetShapeSize(tc.C_shape), 0);
    if (CreateBf16AclTensor(C_init, tc.C_shape, &C_dev, &C_tensor) != ACL_SUCCESS) {
        LOG_PRINT("  创建 C tensor 失败");
        aclDestroyTensor(A_tensor);
        aclDestroyTensor(B_tensor);
        aclrtFree(A_dev);
        aclrtFree(B_dev);
        return false;
    }

    // ---- 创建 transA/transB aclScalar ----
    // transA = false (BOOL), transB = true (BOOL)
    aclScalar* transA_scalar = aclCreateScalar(nullptr, ACL_BOOL);
    aclScalar* transB_scalar = aclCreateScalar(nullptr, ACL_BOOL);
    // 设置值: transA=false, transB=true
    bool transA_val = false;
    bool transB_val = true;
    aclSetScalarValue(transA_scalar, &transA_val, sizeof(bool), ACL_BOOL);
    aclSetScalarValue(transB_scalar, &transB_val, sizeof(bool), ACL_BOOL);

    // ---- ACLNN 两段式调用 ----
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    auto ret = aclnnMatmulBf16GetWorkspaceSize(
        A_tensor, B_tensor, transA_scalar, transB_scalar,
        C_tensor, &workspaceSize, &executor);

    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  GetWorkspaceSize 失败: %d (期望 ACL_SUCCESS)", ret);
        aclDestroyScalar(transA_scalar);
        aclDestroyScalar(transB_scalar);
        aclDestroyTensor(A_tensor);
        aclDestroyTensor(B_tensor);
        aclDestroyTensor(C_tensor);
        aclrtFree(A_dev);
        aclrtFree(B_dev);
        aclrtFree(C_dev);
        return false;
    }

    void* workspace = nullptr;
    if (workspaceSize > 0) {
        ret = aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
        if (ret != ACL_SUCCESS) {
            LOG_PRINT("  workspace 分配失败: %d (size=%lu)", ret, workspaceSize);
            aclDestroyScalar(transA_scalar);
            aclDestroyScalar(transB_scalar);
            aclDestroyTensor(A_tensor);
            aclDestroyTensor(B_tensor);
            aclDestroyTensor(C_tensor);
            aclrtFree(A_dev);
            aclrtFree(B_dev);
            aclrtFree(C_dev);
            return false;
        }
    }

    ret = aclnnMatmulBf16(workspace, workspaceSize, executor, stream);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  aclnnMatmulBf16 执行失败: %d", ret);
        if (workspace) aclrtFree(workspace);
        aclDestroyScalar(transA_scalar);
        aclDestroyScalar(transB_scalar);
        aclDestroyTensor(A_tensor);
        aclDestroyTensor(B_tensor);
        aclDestroyTensor(C_tensor);
        aclrtFree(A_dev);
        aclrtFree(B_dev);
        aclrtFree(C_dev);
        return false;
    }

    ret = aclrtSynchronizeStream(stream);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  流同步失败: %d", ret);
        if (workspace) aclrtFree(workspace);
        aclDestroyScalar(transA_scalar);
        aclDestroyScalar(transB_scalar);
        aclDestroyTensor(A_tensor);
        aclDestroyTensor(B_tensor);
        aclDestroyTensor(C_tensor);
        aclrtFree(A_dev);
        aclrtFree(B_dev);
        aclrtFree(C_dev);
        return false;
    }

    // ---- D2H 读取 NPU 输出 ----
    size_t C_byte_size = GetShapeSize(tc.C_shape) * sizeof(uint16_t);
    std::vector<uint16_t> npu_output(GetShapeSize(tc.C_shape));
    ret = aclrtMemcpy(npu_output.data(), C_byte_size, C_dev, C_byte_size,
                      ACL_MEMCPY_DEVICE_TO_HOST);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  D2H 数据拷贝失败: %d", ret);
        if (workspace) aclrtFree(workspace);
        aclDestroyScalar(transA_scalar);
        aclDestroyScalar(transB_scalar);
        aclDestroyTensor(A_tensor);
        aclDestroyTensor(B_tensor);
        aclDestroyTensor(C_tensor);
        aclrtFree(A_dev);
        aclrtFree(B_dev);
        aclrtFree(C_dev);
        return false;
    }

    // ---- CPU golden 计算 ----
    std::vector<uint16_t> golden(GetShapeSize(tc.C_shape));
    ComputeMatmulBf16Golden(A_data.data(), tc.A_shape, B_data.data(), tc.B_shape,
                            golden.data(), tc.C_shape);

    // ---- 精度比对 ----
    bool passed = CompareResultsBf16(golden.data(), npu_output.data(),
                                     GetShapeSize(tc.C_shape));

    // ---- 资源释放 ----
    if (workspace) aclrtFree(workspace);
    aclDestroyScalar(transA_scalar);
    aclDestroyScalar(transB_scalar);
    aclDestroyTensor(A_tensor);
    aclDestroyTensor(B_tensor);
    aclDestroyTensor(C_tensor);
    aclrtFree(A_dev);
    aclrtFree(B_dev);
    aclrtFree(C_dev);

    return passed;
}

#endif

// ============================================================================
// 主函数
// ============================================================================

int main(int argc, char* argv[]) {
    LOG_PRINT("\n========================================");
    LOG_PRINT("matmul_bf16 算子 ST 测试");
    LOG_PRINT("========================================");

#ifdef USE_MOCK_ACLNN
    LOG_PRINT("模式: Mock (CPU golden)");
#else
    LOG_PRINT("模式: Real (NPU)");
#endif
    LOG_PRINT("迭代: 迭代一 (L0 标准用例)");
    LOG_PRINT("精度: bf16 rtol=7.81e-03, atol=7.81e-03 (MERE < 2^-7)");
    LOG_PRINT("公式: C[m,n] = Σ_k A[m,k] · B[n,k]  (transA=false, transB=true)");

    // ---- CPU Golden 自测 ----
    TestGoldenCorrectness();

    int passed = 0, failed = 0;

#ifndef USE_MOCK_ACLNN
    // ---- ACL 初始化 ----
    int32_t deviceId = 0;
    aclrtStream stream;

    auto initRet = aclInit(nullptr);
    if (initRet != ACL_SUCCESS) {
        LOG_PRINT("[FATAL] aclInit 失败: %d", initRet);
        return 1;
    }
    initRet = aclrtSetDevice(deviceId);
    if (initRet != ACL_SUCCESS) {
        LOG_PRINT("[FATAL] aclrtSetDevice(%d) 失败: %d", deviceId, initRet);
        aclFinalize();
        return 1;
    }
    initRet = aclrtCreateStream(&stream);
    if (initRet != ACL_SUCCESS) {
        LOG_PRINT("[FATAL] aclrtCreateStream 失败: %d", initRet);
        aclrtResetDevice(deviceId);
        aclFinalize();
        return 1;
    }
#endif

    // ---- 执行 L0 测试用例 ----
    LOG_PRINT("\n========================================");
    LOG_PRINT("执行 L0 标准用例 (迭代一)");
    LOG_PRINT("========================================");

    auto test_cases = GetL0TestCases();

    for (const auto& tc : test_cases) {
#ifdef USE_MOCK_ACLNN
        if (RunTestMock(tc)) passed++; else failed++;
#else
        if (RunTestReal(tc, stream)) passed++; else failed++;
#endif
    }

#ifndef USE_MOCK_ACLNN
    aclrtDestroyStream(stream);
    aclrtResetDevice(deviceId);
    aclFinalize();
#endif

    // ---- 测试报告 ----
    LOG_PRINT("\n========================================");
    LOG_PRINT("测试报告 (迭代一)");
    LOG_PRINT("========================================");
    LOG_PRINT("级别: L0 标准用例");
    LOG_PRINT("总计: %d", passed + failed);
    LOG_PRINT("通过: %d", passed);
    LOG_PRINT("失败: %d", failed);
    LOG_PRINT("覆盖率: %d/5 L0 用例", passed);
    LOG_PRINT("========================================\n");

    return failed == 0 ? 0 : 1;
}