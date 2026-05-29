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
 * @file test_add_custom_tiling.cpp
 * @brief AddCustom 算子 Tiling 单元测试
 *
 * 测试覆盖：
 * - 基础 shape + fp16 路径（迭代一核心路径）
 * - 多核切分参数正确性
 * - UB 切分参数正确性
 * - 空 Tensor 处理
 * - float 数据类型路径
 * - bfloat16 数据类型路径（混合精度，迭代二新增）
 * - 不同 shape 大小的边界条件
 * - 多 TilingKey 分发验证（迭代二新增）
 */

#include <iostream>
#include <set>
#include <gtest/gtest.h>
#include "tiling_context_faker.h"
#include "tiling_case_executor.h"
#include "add_custom_tiling_data.h"

namespace AddCustomTilingUT {

using namespace std;
using namespace ge;
using namespace gert;

static const std::string OP_NAME = "AddCustom";

// ===========================================================================
// 测试用例参数结构
// ===========================================================================
struct AddCustomTilingTestParam {
    std::string caseName;
    std::initializer_list<int64_t> input1Shape;
    ge::DataType input1Dtype;
    ge::Format input1Format;
    std::initializer_list<int64_t> input2Shape;
    ge::DataType input2Dtype;
    ge::Format input2Format;
    std::initializer_list<int64_t> outputShape;
    ge::DataType outputDtype;
    ge::Format outputFormat;
    std::string socVersion;
    ge::graphStatus expectStatus;
    uint64_t expectTilingKey;
    std::vector<size_t> expectWorkspaces;
    uint64_t maxAIVNum;
    uint64_t ubSize;
    uint64_t tilingDataMaxSize;

