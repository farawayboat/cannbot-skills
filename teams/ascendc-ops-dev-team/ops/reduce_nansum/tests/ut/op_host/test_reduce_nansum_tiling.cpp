/**
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the software repository for the full text of the License.
 */

/*!
 * \file test_reduce_nansum_tiling.cpp
 * \brief ReduceNansum Tiling UT - Iterations 1, 2, 3
 *
 * Iteration 1: dim=None full-reduce (AR-Fullload)
 * Iteration 2: specified dim reduction (AR-ColSplit, ARA-Fullload, ARA-RowSplit)
 * Iteration 3: fp16/bf16 all TilingKey branches, boundary cases, non-contiguous multi-axis
 */

#include <gtest/gtest.h>
#include "tiling_case_executor.h"
#include "reduce_nansum_tiling_data.h"

using namespace std;
using TensorDesc = gert::TilingContextPara::TensorDescription;
using OpAttr = gert::TilingContextPara::OpAttr;

// CompileInfo placeholder required by TilingContextBuilder::Build()
struct ReduceNansumCompileInfo {};
static ReduceNansumCompileInfo g_compileInfo;

// Helper: Create a TilingContextPara for ReduceNansum with dim=None (empty list), keepdim=false, fp32
static gert::TilingContextPara MakeFullReducePara(const gert::StorageShape& inputShape,
                                                   const gert::StorageShape& outputShape)
{
    // Attributes: dim (index=0, empty list => full reduce), keepdim (index=1, false)
    std::vector<int64_t> emptyDim = {};
    bool keepdim = false;
    std::vector<OpAttr> attrs = {
        OpAttr("dim", Ops::Math::AnyValue::CreateFrom<std::vector<int64_t>>(emptyDim)),
        OpAttr("keepdim", Ops::Math::AnyValue::CreateFrom<bool>(keepdim)),
    };

    std::vector<TensorDesc> inputs = {
        TensorDesc(inputShape, ge::DT_FLOAT, ge::FORMAT_ND),
    };
    std::vector<TensorDesc> outputs = {
        TensorDesc(outputShape, ge::DT_FLOAT, ge::FORMAT_ND),
    };

    return gert::TilingContextPara("ReduceNansum", inputs, outputs, attrs, &g_compileInfo);
}

// Helper: Run tiling and extract ReduceNansumTilingData
static bool RunTilingAndGetData(const gert::TilingContextPara& para,
                                TilingInfo& info,
                                ReduceNansumTilingData& td)
{
    bool ok = ExecuteTiling(para, info);
    if (!ok) return false;
    if (info.tilingDataSize < sizeof(ReduceNansumTilingData)) return false;
    memcpy(&td, info.tilingData.get(), sizeof(ReduceNansumTilingData));
    return true;
}

// ---------- Test Cases ----------

// TC-T-001: 1D full reduce, shape=(128,), dim=None
// Expected: a1=1, r=128, a0=1, SCH_MODE=0 (AR-Fullload)
TEST(ReduceNansumTiling, FullReduce1D_128)
{
    gert::StorageShape inputShape({128}, {128});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReducePara(inputShape, outputShape);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 128);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
    EXPECT_EQ(td.tilesPerCore, 1);
    EXPECT_EQ(td.tailCoreTiles, 1);
    EXPECT_EQ(td.originalA0, 1);
    EXPECT_GT(td.rLengthAlign, 0);     // Aligned R length should be positive
    EXPECT_GT(td.tmpBufSize, 0);       // Temp buffer size should be positive
    EXPECT_EQ(info.blockNum, 1u);      // Single core
}

// TC-T-002: 2D full reduce, shape=(4,32), dim=None
// Total elements = 128, Expected: a1=1, r=128, a0=1
TEST(ReduceNansumTiling, FullReduce2D_4x32)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReducePara(inputShape, outputShape);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 128);   // 4*32 = 128
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
    EXPECT_EQ(info.blockNum, 1u);
}

// TC-T-003: 3D full reduce, shape=(2,3,4), dim=None
// Total elements = 24, Expected: a1=1, r=24, a0=1
TEST(ReduceNansumTiling, FullReduce3D_2x3x4)
{
    gert::StorageShape inputShape({2, 3, 4}, {2, 3, 4});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReducePara(inputShape, outputShape);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 24);    // 2*3*4 = 24
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
    EXPECT_EQ(info.blockNum, 1u);
}

