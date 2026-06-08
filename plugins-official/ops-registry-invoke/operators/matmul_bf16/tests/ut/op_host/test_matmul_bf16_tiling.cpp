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
 * \file test_matmul_bf16_tiling.cpp
 * \brief matmul_bf16 算子 Tiling UT 测试
 *
 * 迭代一核心路径:
 * - 2D GEMM bf16 (transB=true) — Tiling 基本验证
 * - 3D BMM — Tiling batch 处理
 * - 异常: K < 16, M/N < 16, K mismatch
 *
 * 迭代二新增:
 * - transB=true 分支: 显式属性传递 + transB 字段验证
 * - transB=false 分支: 显式属性传递（迭代三改为拒截）
 * - 多 shape 覆盖 (小/中/大) transB=true 分支
 *
 * 迭代三新增 (P0 必须):
 * - transB=false 明确拒截: registry-invoke 路径不支持 transB=false (opbuild 限制)
 * - TilingData.batch 字段验证: 2D→batch=1, 3D→batch=x1Shape[0]
 * - TilingKey 不再硬编码验证 (SWAT 动态生成, 仅打印)
 * - 3D BMM 多种 batch size (batch=4, 16, 32)
 * - transA=true 场景更新: transA=true+transB=false → GRAPH_FAILED (transB 拒截优先)
 *
 * NOTE: matmul_bf16 使用 MatmulTilingSwatRegistry (SWAT Tiling 引擎)。
 * TilingKey 由 SWAT 框架动态计算，不使用简单的 0/1 编码。
 * 测试重点验证:
 * 1. Tiling 函数返回 GRAPH_SUCCESS (成功) 或 GRAPH_FAILED (失败)
 * 2. 成功时 TilingData 包含有效切分参数 (usedCoreNum > 0, baseM/baseN/baseK >= 16)
 * 3. TilingData.transB 字段与属性匹配 (transB=true → transB=1)
 * 4. TilingData.batch 字段与输入 shape 匹配 (2D→1, 3D→x1Shape[0])
 * 5. transB=false → GRAPH_FAILED (registry-invoke 路径不支持)
 */

#include <iostream>
#include <gtest/gtest.h>
#include "tiling_context_faker.h"
#include "tiling_case_executor.h"
#include "matmul_bf16_tiling_data.h"
#include "any_value.h"

namespace MatmulBf16UT {
using namespace std;
using namespace ge;
using namespace gert;

static const std::string OP_NAME = "MatmulBf16";

// ============================================================================
// CompileInfo for matmul_bf16 (empty struct, no platform-specific fields)
// ============================================================================
struct MatmulBf16CompileInfo {
} compileInfo;

class MatmulBf16TilingTest : public testing::Test
{
protected:
    static void SetUpTestCase()
    {
        std::cout << "MatmulBf16TilingTest SetUp." << std::endl;
    }