    // 用于更精确验证的字段
    int64_t expectTotalLength;
    int64_t expectBlockNum;
};

// ===========================================================================
// 测试用例数据
// ===========================================================================
// 对于 CPU UT，我们重点验证：
// 1. Tiling 函数成功返回
// 2. totalLength 正确
// 3. blockNum > 0
// 4. 空 Tensor 处理
// 5. 不同 dtype 路径
//
// TilingKey 由 ASCENDC_TPL_SEL_PARAM(context, dtypeU32) 设置。
// 实测结果：DT_FLOAT16 → TilingKey=1, DT_FLOAT → TilingKey=0
// （dtypeU32 为 ge::DataType 枚举的 uint32_t 值）
//
// blockFormer = CeilAlign(CeilDiv(totalIdx, coreNum), ubBlockSize)
// 实测 coreNum=64（GetAivCoreNum），ubBlockSize=32（GetUbBlockSize）
// 对于 shape=[32,32], totalIdx=1024:
//   CeilDiv(1024, 64) = 16
//   CeilAlign(16, 32) = 32
//   blockNum = CeilDiv(1024, 32) = 32
//
// 通用计算：
//   rawBlock = CeilDiv(totalLength, 64)
//   blockFormer = CeilAlign(rawBlock, 32)
//   blockNum = CeilDiv(totalLength, blockFormer)

// Helper: compute expected blockNum given totalLength
static int64_t ComputeExpectedBlockNum(int64_t totalLength) {
    constexpr int64_t CORE_NUM = 64;
    constexpr int64_t UB_BLOCK_SIZE = 32;
    int64_t rawBlock = (totalLength + CORE_NUM - 1) / CORE_NUM;
    int64_t blockFormer = ((rawBlock + UB_BLOCK_SIZE - 1) / UB_BLOCK_SIZE) * UB_BLOCK_SIZE;
    if (blockFormer == 0) blockFormer = UB_BLOCK_SIZE;
    int64_t blockNum = (totalLength + blockFormer - 1) / blockFormer;
    return blockNum;
}

static AddCustomTilingTestParam testCases[] = {
    // === 迭代一核心路径：基础 shape + fp16 ===
    {
        "elemwise_fp16_32x32",             // caseName
        {32, 32}, ge::DT_FLOAT16, ge::FORMAT_ND,  // input1
        {32, 32}, ge::DT_FLOAT16, ge::FORMAT_ND,  // input2
        {32, 32}, ge::DT_FLOAT16, ge::FORMAT_ND,  // output
        "Ascend910B",                         // socVersion
        ge::GRAPH_SUCCESS,                    // expectStatus
        1UL,                                  // expectTilingKey (DT_FLOAT16=1)
        {0},                                  // expectWorkspaces
        64,                                   // maxAIVNum
        262144,                               // ubSize
        4096,                                 // tilingDataMaxSize
        1024,                                 // expectTotalLength
        ComputeExpectedBlockNum(1024)         // 32
    },

    // === 基础 shape + fp16 小规模 ===
    {
        "elemwise_fp16_1x16",
        {1, 16}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {1, 16}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {1, 16}, ge::DT_FLOAT16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,    // DT_FLOAT16=1
        {0},
        64, 262144, 4096,
        16,
        ComputeExpectedBlockNum(16)   // 1
    },

    // === 超大 shape + fp16 ===
    {
        "elemwise_fp16_large_1024x1024",
        {1024, 1024}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {1024, 1024}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {1024, 1024}, ge::DT_FLOAT16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,    // DT_FLOAT16=1
        {0},
        64, 262144, 4096,
        1048576,
        ComputeExpectedBlockNum(1048576)  // 64
    },

    // === float 数据类型 ===
    {
        "elemwise_float32_64x64",
        {64, 64}, ge::DT_FLOAT, ge::FORMAT_ND,
        {64, 64}, ge::DT_FLOAT, ge::FORMAT_ND,
        {64, 64}, ge::DT_FLOAT, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        0UL,    // DT_FLOAT=0
        {0},
        64, 262144, 4096,
        4096,
        ComputeExpectedBlockNum(4096)  // 64
    },

    // === 1D shape ===
    {
        "elemwise_fp16_1d_65536",
        {65536}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {65536}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {65536}, ge::DT_FLOAT16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,    // DT_FLOAT16=1
        {0},
        64, 262144, 4096,
        65536,
        ComputeExpectedBlockNum(65536)  // 64
    },

    // === 不同维度数但 shape 相同（无广播） ===
    {
        "elemwise_fp16_diff_rank_same_shape",
        {4, 8, 16}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {4, 8, 16}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {4, 8, 16}, ge::DT_FLOAT16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,    // DT_FLOAT16=1
        {0},
        64, 262144, 4096,
        512,
        ComputeExpectedBlockNum(512)  // 16
    },

    // === [迭代二新增] bf16 基本 shape ===
    // 说明：bf16 在 tiling 时映射到 DT_FLOAT16（DAV_2201 兼容性），
    // 因此 bf16 TilingKey = fp16 TilingKey = 1（而非 DT_BF16 原始枚举值 27）
    {
        "elemwise_bf16_32x32",
        {32, 32}, ge::DT_BF16, ge::FORMAT_ND,
        {32, 32}, ge::DT_BF16, ge::FORMAT_ND,
        {32, 32}, ge::DT_BF16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,    // bf16 映射到 fp16 → TilingKey=1
        {0},
        64, 262144, 4096,
        1024,
        ComputeExpectedBlockNum(1024)  // 32
    },

    // === [迭代二新增] bf16 1D shape ===
    {
        "elemwise_bf16_1d_65536",
        {65536}, ge::DT_BF16, ge::FORMAT_ND,
        {65536}, ge::DT_BF16, ge::FORMAT_ND,
        {65536}, ge::DT_BF16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,    // bf16 映射到 fp16 → TilingKey=1
        {0},
        64, 262144, 4096,
        65536,
        ComputeExpectedBlockNum(65536)  // 64
    },

    // === [迭代二新增] fp32 1D shape ===
    {
        "elemwise_fp32_1d_65536",
        {65536}, ge::DT_FLOAT, ge::FORMAT_ND,
        {65536}, ge::DT_FLOAT, ge::FORMAT_ND,
        {65536}, ge::DT_FLOAT, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        0UL,    // DT_FLOAT=0
        {0},
        64, 262144, 4096,
        65536,
        ComputeExpectedBlockNum(65536)  // 64
    },

    // === [迭代二新增] bf16 small shape ===
    {
        "elemwise_bf16_4x8",
        {4, 8}, ge::DT_BF16, ge::FORMAT_ND,
        {4, 8}, ge::DT_BF16, ge::FORMAT_ND,
        {4, 8}, ge::DT_BF16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,    // bf16 映射到 fp16 → TilingKey=1
        {0},
        64, 262144, 4096,
        32,
        ComputeExpectedBlockNum(32)  // 1
    },

    // ====================================================================
    // [迭代三新增] 边界情况：单元素
    // ====================================================================
    {
        "elemwise_fp16_single_1x1",
        {1, 1}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {1, 1}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {1, 1}, ge::DT_FLOAT16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,   // DT_FLOAT16=1
        {0},
        64, 262144, 4096,
        1,
        ComputeExpectedBlockNum(1)  // 1
    },

    // ====================================================================
    // [迭代三新增] 边界情况：非 2 的幂的 shape（测试 CeilDiv/CeilAlign）
    // ====================================================================
    {
        "elemwise_fp16_non_pow2_33x33",
        {33, 33}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {33, 33}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {33, 33}, ge::DT_FLOAT16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,   // DT_FLOAT16=1
        {0},
        64, 262144, 4096,
        1089,     // 33*33
        ComputeExpectedBlockNum(1089)  // 35
    },

    // ====================================================================
    // [迭代三新增] 单元素 + bf16
    // ====================================================================
    {
        "elemwise_bf16_single_1x1",
        {1, 1}, ge::DT_BF16, ge::FORMAT_ND,
        {1, 1}, ge::DT_BF16, ge::FORMAT_ND,
        {1, 1}, ge::DT_BF16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,    // bf16 映射到 fp16 → TilingKey=1
        {0},
        64, 262144, 4096,
        1,
        ComputeExpectedBlockNum(1)  // 1
    },

    // ====================================================================
    // [迭代三新增] 单元素 + fp32
    // ====================================================================
    {
        "elemwise_fp32_single_1x1",
        {1, 1}, ge::DT_FLOAT, ge::FORMAT_ND,
        {1, 1}, ge::DT_FLOAT, ge::FORMAT_ND,
        {1, 1}, ge::DT_FLOAT, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        0UL,   // DT_FLOAT=0
        {0},
        64, 262144, 4096,
        1,
        ComputeExpectedBlockNum(1)  // 1
    },

    // ====================================================================
    // [迭代三新增] 非 2 的幂 + fp32（CeilAlign 边界）
    // 100*97=9700 → rawBlock=152, blockFormer=160, blockNum=61
    // ====================================================================
    {
        "elemwise_fp32_non_pow2_100x97",
        {100, 97}, ge::DT_FLOAT, ge::FORMAT_ND,
        {100, 97}, ge::DT_FLOAT, ge::FORMAT_ND,
        {100, 97}, ge::DT_FLOAT, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        0UL,   // DT_FLOAT=0
        {0},
        64, 262144, 4096,
        9700,
        ComputeExpectedBlockNum(9700)  // 61
    },

    // ====================================================================
    // [迭代三新增] 高维 shape（7D）
    // ====================================================================
    {
        "elemwise_fp16_7d_shape",
        {2, 3, 4, 5, 6, 7, 8}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {2, 3, 4, 5, 6, 7, 8}, ge::DT_FLOAT16, ge::FORMAT_ND,
        {2, 3, 4, 5, 6, 7, 8}, ge::DT_FLOAT16, ge::FORMAT_ND,
        "Ascend910B",
        ge::GRAPH_SUCCESS,
        1UL,   // DT_FLOAT16=1
        {0},
        64, 262144, 4096,
        40320,    // 2*3*4*5*6*7*8
        ComputeExpectedBlockNum(40320)  // 63
    },
};

// ===========================================================================
// 测试 Fixture
// ===========================================================================
class AddCustomTilingTest : public testing::TestWithParam<AddCustomTilingTestParam> {
protected:
    static void SetUpTestCase()
    {
        std::cout << "AddCustomTilingTest SetUp." << std::endl;
    }
    static void TearDownTestCase()
    {
        std::cout << "AddCustomTilingTest TearDown." << std::endl;
    }
};

struct AddCustomCompileInfo {
} compileInfo;

static void TestOneParamCase(const AddCustomTilingTestParam &param)
{
    std::cout << "[TEST_CASE] " << param.caseName << std::endl;

    // 构造输入输出 shape
    gert::StorageShape input1StorageShape = {param.input1Shape, param.input1Shape};
    gert::StorageShape input2StorageShape = {param.input2Shape, param.input2Shape};
    gert::StorageShape outputStorageShape = {param.outputShape, param.outputShape};

    std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
        {{input1StorageShape, param.input1Dtype, param.input1Format},
         {input2StorageShape, param.input2Dtype, param.input2Format}});
    std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
        {{outputStorageShape, param.outputDtype, param.outputFormat}});
    std::vector<gert::TilingContextPara::OpAttr> attrs_;

    gert::TilingContextPara tilingContextPara(
        OP_NAME,
        inputTensorDesc_,
        outputTensorDesc_,
        attrs_,
        &compileInfo,
        param.maxAIVNum,
        param.ubSize,
        param.tilingDataMaxSize);

    // 使用 ExecuteTiling 获取 TilingInfo 以验证字段
    TilingInfo tilingInfo;
    bool success = ExecuteTiling(tilingContextPara, tilingInfo);
    ASSERT_TRUE(success) << "Tiling execution failed for: " << param.caseName;

    // 验证 TilingKey（根据 dtype 期望不同值）
    EXPECT_EQ(tilingInfo.tilingKey, static_cast<int64_t>(param.expectTilingKey))
        << "TilingKey mismatch for: " << param.caseName;

    // 验证 BlockDim
    EXPECT_EQ(tilingInfo.blockNum, param.expectBlockNum)
        << "BlockNum mismatch for: " << param.caseName;

    // 验证 TilingData 字段
    auto* rawTilingData = reinterpret_cast<AddCustomTilingData*>(tilingInfo.tilingData.get());

    // totalLength
    EXPECT_EQ(rawTilingData->totalLength, param.expectTotalLength)
        << "totalLength mismatch for: " << param.caseName;

    // blockNum
    EXPECT_EQ(rawTilingData->blockNum, param.expectBlockNum)
        << "blockNum in tiling data mismatch for: " << param.caseName;

    // ubFormer > 0
    EXPECT_GT(rawTilingData->ubFormer, 0)
        << "ubFormer should be > 0 for: " << param.caseName;

    // ubLoopOfFormerBlock > 0
    EXPECT_GT(rawTilingData->ubLoopOfFormerBlock, 0)
        << "ubLoopOfFormerBlock should be > 0 for: " << param.caseName;

    // blockFormer > 0
    EXPECT_GT(rawTilingData->blockFormer, 0)
        << "blockFormer should be > 0 for: " << param.caseName;

    // blockFormer 应该是 32 的倍数
    EXPECT_EQ(rawTilingData->blockFormer % 32, 0)
        << "blockFormer should be 32-aligned for: " << param.caseName;

    // totalLength 一致性：blockFormer * blockNum >= totalLength
    EXPECT_GE(rawTilingData->blockFormer * rawTilingData->blockNum, rawTilingData->totalLength)
        << "blockFormer * blockNum should cover totalLength for: " << param.caseName;

    // ubFormer 应该是 256/2=128(fp16) 或 256/4=64(float) 对齐
    // 取决于 dtype 的元素大小
    int64_t alignFactor = (param.input1Dtype == ge::DT_FLOAT) ? 64 : 128;
    EXPECT_EQ(rawTilingData->ubFormer % alignFactor, 0)
        << "ubFormer should be aligned to " << alignFactor << " for: " << param.caseName;

    // ubLoop 一致性：blockFormer 应能被 ubFormer 分块处理
    // 注意：尾块可能不整除，所以 ubLoopOfFormerBlock * ubFormer >= blockFormer
    EXPECT_GE(rawTilingData->ubLoopOfFormerBlock * rawTilingData->ubFormer, rawTilingData->blockFormer)
        << "UB loop * ubFormer should cover blockFormer for: " << param.caseName;
}