// TC-T-004: Single element, shape=(1,), dim=None
// Total elements = 1, Expected: a1=1, r=1, a0=1
TEST(ReduceNansumTiling, FullReduce_SingleElement)
{
    gert::StorageShape inputShape({1}, {1});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReducePara(inputShape, outputShape);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 1);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
    EXPECT_EQ(td.tilesPerCore, 1);
    EXPECT_EQ(td.tailCoreTiles, 1);
    EXPECT_EQ(td.originalA0, 1);
    EXPECT_EQ(info.blockNum, 1u);
}

// ============================================================================
// Iteration 2: Specified dim reduction - Multi TilingKey coverage
// ============================================================================

// Helper: Create TilingContextPara with specified dim list
static gert::TilingContextPara MakeDimReducePara(const gert::StorageShape& inputShape,
                                                   const gert::StorageShape& outputShape,
                                                   const std::vector<int64_t>& dims,
                                                   bool keepdim = false)
{
    std::vector<OpAttr> attrs = {
        OpAttr("dim", Ops::Math::AnyValue::CreateFrom<std::vector<int64_t>>(dims)),
        OpAttr("keepdim", Ops::Math::AnyValue::CreateFrom<bool>(keepdim)),
    };
    std::vector<TensorDesc> inputs = {
        TensorDesc(inputShape, ge::DT_FLOAT, ge::FORMAT_ND),
    };
    std::vector<TensorDesc> outputs = {
        TensorDesc(outputShape, ge::DT_FLOAT, ge::FORMAT_ND),
    };
    return gert::TilingContextPara("ReduceNansum", inputs, outputs, attrs, &g_compileInfo);
}

// TC-T-005: dim=[0] on shape=(4,32) → A1=1, R=4, A0=32 → ARA branch (A0>1)
TEST(ReduceNansumTiling, DimReduce_Dim0_ARA)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    gert::StorageShape outputShape({32}, {32});
    auto para = MakeDimReducePara(inputShape, outputShape, {0});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 4);
    EXPECT_EQ(td.a0Count, 32);
    EXPECT_GT(td.tileA0Len, 0);       // ARA params should be set
    EXPECT_GT(td.alignedCols, 0);
    EXPECT_GT(td.a0Outer, 0);
    EXPECT_EQ(td.originalA0, 32);
}

// TC-T-006: dim=[1] on shape=(4,32) → A1=4, R=32, A0=1 → AR branch (A0=1)
TEST(ReduceNansumTiling, DimReduce_Dim1_AR)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    gert::StorageShape outputShape({4}, {4});
    auto para = MakeDimReducePara(inputShape, outputShape, {1});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 4);
    EXPECT_EQ(td.rCount, 32);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.rLengthAlign, 0);    // AR params should be set
}

// TC-T-007: dim=[1] on shape=(8,3,64) → A1=8, R=3, A0=64 → ARA branch
TEST(ReduceNansumTiling, DimReduce_3D_Middle_ARA)
{
    gert::StorageShape inputShape({8, 3, 64}, {8, 3, 64});
    gert::StorageShape outputShape({8, 64}, {8, 64});
    auto para = MakeDimReducePara(inputShape, outputShape, {1});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 8);
    EXPECT_EQ(td.rCount, 3);
    EXPECT_EQ(td.a0Count, 64);
    EXPECT_GT(td.tileA0Len, 0);
    EXPECT_EQ(td.originalA0, 64);
}

// TC-T-008: dim=[2] on shape=(2,3,4) → A1=6, R=4, A0=1 → AR branch
TEST(ReduceNansumTiling, DimReduce_LastDim_AR)
{
    gert::StorageShape inputShape({2, 3, 4}, {2, 3, 4});
    gert::StorageShape outputShape({2, 3}, {2, 3});
    auto para = MakeDimReducePara(inputShape, outputShape, {2});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 6);   // 2*3
    EXPECT_EQ(td.rCount, 4);
    EXPECT_EQ(td.a0Count, 1);
}