    static void TearDownTestCase()
    {
        std::cout << "MatmulBf16TilingTest TearDown." << std::endl;
    }
};

// ============================================================================
// Helper (迭代一): 构建 TilingContextPara 不带属性（默认 transB=true）
// 不验证 batch 字段（迭代一未引入 batch）
// ============================================================================
static void RunTilingAndVerify(
    const std::string& caseName,
    const std::initializer_list<int64_t>& x1Shape,
    const std::initializer_list<int64_t>& x2Shape,
    const std::initializer_list<int64_t>& yShape,
    ge::graphStatus expectStatus,
    bool checkValidTilingData = false)
{
    std::cout << "[TEST_CASE] " << caseName << std::endl;

    gert::StorageShape x1S = {x1Shape, x1Shape};
    gert::StorageShape x2S = {x2Shape, x2Shape};
    gert::StorageShape yS  = {yShape, yShape};

    std::vector<gert::TilingContextPara::TensorDescription> inputDesc = {
        {x1S, ge::DT_BF16, ge::FORMAT_ND},
        {x2S, ge::DT_BF16, ge::FORMAT_ND},
    };
    std::vector<gert::TilingContextPara::TensorDescription> outputDesc = {
        {yS, ge::DT_BF16, ge::FORMAT_ND},
    };

    gert::TilingContextPara para(
        OP_NAME,
        inputDesc,
        outputDesc,
        &compileInfo,
        4,        // coreNum (Ascend950 AIC 核数)
        248000,   // ubSize (Ascend950 UB)
        8192      // tilingDataMaxSize
    );

    // 执行 tiling 并获取结果
    TilingInfo tilingInfo;
    bool tilingSucceeded = ExecuteTiling(para, tilingInfo);

    // 验证返回状态
    if (expectStatus == ge::GRAPH_SUCCESS) {
        EXPECT_TRUE(tilingSucceeded) << "Tiling should succeed for " << caseName;

        if (tilingSucceeded && checkValidTilingData) {
            // 解析 TilingData 并验证关键切分参数
            EXPECT_TRUE(tilingInfo.tilingDataSize >= sizeof(MatmulBf16TilingData))
                << "TilingData size should >= MatmulBf16TilingData struct size";

            if (tilingInfo.tilingDataSize >= sizeof(MatmulBf16TilingData)) {
                MatmulBf16TilingData* td = reinterpret_cast<MatmulBf16TilingData*>(tilingInfo.tilingData.get());

                // 验证 M/N/K 与输入 shape 一致
                std::cout << "  TilingData: m=" << td->m << ", n=" << td->n
                          << ", k=" << td->k << ", usedCoreNum=" << td->usedCoreNum
                          << ", baseM=" << td->baseM << ", baseN=" << td->baseN
                          << ", baseK=" << td->baseK << ", kL1=" << td->kL1
                          << ", batch=" << td->batch << std::endl;

                EXPECT_GT(td->usedCoreNum, 0u) << "usedCoreNum should > 0";
                EXPECT_GE(td->baseM, 16u) << "baseM should >= 16 (BLOCK_CUBE alignment)";
                EXPECT_GE(td->baseN, 16u) << "baseN should >= 16 (BLOCK_CUBE alignment)";
                EXPECT_GE(td->baseK, 16u) << "baseK should >= 16 (BLOCK_CUBE alignment)";
                EXPECT_GT(td->kL1, 0u) << "kL1 should > 0";
                EXPECT_EQ(td->l1BufferNum, 2u) << "l1BufferNum should == 2 (双缓冲)";
            }
        }
    } else {
        EXPECT_FALSE(tilingSucceeded) << "Tiling should fail for " << caseName;
    }
}

// ============================================================================
// Helper (迭代三): 带 transB 属性的 Tiling 测试
// 验证: TilingData.transB 字段 + batch 字段 + 有效切分参数
// NOTE: TilingKey 由 SWAT 动态生成，不硬编码验证，仅打印供参考
// ============================================================================
static void RunTilingAndVerifyWithTransB(
    const std::string& caseName,
    const std::initializer_list<int64_t>& x1Shape,
    const std::initializer_list<int64_t>& x2Shape,
    const std::initializer_list<int64_t>& yShape,
    bool transA,
    bool transB,
    uint64_t expectBatch,
    ge::graphStatus expectStatus)
{
    std::cout << "[TEST_CASE] " << caseName << " (transA=" << transA << ", transB=" << transB << ")" << std::endl;

    gert::StorageShape x1S = {x1Shape, x1Shape};
    gert::StorageShape x2S = {x2Shape, x2Shape};
    gert::StorageShape yS  = {yShape, yShape};

    std::vector<gert::TilingContextPara::TensorDescription> inputDesc = {
        {x1S, ge::DT_BF16, ge::FORMAT_ND},
        {x2S, ge::DT_BF16, ge::FORMAT_ND},
    };
    std::vector<gert::TilingContextPara::TensorDescription> outputDesc = {
        {yS, ge::DT_BF16, ge::FORMAT_ND},
    };

    // 属性: transpose_a (index 0), transpose_b (index 1)
    // 顺序必须与 op_def.cpp 定义一致
    std::vector<gert::TilingContextPara::OpAttr> attrs = {
        gert::TilingContextPara::OpAttr("transpose_a", Ops::Math::AnyValue::CreateFrom<bool>(transA)),
        gert::TilingContextPara::OpAttr("transpose_b", Ops::Math::AnyValue::CreateFrom<bool>(transB)),
    };

    gert::TilingContextPara para(
        OP_NAME,
        inputDesc,
        outputDesc,
        attrs,
        &compileInfo,
        4,        // coreNum (Ascend950 AIC 核数)
        248000,   // ubSize (Ascend950 UB)
        8192      // tilingDataMaxSize
    );

    // 执行 tiling 并获取结果
    TilingInfo tilingInfo;
    bool tilingSucceeded = ExecuteTiling(para, tilingInfo);

    // 验证返回状态
    if (expectStatus == ge::GRAPH_SUCCESS) {
        EXPECT_TRUE(tilingSucceeded) << "Tiling should succeed for " << caseName;

        if (tilingSucceeded) {
            // 打印 TilingKey (SWAT 动态生成，不硬编码验证)
            std::cout << "  TilingKey: " << tilingInfo.tilingKey << " (SWAT dynamic)" << std::endl;

            // 解析 TilingData 并验证关键切分参数 + transB/batch 字段
            EXPECT_TRUE(tilingInfo.tilingDataSize >= sizeof(MatmulBf16TilingData))
                << "TilingData size should >= MatmulBf16TilingData struct size";

            if (tilingInfo.tilingDataSize >= sizeof(MatmulBf16TilingData)) {
                MatmulBf16TilingData* td = reinterpret_cast<MatmulBf16TilingData*>(tilingInfo.tilingData.get());

                std::cout << "  TilingData: m=" << td->m << ", n=" << td->n
                          << ", k=" << td->k << ", usedCoreNum=" << td->usedCoreNum
                          << ", baseM=" << td->baseM << ", baseN=" << td->baseN
                          << ", baseK=" << td->baseK << ", kL1=" << td->kL1
                          << ", transB=" << td->transB << ", batch=" << td->batch << std::endl;

                // [迭代三] 验证 transB 字段与属性匹配 (仅 transB=true 有效)
                uint8_t expectedTransBValue = transB ? 1 : 0;
                EXPECT_EQ(td->transB, expectedTransBValue)
                    << "TilingData.transB mismatch for " << caseName
                    << ": expected=" << expectedTransBValue << ", got=" << td->transB;

                // [迭代三] 验证 batch 字段与输入 shape 匹配
                // 2D: batch=1, 3D+: batch=x1Shape[0]
                EXPECT_EQ(td->batch, static_cast<uint32_t>(expectBatch))
                    << "TilingData.batch mismatch for " << caseName
                    << ": expected=" << expectBatch << ", got=" << td->batch;

                // 验证有效切分参数
                EXPECT_GT(td->usedCoreNum, 0u) << "usedCoreNum should > 0";
                EXPECT_GE(td->baseM, 16u) << "baseM should >= 16 (BLOCK_CUBE alignment)";
                EXPECT_GE(td->baseN, 16u) << "baseN should >= 16 (BLOCK_CUBE alignment)";
                EXPECT_GE(td->baseK, 16u) << "baseK should >= 16 (BLOCK_CUBE alignment)";
                EXPECT_GT(td->kL1, 0u) << "kL1 should > 0";
                EXPECT_EQ(td->l1BufferNum, 2u) << "l1BufferNum should == 2 (双缓冲)";

                // 验证 M/N/K 与输入 shape 一致
                // 从 x1Shape 推导: M=x1[-2], K=x1[-1], N=x2[-1]
                std::vector<int64_t> x1Vec(x1Shape);
                std::vector<int64_t> x2Vec(x2Shape);
                EXPECT_EQ(td->m, static_cast<uint32_t>(x1Vec[x1Vec.size() - 2]))
                    << "TilingData.m should match x1.shape[-2]";
                EXPECT_EQ(td->n, static_cast<uint32_t>(x2Vec[x2Vec.size() - 1]))
                    << "TilingData.n should match x2.shape[-1]";
                EXPECT_EQ(td->k, static_cast<uint32_t>(x1Vec[x1Vec.size() - 1]))
                    << "TilingData.k should match x1.shape[-1]";
            }
        }
    } else {
        EXPECT_FALSE(tilingSucceeded) << "Tiling should fail for " << caseName;
    }
}

// ============================================================================
// 迭代一 P0: 正常场景 Tiling (无属性，默认 transB=true)
// ============================================================================

// 2D GEMM: (256, 256) × (256, 256) → (256, 256) — L0 标准用例 shape
TEST_F(MatmulBf16TilingTest, tiling_2d_256x256)
{
    RunTilingAndVerify("matmul_bf16_2d_256x256",
        {256, 256}, {256, 256}, {256, 256},
        ge::GRAPH_SUCCESS, true);
}

// 2D GEMM: (32, 64) × (64, 32) → (32, 32)
TEST_F(MatmulBf16TilingTest, tiling_2d_32x64x32)
{
    RunTilingAndVerify("matmul_bf16_2d_32x64x32",
        {32, 64}, {64, 32}, {32, 32},
        ge::GRAPH_SUCCESS, true);
}

// 3D BMM: (8, 32, 64) × (8, 64, 32) → (8, 32, 32)
TEST_F(MatmulBf16TilingTest, tiling_3d_bmm)
{
    RunTilingAndVerify("matmul_bf16_3d_bmm_8x32x64x32",
        {8, 32, 64}, {8, 64, 32}, {8, 32, 32},
        ge::GRAPH_SUCCESS, true);
}

// 2D GEMM: (128, 256) × (256, 128) → (128, 128) — 非 256×256 标准形状
TEST_F(MatmulBf16TilingTest, tiling_2d_128x256x128)
{
    RunTilingAndVerify("matmul_bf16_2d_128x256x128",
        {128, 256}, {256, 128}, {128, 128},
        ge::GRAPH_SUCCESS, true);
}

// ============================================================================
// 迭代一 P0: 异常场景 Tiling
// ============================================================================

// M < 16: (8, 64) × (64, 32) → GRAPH_FAILED (BLOCK_CUBE alignment)
TEST_F(MatmulBf16TilingTest, tiling_m_less_16)
{
    RunTilingAndVerify("matmul_bf16_m_less_16",
        {8, 64}, {64, 32}, {8, 32},
        ge::GRAPH_FAILED);
}

// N < 16: (32, 64) × (64, 8) → GRAPH_FAILED (BLOCK_CUBE alignment)
TEST_F(MatmulBf16TilingTest, tiling_n_less_16)
{
    RunTilingAndVerify("matmul_bf16_n_less_16",
        {32, 64}, {64, 8}, {32, 8},
        ge::GRAPH_FAILED);
}

// K 维不匹配: (32, 64) × (128, 32) → GRAPH_FAILED
TEST_F(MatmulBf16TilingTest, tiling_k_mismatch)
{
    RunTilingAndVerify("matmul_bf16_k_mismatch",
        {32, 64}, {128, 32}, {32, 32},
        ge::GRAPH_FAILED);
}

// ============================================================================
// 迭代三 P0: transB=true 分支 Tiling (显式属性 + transB/batch 字段验证)
// NOTE: TilingKey 由 SWAT 动态生成，不硬编码验证
// ============================================================================

// transB=true 2D GEMM: (256, 256) × (256, 256) → transB=1, batch=1
TEST_F(MatmulBf16TilingTest, tiling_transB_true_2d_256x256)
{
    RunTilingAndVerifyWithTransB("transB_true_2d_256x256",
        {256, 256}, {256, 256}, {256, 256},
        false, true, 1, ge::GRAPH_SUCCESS);
}

// transB=true 2D GEMM: (32, 64) × (64, 32) → transB=1, batch=1
TEST_F(MatmulBf16TilingTest, tiling_transB_true_2d_32x64x32)
{
    RunTilingAndVerifyWithTransB("transB_true_2d_32x64x32",
        {32, 64}, {64, 32}, {32, 32},
        false, true, 1, ge::GRAPH_SUCCESS);
}

// transB=true 3D BMM: (8, 32, 64) × (8, 64, 32) → transB=1, batch=8
TEST_F(MatmulBf16TilingTest, tiling_transB_true_3d_bmm)
{
    RunTilingAndVerifyWithTransB("transB_true_3d_bmm",
        {8, 32, 64}, {8, 64, 32}, {8, 32, 32},
        false, true, 8, ge::GRAPH_SUCCESS);
}

// transB=true 2D 大 shape: (1024, 512) × (512, 1024) → transB=1, batch=1
TEST_F(MatmulBf16TilingTest, tiling_transB_true_2d_1024x512)
{
    RunTilingAndVerifyWithTransB("transB_true_2d_1024x512",
        {1024, 512}, {512, 1024}, {1024, 1024},
        false, true, 1, ge::GRAPH_SUCCESS);
}

// ============================================================================
// 迭代三 P0: 3D BMM 多种 batch size (transB=true)
// 验证 batch 字段与输入 shape 匹配
// ============================================================================

// transB=true 3D BMM batch=4: (4, 32, 64) × (4, 64, 32) → transB=1, batch=4
TEST_F(MatmulBf16TilingTest, tiling_transB_true_3d_bmm_batch4)
{
    RunTilingAndVerifyWithTransB("transB_true_3d_bmm_batch4",
        {4, 32, 64}, {4, 64, 32}, {4, 32, 32},
        false, true, 4, ge::GRAPH_SUCCESS);
}

// transB=true 3D BMM batch=16: (16, 32, 64) × (16, 64, 32) → transB=1, batch=16
TEST_F(MatmulBf16TilingTest, tiling_transB_true_3d_bmm_batch16)
{
    RunTilingAndVerifyWithTransB("transB_true_3d_bmm_batch16",
        {16, 32, 64}, {16, 64, 32}, {16, 32, 32},
        false, true, 16, ge::GRAPH_SUCCESS);
}

// transB=true 3D BMM batch=32: (32, 64, 64) × (32, 64, 32) → transB=1, batch=32
TEST_F(MatmulBf16TilingTest, tiling_transB_true_3d_bmm_batch32)
{
    RunTilingAndVerifyWithTransB("transB_true_3d_bmm_batch32",
        {32, 64, 64}, {32, 64, 32}, {32, 64, 32},
        false, true, 32, ge::GRAPH_SUCCESS);
}

// ============================================================================
// 迭代三 P0: transB=false 明确拒截
// registry-invoke 路径不支持 transB=false (opbuild 无法处理 template/dual SEL)
// LayoutB 硬编码为 DNExtLayoutPtn (transB=true)
// ============================================================================

// transB=false 2D GEMM: → GRAPH_FAILED (registry-invoke 路径拒截)
TEST_F(MatmulBf16TilingTest, tiling_transB_false_2d_rejected)
{
    RunTilingAndVerifyWithTransB("transB_false_2d_rejected",
        {256, 256}, {256, 256}, {256, 256},
        false, false, 0, ge::GRAPH_FAILED);
}

// transB=false 3D BMM: → GRAPH_FAILED (registry-invoke 路径拒截)
TEST_F(MatmulBf16TilingTest, tiling_transB_false_3d_rejected)
{
    RunTilingAndVerifyWithTransB("transB_false_3d_rejected",
        {8, 32, 64}, {8, 64, 32}, {8, 32, 32},
        false, false, 0, ge::GRAPH_FAILED);
}

// ============================================================================
// 迭代三 P0: transA=true 场景
// transA=true 在 Tiling 层仅产生日志警告，不阻断流程（但 transB 拒截优先）
// ============================================================================

// transA=true + transB=true: Tiling 应成功 (transB=true 是支持的路径)
// transA=true 仅 OP_LOGE 警告，不 return GRAPH_FAILED
TEST_F(MatmulBf16TilingTest, tiling_transA_true_transB_true)
{
    RunTilingAndVerifyWithTransB("transA_true_transB_true",
        {32, 64}, {64, 32}, {32, 32},
        true, true, 1, ge::GRAPH_SUCCESS);
}

// transA=true + transB=false: Tiling 应失败 (transB=false 拒截优先于 transA 警告)
TEST_F(MatmulBf16TilingTest, tiling_transA_true_transB_false_rejected)
{
    RunTilingAndVerifyWithTransB("transA_true_transB_false_rejected",
        {32, 64}, {64, 32}, {32, 32},
        true, false, 0, ge::GRAPH_FAILED);
}

// ============================================================================
// 迭代三 P1: 更多异常场景
// ============================================================================

// K < 16: (32, 8) × (8, 32) → GRAPH_FAILED (K 维对齐要求)
TEST_F(MatmulBf16TilingTest, tiling_k_less_16)
{
    RunTilingAndVerify("matmul_bf16_k_less_16",
        {32, 8}, {8, 32}, {32, 32},
        ge::GRAPH_FAILED);
}

// batch 维不匹配: (4, 32, 64) × (8, 64, 32) → Tiling 不检查 batch mismatch
// Tiling 仅从 x1Shape[0] 提取 batch, 不与 x2Shape[0] 比较
// batch mismatch 在 InferShape 层检查, Tiling 层不做此校验
// 此测试验证 Tiling 对 batch mismatch 的行为: 仍从 x1 读取 batch=4, Tiling 成功
TEST_F(MatmulBf16TilingTest, tiling_batch_mismatch_3d_shape_passes)
{
    RunTilingAndVerifyWithTransB("batch_mismatch_3d_tiling_passes",
        {4, 32, 64}, {8, 64, 32}, {4, 32, 32},
        false, true, 4, ge::GRAPH_SUCCESS);
}

} // namespace MatmulBf16UT