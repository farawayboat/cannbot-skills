#include <iostream>
#include <cstring>
#include <gtest/gtest.h>
#include "tiling_context_faker.h"
#include "tiling_case_executor.h"
#include "add_rms_norm_tiling_data.h"

namespace AddRmsNormCustomUT {
using namespace std;
using namespace ge;
using namespace gert;

static const std::string OP_NAME = "AddRmsNormCustom";

// Empty CompileInfo (matches the operator's AddRmsNormCustomCompileInfo)
struct AddRmsNormCustomCompileInfo {
} compileInfo;

class AddRmsNormCustomTilingTest : public testing::Test {
protected:
    static void SetUpTestCase()
    {
        std::cout << "AddRmsNormCustomTilingTest SetUp." << std::endl;
    }
    static void TearDownTestCase()
    {
        std::cout << "AddRmsNormCustomTilingTest TearDown." << std::endl;
    }
};

// Helper: run tiling and extract AddRmsNormTilingData from raw bytes
static bool RunTilingAndGetData(
    const gert::TilingContextPara& para,
    TilingInfo& info,
    AddRmsNormTilingData& td)
{
    bool ok = ExecuteTiling(para, info);
    if (!ok) return false;
    if (info.tilingDataSize < sizeof(AddRmsNormTilingData)) return false;
    std::memcpy(&td, info.tilingData.get(), sizeof(AddRmsNormTilingData));
    return true;
}

// ============================================================================
// Core path: small 2D shape, fp16, full-load mode (NEED_CHUNK=0)
// ============================================================================
TEST_F(AddRmsNormCustomTilingTest, fp16_small_fullload)
{
    gert::StorageShape x1Shape = {{2, 128}, {2, 128}};
    gert::StorageShape gammaShape = {{128}, {128}};
    gert::TilingContextPara para(
        OP_NAME,
        {{x1Shape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {x1Shape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {gammaShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{x1Shape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {x1Shape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{"epsilon", Ops::Math::AnyValue::CreateFrom<float>(1e-6f)}},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    AddRmsNormTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.totalRows, 2);
    EXPECT_EQ(td.hiddenSize, 128);
    EXPECT_EQ(td.chunkNum, 1);
    EXPECT_EQ(td.chunkSize, 128);
    EXPECT_EQ(td.tailChunkSize, 128);
    EXPECT_FLOAT_EQ(td.epsilon, 1e-6f);
    EXPECT_GT(td.rowsPerCore, 0);
    EXPECT_GT(td.tailRows, 0);
    EXPECT_LE(td.tailRows, td.rowsPerCore);
    EXPECT_GT(info.blockNum, 0U);
    EXPECT_LE(info.blockNum, 64U);
}

// ============================================================================
// Core path: 3D shape, fp16, typical transformer hidden_size=256
// ============================================================================
TEST_F(AddRmsNormCustomTilingTest, fp16_3d_typical)
{
    gert::StorageShape xShape = {{4, 16, 256}, {4, 16, 256}};
    gert::StorageShape gShape = {{256}, {256}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {gShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{"epsilon", Ops::Math::AnyValue::CreateFrom<float>(1e-5f)}},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    AddRmsNormTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.totalRows, 4 * 16);
    EXPECT_EQ(td.hiddenSize, 256);
    EXPECT_EQ(td.chunkNum, 1);
    EXPECT_EQ(td.chunkSize, 256);
    EXPECT_FLOAT_EQ(td.epsilon, 1e-5f);
}

// ============================================================================
// Core path: single row (totalRows=1)
// ============================================================================
TEST_F(AddRmsNormCustomTilingTest, fp16_single_row)
{
    gert::StorageShape xShape = {{1, 512}, {1, 512}};
    gert::StorageShape gShape = {{512}, {512}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {gShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{"epsilon", Ops::Math::AnyValue::CreateFrom<float>(1e-6f)}},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    AddRmsNormTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.totalRows, 1);
    EXPECT_EQ(td.hiddenSize, 512);
    EXPECT_EQ(td.rowsPerCore, 1);
    EXPECT_EQ(td.tailRows, 1);
    EXPECT_EQ(info.blockNum, 1U);
}

// ============================================================================
// Core path: many rows, verify multi-core tiling (128 rows, 64 cores)
// ============================================================================
TEST_F(AddRmsNormCustomTilingTest, fp16_multi_core)
{
    gert::StorageShape xShape = {{128, 64}, {128, 64}};
    gert::StorageShape gShape = {{64}, {64}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {gShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{"epsilon", Ops::Math::AnyValue::CreateFrom<float>(1e-6f)}},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    AddRmsNormTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.totalRows, 128);
    EXPECT_EQ(td.hiddenSize, 64);
    EXPECT_EQ(td.rowsPerCore, 2);
    EXPECT_EQ(td.tailRows, 2);
    EXPECT_EQ(info.blockNum, 64U);
}

// ============================================================================
// Core path: rows not evenly divisible by cores (10 rows, 64 cores)
// ============================================================================
TEST_F(AddRmsNormCustomTilingTest, fp16_uneven_rows)
{
    gert::StorageShape xShape = {{10, 128}, {10, 128}};
    gert::StorageShape gShape = {{128}, {128}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {gShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{"epsilon", Ops::Math::AnyValue::CreateFrom<float>(1e-6f)}},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    AddRmsNormTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.totalRows, 10);
    EXPECT_EQ(td.rowsPerCore, 1);
    EXPECT_EQ(td.tailRows, 1);
    EXPECT_EQ(info.blockNum, 10U);
}

// ============================================================================
// Core path: large hidden_size with small UB to force chunking (NEED_CHUNK=1)
// ============================================================================
TEST_F(AddRmsNormCustomTilingTest, fp16_chunk_mode)
{
    gert::StorageShape xShape = {{2, 1024}, {2, 1024}};
    gert::StorageShape gShape = {{1024}, {1024}};
    // Use small UB (8192 bytes) to force chunk mode
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {gShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{"epsilon", Ops::Math::AnyValue::CreateFrom<float>(1e-6f)}},
        &compileInfo, 64, 8192, 4096);

    TilingInfo info;
    AddRmsNormTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.totalRows, 2);
    EXPECT_EQ(td.hiddenSize, 1024);
    EXPECT_GT(td.chunkNum, 1);
    EXPECT_LT(td.chunkSize, 1024);
    EXPECT_GT(td.chunkSize, 0);
    EXPECT_GT(td.tailChunkSize, 0);
    EXPECT_LE(td.tailChunkSize, td.chunkSize);
}

// ============================================================================
// Core path: 1D input shape
// ============================================================================
TEST_F(AddRmsNormCustomTilingTest, fp16_1d_shape)
{
    gert::StorageShape xShape = {{256}, {256}};
    gert::StorageShape gShape = {{256}, {256}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {gShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{"epsilon", Ops::Math::AnyValue::CreateFrom<float>(1e-6f)}},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    AddRmsNormTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.totalRows, 1);
    EXPECT_EQ(td.hiddenSize, 256);
    EXPECT_EQ(td.chunkNum, 1);
}

// ============================================================================
// Verify workspace is set correctly (WS_SYS_SIZE = 0)
// ============================================================================
TEST_F(AddRmsNormCustomTilingTest, fp16_workspace)
{
    gert::StorageShape xShape = {{4, 128}, {4, 128}};
    gert::StorageShape gShape = {{128}, {128}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {gShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{"epsilon", Ops::Math::AnyValue::CreateFrom<float>(1e-6f)}},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    AddRmsNormTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    ASSERT_GE(info.workspaceSizes.size(), 1U);
    EXPECT_EQ(info.workspaceSizes[0], 0U);
}

// ============================================================================
// Verify epsilon attribute propagation
// ============================================================================
TEST_F(AddRmsNormCustomTilingTest, fp16_epsilon_propagation)
{
    float eps = 1e-8f;
    gert::StorageShape xShape = {{2, 64}, {2, 64}};
    gert::StorageShape gShape = {{64}, {64}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {gShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{"epsilon", Ops::Math::AnyValue::CreateFrom<float>(eps)}},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    AddRmsNormTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_FLOAT_EQ(td.epsilon, eps);
}

// ============================================================================
// Verify non-aligned hidden_size (not multiple of 16 for fp16)
// ============================================================================
TEST_F(AddRmsNormCustomTilingTest, fp16_non_aligned_hidden)
{
    gert::StorageShape xShape = {{4, 100}, {4, 100}};
    gert::StorageShape gShape = {{100}, {100}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {gShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{xShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {xShape, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{"epsilon", Ops::Math::AnyValue::CreateFrom<float>(1e-6f)}},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    AddRmsNormTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.totalRows, 4);
    EXPECT_EQ(td.hiddenSize, 100);
    EXPECT_EQ(td.chunkSize, 100);
}

} // namespace AddRmsNormCustomUT