TEST_P(AddCustomTilingTest, tiling_test)
{
    const AddCustomTilingTestParam &param = GetParam();
    TestOneParamCase(param);
}

INSTANTIATE_TEST_SUITE_P(
    AddCustomTilingTests,
    AddCustomTilingTest,
    testing::ValuesIn(testCases));

// ===========================================================================
// 额外测试：空 Tensor 处理
// ===========================================================================
TEST(AddCustomTilingEmptyTest, empty_tensor_fp16)
{
    std::cout << "[TEST_CASE] empty_tensor_fp16" << std::endl;

    gert::StorageShape inputShape = {{0, 32}, {0, 32}};  // empty tensor
    gert::StorageShape outputShape = {{0, 32}, {0, 32}};

    std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
        {{inputShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {inputShape, ge::DT_FLOAT16, ge::FORMAT_ND}});
    std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
        {{outputShape, ge::DT_FLOAT16, ge::FORMAT_ND}});
    std::vector<gert::TilingContextPara::OpAttr> attrs_;

    gert::TilingContextPara tilingContextPara(
        OP_NAME,
        inputTensorDesc_,
        outputTensorDesc_,
        attrs_,
        &compileInfo,
        64, 262144, 4096);

    TilingInfo tilingInfo;
    bool success = ExecuteTiling(tilingContextPara, tilingInfo);
    ASSERT_TRUE(success) << "Tiling should succeed for empty tensor";

    // 空 Tensor：totalLength = 0，blockDim 应设为 1
    auto* rawData = reinterpret_cast<AddCustomTilingData*>(tilingInfo.tilingData.get());
    EXPECT_EQ(rawData->totalLength, 0) << "totalLength should be 0 for empty tensor";
    EXPECT_EQ(tilingInfo.blockNum, 1UL) << "blockDim should be 1 for empty tensor";
}