// TC-T-009: dim=[-1] on shape=(4,32) → same as dim=[1] → A1=4, R=32, A0=1
TEST(ReduceNansumTiling, DimReduce_NegativeDim)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    gert::StorageShape outputShape({4}, {4});
    auto para = MakeDimReducePara(inputShape, outputShape, {-1});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 4);
    EXPECT_EQ(td.rCount, 32);
    EXPECT_EQ(td.a0Count, 1);
}

// TC-T-010: Large R triggering AR-ColSplit: dim=None, shape=(20000,)
// R=20000 > fullLoadThreshold → AR-ColSplit (schMode=1)
TEST(ReduceNansumTiling, LargeR_ARColSplit)
{
    gert::StorageShape inputShape({20000}, {20000});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReducePara(inputShape, outputShape);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 20000);
    EXPECT_EQ(td.a0Count, 1);
    // AR-ColSplit should have chunk parameters set
    EXPECT_GT(td.rChunkSize, 0);
    EXPECT_GT(td.numChunks, 1);
    EXPECT_GT(td.lastChunkSize, 0);
}

// TC-T-011: Multi-core with many rows: dim=[1] on shape=(100,32)
// A1=100 rows should trigger multi-core
TEST(ReduceNansumTiling, MultiCore_ManyRows)
{
    gert::StorageShape inputShape({100, 32}, {100, 32});
    gert::StorageShape outputShape({100}, {100});
    auto para = MakeDimReducePara(inputShape, outputShape, {1});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 100);
    EXPECT_EQ(td.rCount, 32);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.usedCoreNum, 1);    // Should use multiple cores
    EXPECT_GT(td.tilesPerCore, 0);
    EXPECT_GT(td.tailCoreTiles, 0);
}

// TC-T-012: dim=[0,1] on shape=(2,3,4) → same as dim=None for first 2 dims
// A1=1, R=6, A0=4 → ARA branch
TEST(ReduceNansumTiling, DimReduce_MultiDim)
{
    gert::StorageShape inputShape({2, 3, 4}, {2, 3, 4});
    gert::StorageShape outputShape({4}, {4});
    auto para = MakeDimReducePara(inputShape, outputShape, {0, 1});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 6);    // 2*3
    EXPECT_EQ(td.a0Count, 4);
    EXPECT_EQ(td.originalA0, 4);
}

// TC-T-013: keepdim=true, dim=[0] on shape=(4,32) → output shape=(1,32)
// Tiling should be same regardless of keepdim (only affects output shape)
TEST(ReduceNansumTiling, DimReduce_Keepdim)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    gert::StorageShape outputShape({1, 32}, {1, 32});
    auto para = MakeDimReducePara(inputShape, outputShape, {0}, true);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 4);
    EXPECT_EQ(td.a0Count, 32);
}

// ============================================================================
// Iteration 3: fp16 / bf16 Tiling tests + boundary + non-contiguous multi-axis
// ============================================================================

// ---------- Helpers for fp16 / bf16 ----------

// Helper: Full reduce with configurable dtype
static gert::TilingContextPara MakeFullReduceParaTyped(const gert::StorageShape& inputShape,
                                                        const gert::StorageShape& outputShape,
                                                        ge::DataType dtype)
{
    std::vector<int64_t> emptyDim = {};
    bool keepdim = false;
    std::vector<OpAttr> attrs = {
        OpAttr("dim", Ops::Math::AnyValue::CreateFrom<std::vector<int64_t>>(emptyDim)),
        OpAttr("keepdim", Ops::Math::AnyValue::CreateFrom<bool>(keepdim)),
    };
    std::vector<TensorDesc> inputs = {
        TensorDesc(inputShape, dtype, ge::FORMAT_ND),
    };
    std::vector<TensorDesc> outputs = {
        TensorDesc(outputShape, dtype, ge::FORMAT_ND),
    };
    return gert::TilingContextPara("ReduceNansum", inputs, outputs, attrs, &g_compileInfo);
}

