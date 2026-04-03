#include <iostream>
#include <cstring>
#include <gtest/gtest.h>
#include "tiling_context_faker.h"
#include "tiling_case_executor.h"
#include "sample_permute_tiling_data.h"

namespace SamplePermuteCustomUT {
using namespace std;
using namespace ge;
using namespace gert;

static const std::string OP_NAME = "SamplePermuteCustom";

// Empty CompileInfo (matches the operator's SamplePermuteCustomCompileInfo)
struct SamplePermuteCustomCompileInfo {
} compileInfo;

class SamplePermuteCustomTilingTest : public testing::Test {
protected:
    static void SetUpTestCase()
    {
        std::cout << "SamplePermuteCustomTilingTest SetUp." << std::endl;
    }
    static void TearDownTestCase()
    {
        std::cout << "SamplePermuteCustomTilingTest TearDown." << std::endl;
    }
};

// Helper: run tiling and extract SamplePermuteTilingData from raw bytes
static bool RunTilingAndGetData(
    const gert::TilingContextPara& para,
    TilingInfo& info,
    SamplePermuteTilingData& td)
{
    bool ok = ExecuteTiling(para, info);
    if (!ok) return false;
    if (info.tilingDataSize < sizeof(SamplePermuteTilingData)) return false;
    std::memcpy(&td, info.tilingData.get(), sizeof(SamplePermuteTilingData));
    return true;
}

// ============================================================================
// a. fp32_small_fullload: shape=[64,32], verify m=64, n=32, chunkNum=1
// ============================================================================
TEST_F(SamplePermuteCustomTilingTest, fp32_small_fullload)
{
    gert::StorageShape xShape = {{64, 32}, {64, 32}};
    gert::StorageShape yShape = {{32, 64}, {32, 64}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT, ge::FORMAT_ND}},          // 1 input
        {{yShape, ge::DT_UINT8, ge::FORMAT_ND}},           // 1 output, UINT8
        {},                                                  // no attrs
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.m, 64);
    EXPECT_EQ(td.n, 32);
    EXPECT_EQ(td.chunkNum, 1);
    EXPECT_EQ(td.chunkSize, 64);
    EXPECT_EQ(td.tailChunkSize, 64);
    EXPECT_GT(td.rowsPerCore, 0);
    EXPECT_GT(td.tailRows, 0);
    EXPECT_LE(td.tailRows, td.rowsPerCore);
    EXPECT_GT(info.blockNum, 0U);
}

// ============================================================================
// b. fp32_multi_core: shape=[32,128], n=128 > coreNum, verify multi-core
// ============================================================================
TEST_F(SamplePermuteCustomTilingTest, fp32_multi_core)
{
    gert::StorageShape xShape = {{32, 128}, {32, 128}};
    gert::StorageShape yShape = {{128, 32}, {128, 32}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT, ge::FORMAT_ND}},
        {{yShape, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.m, 32);
    EXPECT_EQ(td.n, 128);
    // n=128 with coreNum=64 => rowsPerCore = ceil(128/coreNum) = 2
    EXPECT_EQ(td.rowsPerCore, 2);
    EXPECT_EQ(td.tailRows, 2);
    EXPECT_GT(info.blockNum, 1U);
}

// ============================================================================
// c. fp32_single_output_row: shape=[256,1], n=1, verify single output row
// ============================================================================
TEST_F(SamplePermuteCustomTilingTest, fp32_single_output_row)
{
    gert::StorageShape xShape = {{256, 1}, {256, 1}};
    gert::StorageShape yShape = {{1, 256}, {1, 256}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT, ge::FORMAT_ND}},
        {{yShape, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.m, 256);
    EXPECT_EQ(td.n, 1);
    EXPECT_EQ(td.rowsPerCore, 1);
    EXPECT_EQ(td.tailRows, 1);
    EXPECT_EQ(info.blockNum, 1U);
}

// ============================================================================
// d. fp32_chunk_mode: shape=[16384,4], small UB(8192) to force chunking
// ============================================================================
TEST_F(SamplePermuteCustomTilingTest, fp32_chunk_mode)
{
    gert::StorageShape xShape = {{16384, 4}, {16384, 4}};
    gert::StorageShape yShape = {{4, 16384}, {4, 16384}};
    // Use small UB (8192 bytes) to force chunk mode
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT, ge::FORMAT_ND}},
        {{yShape, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 8192, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.m, 16384);
    EXPECT_EQ(td.n, 4);
    EXPECT_GT(td.chunkNum, 1);
    EXPECT_LT(td.chunkSize, 16384);
    EXPECT_GT(td.chunkSize, 0);
    EXPECT_GT(td.tailChunkSize, 0);
    EXPECT_LE(td.tailChunkSize, td.chunkSize);
}

// ============================================================================
// e. fp32_workspace: shape=[8,16], verify workspace=0
// ============================================================================
TEST_F(SamplePermuteCustomTilingTest, fp32_workspace)
{
    gert::StorageShape xShape = {{8, 16}, {8, 16}};
    gert::StorageShape yShape = {{16, 8}, {16, 8}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT, ge::FORMAT_ND}},
        {{yShape, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    ASSERT_GE(info.workspaceSizes.size(), 1U);
    EXPECT_EQ(info.workspaceSizes[0], 0U);
}

// ============================================================================
// f. bf16_small_fullload: shape=[64,32] bf16, verify bf16 support
// ============================================================================
TEST_F(SamplePermuteCustomTilingTest, bf16_small_fullload)
{
    gert::StorageShape xShape = {{64, 32}, {64, 32}};
    gert::StorageShape yShape = {{32, 64}, {32, 64}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_BF16, ge::FORMAT_ND}},
        {{yShape, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.m, 64);
    EXPECT_EQ(td.n, 32);
    EXPECT_EQ(td.chunkNum, 1);
    EXPECT_EQ(td.chunkSize, 64);
    EXPECT_EQ(td.tailChunkSize, 64);
    EXPECT_GT(td.rowsPerCore, 0);
    EXPECT_GT(info.blockNum, 0U);
}

} // namespace SamplePermuteCustomUT