// ===========================================================================
// 额外测试：TilingKey 区分 dtype
// ===========================================================================
TEST(AddCustomTilingDtypeTest, tilingkey_distinguishes_dtype)
{
    std::cout << "[TEST_CASE] tilingkey_distinguishes_dtype" << std::endl;

    int64_t tilingKeyFp16 = -1;
    int64_t tilingKeyFloat = -1;

    gert::StorageShape shape = {{128, 128}, {128, 128}};
    gert::StorageShape outShape = {{128, 128}, {128, 128}};

    // fp16 测试
    {
        std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
            {{shape, ge::DT_FLOAT16, ge::FORMAT_ND},
             {shape, ge::DT_FLOAT16, ge::FORMAT_ND}});
        std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
            {{outShape, ge::DT_FLOAT16, ge::FORMAT_ND}});
        std::vector<gert::TilingContextPara::OpAttr> attrs_;

        gert::TilingContextPara tilingContextPara(
            OP_NAME, inputTensorDesc_, outputTensorDesc_, attrs_,
            &compileInfo, 64, 262144, 4096);
        TilingInfo info;
        ASSERT_TRUE(ExecuteTiling(tilingContextPara, info));
        tilingKeyFp16 = info.tilingKey;
    }

    // float 测试
    {
        std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
            {{shape, ge::DT_FLOAT, ge::FORMAT_ND},
             {shape, ge::DT_FLOAT, ge::FORMAT_ND}});
        std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
            {{outShape, ge::DT_FLOAT, ge::FORMAT_ND}});
        std::vector<gert::TilingContextPara::OpAttr> attrs_;

        gert::TilingContextPara tilingContextPara(
            OP_NAME, inputTensorDesc_, outputTensorDesc_, attrs_,
            &compileInfo, 64, 262144, 4096);
        TilingInfo info;
        ASSERT_TRUE(ExecuteTiling(tilingContextPara, info));
        tilingKeyFloat = info.tilingKey;
    }

    // fp16 和 float 应该有不同的 TilingKey
    EXPECT_NE(tilingKeyFp16, tilingKeyFloat)
        << "fp16 and float should have different TilingKeys";
    std::cout << "  fp16 TilingKey: " << tilingKeyFp16
              << ", float TilingKey: " << tilingKeyFloat << std::endl;
}