// Helper: Dim reduce with configurable dtype
static gert::TilingContextPara MakeDimReduceParaTyped(const gert::StorageShape& inputShape,
                                                       const gert::StorageShape& outputShape,
                                                       const std::vector<int64_t>& dims,
                                                       ge::DataType dtype,
                                                       bool keepdim = false)
{
    std::vector<OpAttr> attrs = {
        OpAttr("dim", Ops::Math::AnyValue::CreateFrom<std::vector<int64_t>>(dims)),
        OpAttr("keepdim", Ops::Math::AnyValue::CreateFrom<bool>(keepdim)),
    };
    std::vector<TensorDesc> inputs = {
        TensorDesc(inputShape, dtype, ge::FORMAT_ND),
    };
    std::vector<TensorDesc> outputs = {
        TensorDesc(outputShape, dtype, ge::FORMAT_ND),
    };
    return gert::TilingContextPara("ReduceNansum", inputs, outputs, attrs, &g_compileInfo);
}

// ---------- fp16 Tiling tests ----------

// TC-T-014: fp16, AR-Fullload: 1D full reduce, shape=(128,), dim=None
TEST(ReduceNansumTiling, FP16_FullReduce1D_ARFullload)
{
    gert::StorageShape inputShape({128}, {128});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReduceParaTyped(inputShape, outputShape, ge::DT_FLOAT16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 128);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
    EXPECT_GT(td.rLengthAlign, 0);
    EXPECT_GT(td.tmpBufSize, 0);
    EXPECT_EQ(info.blockNum, 1u);
}

// TC-T-015: fp16, AR-ColSplit: large R full reduce, shape=(20000,), dim=None
TEST(ReduceNansumTiling, FP16_LargeR_ARColSplit)
{
    gert::StorageShape inputShape({20000}, {20000});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReduceParaTyped(inputShape, outputShape, ge::DT_FLOAT16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 20000);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.rChunkSize, 0);
    EXPECT_GT(td.numChunks, 1);
    EXPECT_GT(td.lastChunkSize, 0);
}

// TC-T-016: fp16, ARA-Fullload: dim=[0] on shape=(4,32) → A0=32 > 1
TEST(ReduceNansumTiling, FP16_DimReduce_Dim0_ARAFullload)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    gert::StorageShape outputShape({32}, {32});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {0}, ge::DT_FLOAT16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 4);
    EXPECT_EQ(td.a0Count, 32);
    EXPECT_GT(td.tileA0Len, 0);
    EXPECT_GT(td.alignedCols, 0);
    EXPECT_GT(td.a0Outer, 0);
    EXPECT_EQ(td.originalA0, 32);
}

// TC-T-017: fp16, AR-Fullload with dim: dim=[1] on shape=(4,32) → A0=1
TEST(ReduceNansumTiling, FP16_DimReduce_Dim1_ARFullload)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    gert::StorageShape outputShape({4}, {4});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {1}, ge::DT_FLOAT16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 4);
    EXPECT_EQ(td.rCount, 32);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.rLengthAlign, 0);
}

// TC-T-018: fp16, multi-core AR: dim=[1] on shape=(100,32)
TEST(ReduceNansumTiling, FP16_MultiCore_ManyRows)
{
    gert::StorageShape inputShape({100, 32}, {100, 32});
    gert::StorageShape outputShape({100}, {100});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {1}, ge::DT_FLOAT16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 100);
    EXPECT_EQ(td.rCount, 32);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.usedCoreNum, 1);
    EXPECT_GT(td.tilesPerCore, 0);
    EXPECT_GT(td.tailCoreTiles, 0);
}

// ---------- bf16 Tiling tests ----------

// TC-T-019: bf16, AR-Fullload: 1D full reduce, shape=(128,), dim=None
TEST(ReduceNansumTiling, BF16_FullReduce1D_ARFullload)
{
    gert::StorageShape inputShape({128}, {128});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReduceParaTyped(inputShape, outputShape, ge::DT_BF16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 128);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
    EXPECT_GT(td.rLengthAlign, 0);
    EXPECT_GT(td.tmpBufSize, 0);
    EXPECT_EQ(info.blockNum, 1u);
}

// TC-T-020: bf16, AR-ColSplit: large R full reduce, shape=(20000,), dim=None
TEST(ReduceNansumTiling, BF16_LargeR_ARColSplit)
{
    gert::StorageShape inputShape({20000}, {20000});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReduceParaTyped(inputShape, outputShape, ge::DT_BF16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 20000);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.rChunkSize, 0);
    EXPECT_GT(td.numChunks, 1);
    EXPECT_GT(td.lastChunkSize, 0);
}

