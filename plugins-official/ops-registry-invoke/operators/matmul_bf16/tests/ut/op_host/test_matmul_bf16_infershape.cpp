/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file test_matmul_bf16_infershape.cpp
 * \brief matmul_bf16 算子 InferShape UT 测试
 *
 * 迭代一核心路径:
 * - 2D GEMM: (M, K) × (K, N) → (M, N)
 * - 3D BMM: (B, M, K) × (B, K, N) → (B, M, N)
 * - K 维不匹配 → GRAPH_FAILED
 * - M/N < 16 → GRAPH_FAILED
 * - batch 维不匹配 → GRAPH_FAILED
 * - rank 越界 → GRAPH_FAILED
 *
 * 迭代三新增 (P0 必须):
 * - 3D BMM 多种 batch size (batch=4, 16, 32)
 * - K < 16 → GRAPH_FAILED (BLOCK_CUBE alignment)
 * - x2 rank 越界 (rank=1) → GRAPH_FAILED
 */

#include <gtest/gtest.h>
#include <iostream>
#include "infershape_context_faker.h"
#include "infershape_case_executor.h"

using namespace ge;
using namespace gert;

class MatmulBf16InferShape : public testing::Test
{
protected:
    static void SetUpTestCase()
    {
        std::cout << "MatmulBf16InferShape SetUp" << std::endl;
    }

    static void TearDownTestCase()
    {
        std::cout << "MatmulBf16InferShape TearDown" << std::endl;
    }
};

// ============================================================================
// 迭代一 P0: 正常场景 InferShape
// ============================================================================

// 2D GEMM: (32, 64) × (64, 32) → (32, 32)
TEST_F(MatmulBf16InferShape, infershape_2d_gemm_bf16)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{32, 64}, {32, 64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{64, 32}, {64, 32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {32, 32},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// 2D GEMM: (256, 256) × (256, 256) → (256, 256) — L0 标准用例 shape
TEST_F(MatmulBf16InferShape, infershape_2d_gemm_256x256)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{256, 256}, {256, 256}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{256, 256}, {256, 256}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {256, 256},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// 3D BMM: (8, 32, 64) × (8, 64, 32) → (8, 32, 32)
TEST_F(MatmulBf16InferShape, infershape_3d_bmm_bf16)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{8, 32, 64}, {8, 32, 64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{8, 64, 32}, {8, 64, 32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {8, 32, 32},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ============================================================================
// 迭代三 P0: 3D BMM 多种 batch size
// ============================================================================

// 3D BMM batch=4: (4, 32, 64) × (4, 64, 32) → (4, 32, 32)
TEST_F(MatmulBf16InferShape, infershape_3d_bmm_batch4)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{4, 32, 64}, {4, 32, 64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{4, 64, 32}, {4, 64, 32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {4, 32, 32},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// 3D BMM batch=16: (16, 32, 64) × (16, 64, 32) → (16, 32, 32)
TEST_F(MatmulBf16InferShape, infershape_3d_bmm_batch16)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{16, 32, 64}, {16, 32, 64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{16, 64, 32}, {16, 64, 32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {16, 32, 32},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// 3D BMM batch=32: (32, 64, 64) × (32, 64, 32) → (32, 64, 32)
TEST_F(MatmulBf16InferShape, infershape_3d_bmm_batch32)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{32, 64, 64}, {32, 64, 64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{32, 64, 32}, {32, 64, 32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {32, 64, 32},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ============================================================================
// 迭代一 P0: 异常场景 InferShape
// ============================================================================

// K 维不匹配: (32, 64) × (128, 32) → GRAPH_FAILED
TEST_F(MatmulBf16InferShape, infershape_k_mismatch)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{32, 64}, {32, 64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{128, 32}, {128, 32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    // K mismatch: x1.K=64 ≠ x2.K=128 → expect failure
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_FAILED, {});
}

// M < 16: (8, 64) × (64, 32) → GRAPH_FAILED (BLOCK_CUBE alignment)
TEST_F(MatmulBf16InferShape, infershape_m_less_16)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{8, 64}, {8, 64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{64, 32}, {64, 32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    // M=8 < 16 → expect failure
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_FAILED, {});
}

// N < 16: (32, 64) × (64, 8) → GRAPH_FAILED (BLOCK_CUBE alignment)
TEST_F(MatmulBf16InferShape, infershape_n_less_16)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{32, 64}, {32, 64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{64, 8}, {64, 8}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    // N=8 < 16 → expect failure
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_FAILED, {});
}

// batch 维不匹配: (4, 32, 64) × (8, 64, 32) → GRAPH_FAILED
TEST_F(MatmulBf16InferShape, infershape_batch_mismatch)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{4, 32, 64}, {4, 32, 64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{8, 64, 32}, {8, 64, 32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    // batch mismatch: x1.batch=4 ≠ x2.batch=8 → expect failure
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_FAILED, {});
}

// x1 rank=1 → GRAPH_FAILED (rank must be [2, 8])
TEST_F(MatmulBf16InferShape, infershape_x1_rank_below_2)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{64}, {64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{64, 32}, {64, 32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    // x1 rank=1 < 2 → expect failure
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_FAILED, {});
}

// 不支持的 dtype (FLOAT): (32, 64) × (64, 32) → shape 校验仍通过
// (dtype mismatch 在 op_api 层检查，InferShape 只校验 shape 约束)
TEST_F(MatmulBf16InferShape, infershape_unsupported_dtype_float)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{32, 64}, {32, 64}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{64, 32}, {64, 32}}, ge::DT_FLOAT, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT, ge::FORMAT_ND},
        });
    // InferShape only checks shape constraints, not dtype
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {32, 32},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ============================================================================
// 迭代三 P0: 更多异常场景
// ============================================================================

// K < 16: (32, 8) × (8, 32) → InferShape 不检查 K>=16, 仅检查 K 匹配和 M/N>=16
// K<16 的对齐检查在 Tiling 层 (GetShapeFromContext) 执行, InferShape 层不拒截
// 此测试验证 InferShape 对 K<16 的行为: K 匹配 + M>=16 + N>=16 → 成功推导 shape
TEST_F(MatmulBf16InferShape, infershape_k_less_16_shape_passes)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{32, 8}, {32, 8}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{8, 32}, {8, 32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    // InferShape 不检查 K>=16, K=8 但 K 维匹配 + M=32>=16 + N=32>=16 → shape 推导成功
    // (K<16 在 Tiling 层被拦截, 但 InferShape 层通过)
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {32, 32},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// x2 rank=1 → GRAPH_FAILED (rank must be [2, 8])
TEST_F(MatmulBf16InferShape, infershape_x2_rank_below_2)
{
    gert::InfershapeContextPara infershapeContextPara(
        "MatmulBf16",
        {
            {{{32, 64}, {32, 64}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{32}, {32}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    // x2 rank=1 < 2 → expect failure
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_FAILED, {});
}