// ===========================================================================
// [迭代二/三] TilingKey 分发测试
// bf16 在 tiling 时映射到 fp16（DAV_2201 兼容性），
// 因此实际有 4 个 unique TilingKey：fp32_ELEWISE(0), fp16_ELEWISE(1),
// fp32_BROADCAST(256), fp16_BROADCAST(257)
// ===========================================================================
TEST(AddCustomTilingDispatchTest, all_four_tiling_keys_mapped_correctly)
{
    std::cout << "[TEST_CASE] all_four_tiling_keys_mapped_correctly" << std::endl;

    // 按 [dtype][mode] 存储 TilingKey
    // dtype: 0=fp32, 1=fp16, 2=bf16
    // mode: 0=ELEWISE, 1=BROADCAST
    int64_t tilingKeys[3][2];
    for (auto& row : tilingKeys) {
        for (auto& tk : row) {
            tk = -1;
        }
    }

    gert::StorageShape elemShape = {{128, 128}, {128, 128}};
    gert::StorageShape brcShape1 = {{1, 128}, {1, 128}};
    gert::StorageShape brcShape2 = {{64, 128}, {64, 128}};
    gert::StorageShape outShape = {{64, 128}, {64, 128}};

    ge::DataType dtypes[3] = {ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BF16};
    const char* dtypeNames[3] = {"fp32", "fp16", "bf16"};
    const char* modeNames[2] = {"ELEWISE", "BROADCAST"};

    for (int di = 0; di < 3; di++) {
        // --- MODE=0 (ELEWISE) ---
        {
            std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
                {{elemShape, dtypes[di], ge::FORMAT_ND},
                 {elemShape, dtypes[di], ge::FORMAT_ND}});
            std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
                {{outShape, dtypes[di], ge::FORMAT_ND}});
            std::vector<gert::TilingContextPara::OpAttr> attrs_;

            gert::TilingContextPara tilingContextPara(
                OP_NAME, inputTensorDesc_, outputTensorDesc_, attrs_,
                &compileInfo, 64, 262144, 4096);
            TilingInfo info;
            ASSERT_TRUE(ExecuteTiling(tilingContextPara, info));
            tilingKeys[di][0] = info.tilingKey;
        }

        // --- MODE=1 (BROADCAST) ---
        {
            std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
                {{brcShape1, dtypes[di], ge::FORMAT_ND},
                 {brcShape2, dtypes[di], ge::FORMAT_ND}});
            std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
                {{outShape, dtypes[di], ge::FORMAT_ND}});
            std::vector<gert::TilingContextPara::OpAttr> attrs_;

            gert::TilingContextPara tilingContextPara(
                OP_NAME, inputTensorDesc_, outputTensorDesc_, attrs_,
                &compileInfo, 64, 262144, 4096);
            TilingInfo info;
            ASSERT_TRUE(ExecuteTiling(tilingContextPara, info));
            tilingKeys[di][1] = info.tilingKey;
        }
    }

    // 验证所有 TilingKey 都设置了
    // bf16 映射到 fp16，所以 bf16 的 TilingKey == fp16 的 TilingKey
    // 期望映射：
    //   fp32 ELEWISE=0, fp16/bf16 ELEWISE=1
    //   fp32 BROADCAST=256, fp16/bf16 BROADCAST=257
    EXPECT_EQ(tilingKeys[0][0], 0)   << "fp32 ELEWISE should be 0";
    EXPECT_EQ(tilingKeys[1][0], 1)   << "fp16 ELEWISE should be 1";
    EXPECT_EQ(tilingKeys[2][0], 1)   << "bf16 ELEWISE should match fp16=1";
    EXPECT_EQ(tilingKeys[0][1], 256) << "fp32 BROADCAST should be 256";
    EXPECT_EQ(tilingKeys[1][1], 257) << "fp16 BROADCAST should be 257";
    EXPECT_EQ(tilingKeys[2][1], 257) << "bf16 BROADCAST should match fp16=257";

    // 验证 ELEWISE 和 BROADCAST 模式对每种 dtype 产生不同 TilingKey
    for (int di = 0; di < 3; di++) {
        EXPECT_NE(tilingKeys[di][0], tilingKeys[di][1])
            << dtypeNames[di] << " should have different TilingKeys for ELEWISE vs BROADCAST";
    }

    // 输出所有 TilingKey 映射
    std::cout << "  TilingKey mapping (dtype x mode):" << std::endl;
    for (int di = 0; di < 3; di++) {
        std::cout << "    " << dtypeNames[di] << ": ELEWISE=" << tilingKeys[di][0]
                  << ", BROADCAST=" << tilingKeys[di][1] << std::endl;
    }
}