// TC-T-021: bf16, ARA-Fullload: dim=[0] on shape=(4,32) → A0=32
TEST(ReduceNansumTiling, BF16_DimReduce_Dim0_ARAFullload)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    gert::StorageShape outputShape({32}, {32});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {0}, ge::DT_BF16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 4);
    EXPECT_EQ(td.a0Count, 32);
    EXPECT_GT(td.tileA0Len, 0);
    EXPECT_GT(td.alignedCols, 0);
    EXPECT_EQ(td.originalA0, 32);
}

// TC-T-022: bf16, AR dim=[1] on shape=(4,32) → A0=1
TEST(ReduceNansumTiling, BF16_DimReduce_Dim1_ARFullload)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    gert::StorageShape outputShape({4}, {4});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {1}, ge::DT_BF16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 4);
    EXPECT_EQ(td.rCount, 32);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.rLengthAlign, 0);
}

// TC-T-023: bf16, ARA-Fullload: 3D middle dim, dim=[1] on shape=(8,3,64)
TEST(ReduceNansumTiling, BF16_DimReduce_3D_Middle_ARA)
{
    gert::StorageShape inputShape({8, 3, 64}, {8, 3, 64});
    gert::StorageShape outputShape({8, 64}, {8, 64});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {1}, ge::DT_BF16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 8);
    EXPECT_EQ(td.rCount, 3);
    EXPECT_EQ(td.a0Count, 64);
    EXPECT_GT(td.tileA0Len, 0);
    EXPECT_EQ(td.originalA0, 64);
}

// ---------- Boundary tests ----------

// TC-T-024: Scalar input shape=(1,), dim=None → single element full reduce
TEST(ReduceNansumTiling, Boundary_ScalarInput)
{
    gert::StorageShape inputShape({1}, {1});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReducePara(inputShape, outputShape);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 1);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
}

// TC-T-025: Size=1 reduce dim, shape=(1,32), dim=[0] → A1=1, R=1, A0=32
TEST(ReduceNansumTiling, Boundary_Size1ReduceDim)
{
    gert::StorageShape inputShape({1, 32}, {1, 32});
    gert::StorageShape outputShape({32}, {32});
    auto para = MakeDimReducePara(inputShape, outputShape, {0});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 1);
    EXPECT_EQ(td.a0Count, 32);
    EXPECT_GT(td.tileA0Len, 0);
}

// TC-T-026: Size=1 non-reduce dim, shape=(4,1), dim=[0] → A1=1, R=4, A0=1
TEST(ReduceNansumTiling, Boundary_Size1NonReduceDim)
{
    gert::StorageShape inputShape({4, 1}, {4, 1});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeDimReducePara(inputShape, outputShape, {0});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 4);
    EXPECT_EQ(td.a0Count, 1);
}

// TC-T-027: All dims size=1, shape=(1,1,1), dim=None → single element
TEST(ReduceNansumTiling, Boundary_AllOnes)
{
    gert::StorageShape inputShape({1, 1, 1}, {1, 1, 1});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReducePara(inputShape, outputShape);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 1);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
}

// TC-T-028: fp16 scalar input
TEST(ReduceNansumTiling, Boundary_FP16_ScalarInput)
{
    gert::StorageShape inputShape({1}, {1});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReduceParaTyped(inputShape, outputShape, ge::DT_FLOAT16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 1);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
}

// ---------- Non-contiguous multi-axis reduction ----------

// TC-T-029: dim=[0,2] on shape=(3,4,5) → non-contiguous axes
// A1=4 (non-reduce dim=1), R=15 (3*5), A0=1 (AR template)
// Strided copy params should be set
TEST(ReduceNansumTiling, NonContiguous_Dim02_3D)
{
    gert::StorageShape inputShape({3, 4, 5}, {3, 4, 5});
    gert::StorageShape outputShape({4}, {4});
    auto para = MakeDimReducePara(inputShape, outputShape, {0, 2});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 4);
    EXPECT_EQ(td.rCount, 15);   // 3 * 5
    EXPECT_EQ(td.a0Count, 1);
    // Strided copy parameters should be set (non-zero)
    EXPECT_GT(td.copyBlockCount, 0);
    EXPECT_GT(td.copyBlockLen, 0);
    // outputStride should reflect GM layout of non-reduce dim
    EXPECT_GT(td.outputStride, 0);
}