// ===========================================================================
// [迭代三新增] 标量-标量 ELEWISE 路径
// 两个输入均为 {} (rank=0)，EnsureNotScalar 后均变为 [1]，走 ELEWISE 路径
// ===========================================================================
TEST(AddCustomTilingEdgeTest, scalar_scalar_elemwise)
{
    std::cout << "[TEST_CASE] scalar_scalar_elemwise" << std::endl;

    // 两个标量输入
    gert::StorageShape scalarShape = {{}, {}};
    gert::StorageShape outScalarShape = {{}, {}};

    std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
        {{scalarShape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {scalarShape, ge::DT_FLOAT16, ge::FORMAT_ND}});
    std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
        {{outScalarShape, ge::DT_FLOAT16, ge::FORMAT_ND}});
    std::vector<gert::TilingContextPara::OpAttr> attrs_;

    gert::TilingContextPara tilingContextPara(
        OP_NAME, inputTensorDesc_, outputTensorDesc_, attrs_,
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    ASSERT_TRUE(ExecuteTiling(tilingContextPara, info));

    // 标量走 ELEWISE 路径，TilingKey=1 (DT_FLOAT16=1)
    EXPECT_EQ(info.tilingKey, 1) << "scalar-scalar should use ELEWISE TilingKey";
    // EnsureNotScalar → [1], totalIdx=1, blockFormer=CeilAlign(CeilDiv(1,64),32)=32
    // blockNum=CeilDiv(1,32)=1
    EXPECT_EQ(info.blockNum, 1UL) << "scalar-scalar blockNum should be 1";

    auto* rawData = reinterpret_cast<AddCustomTilingData*>(info.tilingData.get());
    EXPECT_EQ(rawData->totalLength, 1) << "scalar-scalar totalLength should be 1";
    EXPECT_EQ(rawData->blockNum, 1) << "scalar-scalar blockNum in tiling data should be 1";
    EXPECT_GT(rawData->blockFormer, 0) << "blockFormer should be > 0";
    EXPECT_GT(rawData->ubFormer, 0) << "ubFormer should be > 0";
}

// ===========================================================================
// [迭代三新增] 极小 shape（totalIdx=2），测试 blockFormer 对齐行为
// 2 < coreNum → rawBlock=1, blockFormer=CeilAlign(1,32)=32, blockNum=1
// ubLoopOfFormerBlock=CeilDiv(2,ubFormer)=1
// ===========================================================================
TEST(AddCustomTilingEdgeTest, tiny_shape_fp16_1x2)
{
    std::cout << "[TEST_CASE] tiny_shape_fp16_1x2" << std::endl;

    gert::StorageShape shape = {{2}, {2}};
    gert::StorageShape outShape = {{2}, {2}};

    std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
        {{shape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {shape, ge::DT_FLOAT16, ge::FORMAT_ND}});
    std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
        {{outShape, ge::DT_FLOAT16, ge::FORMAT_ND}});
    std::vector<gert::TilingContextPara::OpAttr> attrs_;

    gert::TilingContextPara tilingContextPara(
        OP_NAME, inputTensorDesc_, outputTensorDesc_, attrs_,
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    ASSERT_TRUE(ExecuteTiling(tilingContextPara, info));

    EXPECT_EQ(info.tilingKey, 1) << "fp16 TilingKey should be 1";
    EXPECT_EQ(info.blockNum, 1UL) << "tiny shape blockNum should be 1";

    auto* rawData = reinterpret_cast<AddCustomTilingData*>(info.tilingData.get());
    EXPECT_EQ(rawData->totalLength, 2);
    EXPECT_EQ(rawData->blockNum, 1);
    // 验证 ubLoopOfFormerBlock >= 1
    EXPECT_GE(rawData->ubLoopOfFormerBlock, 1);
}