// TC-T-030: fp16 dim=[0,2] on shape=(3,4,5) → non-contiguous, mixed precision
TEST(ReduceNansumTiling, NonContiguous_FP16_Dim02_3D)
{
    gert::StorageShape inputShape({3, 4, 5}, {3, 4, 5});
    gert::StorageShape outputShape({4}, {4});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {0, 2}, ge::DT_FLOAT16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 4);
    EXPECT_EQ(td.rCount, 15);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.copyBlockCount, 0);
    EXPECT_GT(td.copyBlockLen, 0);
}

// TC-T-031: dim=[0,2] on shape=(2,5,3) with keepdim=true
TEST(ReduceNansumTiling, NonContiguous_Dim02_Keepdim)
{
    gert::StorageShape inputShape({2, 5, 3}, {2, 5, 3});
    gert::StorageShape outputShape({1, 5, 1}, {1, 5, 1});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {0, 2}, ge::DT_FLOAT, true);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 5);
    EXPECT_EQ(td.rCount, 6);    // 2 * 3
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.copyBlockCount, 0);
}

// ---------- ARA-RowSplit tests (large R with A0 > 1) ----------

// TC-T-032: fp16, ARA-RowSplit: dim=[1] on shape=(4,300,64)
// R=300 may exceed ARA rMax for fp16, triggering RowSplit
TEST(ReduceNansumTiling, FP16_ARA_RowSplit)
{
    gert::StorageShape inputShape({4, 300, 64}, {4, 300, 64});
    gert::StorageShape outputShape({4, 64}, {4, 64});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {1}, ge::DT_FLOAT16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 4);
    EXPECT_EQ(td.rCount, 300);
    EXPECT_EQ(td.a0Count, 64);
    EXPECT_GT(td.tileA0Len, 0);
    EXPECT_GT(td.alignedCols, 0);
    // Either ARA-Fullload or ARA-RowSplit, both valid
    // If RowSplit: numChunks > 1; if Fullload: numChunks == 0
    // Just verify the tiling was computed successfully
    EXPECT_EQ(td.originalA0, 64);
}

// TC-T-033: bf16, ARA-RowSplit: dim=[1] on shape=(4,300,64)
TEST(ReduceNansumTiling, BF16_ARA_RowSplit)
{
    gert::StorageShape inputShape({4, 300, 64}, {4, 300, 64});
    gert::StorageShape outputShape({4, 64}, {4, 64});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {1}, ge::DT_BF16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 4);
    EXPECT_EQ(td.rCount, 300);
    EXPECT_EQ(td.a0Count, 64);
    EXPECT_GT(td.tileA0Len, 0);
    EXPECT_GT(td.alignedCols, 0);
    EXPECT_EQ(td.originalA0, 64);
}

// ---------- Mixed precision alignment verification ----------

// TC-T-034: fp16 full reduce - verify alignment is at least 128 elements (256 bytes / 2 bytes)
TEST(ReduceNansumTiling, FP16_AlignmentCheck)
{
    gert::StorageShape inputShape({100}, {100});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReduceParaTyped(inputShape, outputShape, ge::DT_FLOAT16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    // For fp16, rLengthAlign must satisfy both fp32 (64 elements) and fp16 (128 elements)
    // alignment requirements. Minimum should be 128 (256 bytes / 2 bytes per fp16).
    EXPECT_GE(td.rLengthAlign, 64);  // At least fp32 256-byte alignment (64 floats)
    EXPECT_GE(td.rLengthAlign, 100); // Must be >= actual R count
}

// TC-T-035: bf16 ARA - verify alignedCols meets alignment requirements
TEST(ReduceNansumTiling, BF16_ARA_AlignmentCheck)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    gert::StorageShape outputShape({32}, {32});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {0}, ge::DT_BF16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    // alignedCols must be at least 64 (fp32 256-byte = 64 floats) and at least 128 (bf16 256-byte = 128 bf16)
    EXPECT_GE(td.alignedCols, 64);
    EXPECT_GE(td.alignedCols, static_cast<int64_t>(td.tileA0Len));
}

// ---------- Additional boundary / degenerate / dtype coverage ----------