// ===========================================================================
// [迭代三新增] 大数据量验证 ub 分块循环的正确性
// shape=[1, 1, 200000] fp16 → totalLength=200000
// coreNum=64, rawBlock=3125, blockFormer=CeilAlign(3125,32)=3136
// blockNum=CeilDiv(200000,3136)=64 (63*3136=197568, 64*3136=200704 > 200000)
// ubFormer for fp16: 184*1024/(3*2)=31402, alignF=128, ubFormer=31360
// ubLoopOfFormerBlock=CeilDiv(3136,31360)=1
// ===========================================================================
TEST(AddCustomTilingEdgeTest, large_ub_split_fp16)
{
    std::cout << "[TEST_CASE] large_ub_split_fp16" << std::endl;

    gert::StorageShape shape = {{1, 1, 200000}, {1, 1, 200000}};
    gert::StorageShape outShape = {{1, 1, 200000}, {1, 1, 200000}};

    std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
        {{shape, ge::DT_FLOAT16, ge::FORMAT_ND},
         {shape, ge::DT_FLOAT16, ge::FORMAT_ND}});
    std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
        {{outShape, ge::DT_FLOAT16, ge::FORMAT_ND}});
    std::vector<gert::TilingContextPara::OpAttr> attrs_;

    gert::TilingContextPara tilingContextPara(
        OP_NAME, inputTensorDesc_, outputTensorDesc_, attrs_,
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    ASSERT_TRUE(ExecuteTiling(tilingContextPara, info));

    EXPECT_EQ(info.tilingKey, 1) << "fp16 TilingKey should be 1";
    EXPECT_GT(info.blockNum, 1UL) << "large shape should use multiple blocks";

    auto* rawData = reinterpret_cast<AddCustomTilingData*>(info.tilingData.get());
    EXPECT_EQ(rawData->totalLength, 200000);
    EXPECT_GT(rawData->blockNum, 1);
    // 验证 blockFormer * blockNum 能覆盖 totalLength
    EXPECT_GE(rawData->blockFormer * rawData->blockNum, rawData->totalLength);
    // 验证 ubFormer 是 128 的倍数（fp16: 256/2=128）
    EXPECT_EQ(rawData->ubFormer % 128, 0);
    // 验证 ubLoopOfFormerBlock >= 1
    EXPECT_GE(rawData->ubLoopOfFormerBlock, 1);
    std::cout << "  totalLength=" << rawData->totalLength
              << ", blockFormer=" << rawData->blockFormer
              << ", blockNum=" << rawData->blockNum
              << ", ubFormer=" << rawData->ubFormer
              << ", ubLoopOfFormerBlock=" << rawData->ubLoopOfFormerBlock
              << std::endl;
}

} // namespace AddCustomTilingUT