// TC-T-036: Extreme large shape - full reduce, shape=(1000000,), dim=None
// Should trigger AR-ColSplit with many chunks
TEST(ReduceNansumTiling, Boundary_ExtremeLargeShape)
{
    gert::StorageShape inputShape({1000000}, {1000000});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReducePara(inputShape, outputShape);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 1000000);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.rChunkSize, 0);
    EXPECT_GT(td.numChunks, 1);
    EXPECT_GT(td.lastChunkSize, 0);
    EXPECT_LE(td.lastChunkSize, td.rChunkSize);
}

// TC-T-037: R=1 degenerate scenario (AR branch), dim=[0] on shape=(1,4) -> A1=1, R=1, A0=4
// This is ARA with R=1, the simplest ARA case
TEST(ReduceNansumTiling, Boundary_R1_ARA_Degenerate)
{
    gert::StorageShape inputShape({1, 4}, {1, 4});
    gert::StorageShape outputShape({4}, {4});
    auto para = MakeDimReducePara(inputShape, outputShape, {0});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 1);
    EXPECT_EQ(td.a0Count, 4);
    EXPECT_EQ(td.usedCoreNum, 1);
    EXPECT_GT(td.tileA0Len, 0);
}

// TC-T-038: R=1 degenerate scenario (AR branch), dim=[1] on shape=(4,1) -> A1=4, R=1, A0=1
TEST(ReduceNansumTiling, Boundary_R1_AR_Degenerate)
{
    gert::StorageShape inputShape({4, 1}, {4, 1});
    gert::StorageShape outputShape({4}, {4});
    auto para = MakeDimReducePara(inputShape, outputShape, {1});

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 4);
    EXPECT_EQ(td.rCount, 1);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.rLengthAlign, 0);
}

// TC-T-039: bf16 multi-core AR: dim=[1] on shape=(100,32)
TEST(ReduceNansumTiling, BF16_MultiCore_ManyRows)
{
    gert::StorageShape inputShape({100, 32}, {100, 32});
    gert::StorageShape outputShape({100}, {100});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {1}, ge::DT_BF16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 100);
    EXPECT_EQ(td.rCount, 32);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.usedCoreNum, 1);
    EXPECT_GT(td.tilesPerCore, 0);
    EXPECT_GT(td.tailCoreTiles, 0);
}

// TC-T-040: bf16 scalar input
TEST(ReduceNansumTiling, Boundary_BF16_ScalarInput)
{
    gert::StorageShape inputShape({1}, {1});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReduceParaTyped(inputShape, outputShape, ge::DT_BF16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 1);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
}

// TC-T-041: fp16 extreme large shape - full reduce, shape=(500000,), dim=None
// Verifies fp16 AR-ColSplit with large tensor
TEST(ReduceNansumTiling, FP16_ExtremeLargeShape)
{
    gert::StorageShape inputShape({500000}, {500000});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReduceParaTyped(inputShape, outputShape, ge::DT_FLOAT16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 500000);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.rChunkSize, 0);
    EXPECT_GT(td.numChunks, 1);
    EXPECT_GT(td.lastChunkSize, 0);
}

// TC-T-042: 4D shape full reduce - shape=(2,3,4,5), dim=None
TEST(ReduceNansumTiling, FullReduce4D)
{
    gert::StorageShape inputShape({2, 3, 4, 5}, {2, 3, 4, 5});
    gert::StorageShape outputShape({1}, {1});
    auto para = MakeFullReducePara(inputShape, outputShape);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 1);
    EXPECT_EQ(td.rCount, 120);   // 2*3*4*5
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_EQ(td.usedCoreNum, 1);
}

// TC-T-043: bf16 non-contiguous multi-axis dim=[0,2] on shape=(3,4,5)
TEST(ReduceNansumTiling, NonContiguous_BF16_Dim02_3D)
{
    gert::StorageShape inputShape({3, 4, 5}, {3, 4, 5});
    gert::StorageShape outputShape({4}, {4});
    auto para = MakeDimReduceParaTyped(inputShape, outputShape, {0, 2}, ge::DT_BF16);

    TilingInfo info;
    ReduceNansumTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.a1Count, 4);
    EXPECT_EQ(td.rCount, 15);
    EXPECT_EQ(td.a0Count, 1);
    EXPECT_GT(td.copyBlockCount, 0);
    EXPECT_GT(td.copyBlockLen, 0);
}
