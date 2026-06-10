/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the software repository for the full text of the License.
 */

#include <iostream>
#include <gtest/gtest.h>
#include "tiling_context_faker.h"
#include "tiling_case_executor.h"
#include "quant_matmul_gelu_example_tiling_data.h"

namespace QuantMatmulGeluExampleUT {
using namespace std;
using namespace ge;
using namespace gert;
static const std::string OP_NAME = "QuantMatmulGeluExample";

struct QuantMatmulGeluExampleTestParam {
    std::string caseName;
    std::initializer_list<int64_t> x1Shape;
    ge::DataType x1Dtype;
    ge::Format x1Format;
    std::initializer_list<int64_t> x2Shape;
    ge::DataType x2Dtype;
    ge::Format x2Format;
    std::initializer_list<int64_t> scaleShape;
    ge::DataType scaleDtype;
    std::initializer_list<int64_t> pertokenShape;
    ge::DataType pertokenDtype;
    std::initializer_list<int64_t> biasShape;
    ge::DataType biasDtype;
    std::initializer_list<int64_t> yShape;
    ge::DataType yDtype;
    std::string socVersion;
    ge::graphStatus status;
    uint64_t maxAIVNum;
    uint64_t maxAICNum;
    uint64_t ubSize;
    uint64_t tilingDataMaxSize;
};

static QuantMatmulGeluExampleTestParam testCases[] = {
    {"quant_matmul_gelu_example_0",
     {256, 256}, ge::DT_INT8, ge::FORMAT_ND,
     {256, 256}, ge::DT_INT8, ge::FORMAT_ND,
     {256}, ge::DT_FLOAT,
     {256}, ge::DT_FLOAT,
     {256}, ge::DT_FLOAT,
     {256, 256}, ge::DT_BF16,
     "Ascend950", ge::GRAPH_SUCCESS,
     32, 32, 262144, 4096},
    {"quant_matmul_gelu_example_1",
     {64, 64}, ge::DT_INT8, ge::FORMAT_ND,
     {64, 64}, ge::DT_INT8, ge::FORMAT_ND,
     {64}, ge::DT_FLOAT,
     {64}, ge::DT_FLOAT,
     {64}, ge::DT_FLOAT,
     {64, 64}, ge::DT_BF16,
     "Ascend950", ge::GRAPH_SUCCESS,
     32, 32, 262144, 4096},
    {"quant_matmul_gelu_example_2_min_aligned",
     {16, 16}, ge::DT_INT8, ge::FORMAT_ND,
     {16, 16}, ge::DT_INT8, ge::FORMAT_ND,
     {16}, ge::DT_FLOAT,
     {16}, ge::DT_FLOAT,
     {16}, ge::DT_FLOAT,
     {16, 16}, ge::DT_BF16,
     "Ascend950", ge::GRAPH_SUCCESS,
     32, 32, 262144, 4096},
};

class QuantMatmulGeluExampleTilingTest : public testing::TestWithParam<QuantMatmulGeluExampleTestParam> {
protected:
    static void SetUpTestCase()
    {
        std::cout << "QuantMatmulGeluExampleTilingTest SetUp." << std::endl;
    }

    static void TearDownTestCase()
    {
        std::cout << "QuantMatmulGeluExampleTilingTest TearDown." << std::endl;
    }
};

struct QuantMatmulGeluExampleCompileInfo {
} compileInfo;

static void TestOneParamCase(const QuantMatmulGeluExampleTestParam &param)
{
    std::cout << "[TEST_CASE] " << param.caseName << std::endl;
    gert::StorageShape x1Shape = {param.x1Shape, param.x1Shape};
    gert::StorageShape x2Shape = {param.x2Shape, param.x2Shape};
    gert::StorageShape scaleShape = {param.scaleShape, param.scaleShape};
    gert::StorageShape pertokenShape = {param.pertokenShape, param.pertokenShape};
    gert::StorageShape biasShape = {param.biasShape, param.biasShape};
    gert::StorageShape yShape = {param.yShape, param.yShape};
    std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
        {{x1Shape, param.x1Dtype, param.x1Format},
         {x2Shape, param.x2Dtype, param.x2Format},
         {scaleShape, param.scaleDtype, ge::FORMAT_ND},
         {pertokenShape, param.pertokenDtype, ge::FORMAT_ND},
         {biasShape, param.biasDtype, ge::FORMAT_ND}});
    std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
        {{yShape, param.yDtype, ge::FORMAT_ND}});
    std::vector<gert::TilingContextPara::OpAttr> attrs_;
    gert::TilingContextPara tilingContextPara(
        OP_NAME,
        inputTensorDesc_,
        outputTensorDesc_,
        attrs_,
        &compileInfo,
        param.maxAICNum,
        param.ubSize,
        param.tilingDataMaxSize);
    ExecuteTestCase(tilingContextPara, param.status, EMPTY_EXPECT_TILING_DATA);
}

TEST_P(QuantMatmulGeluExampleTilingTest, tiling_test)
{
    const QuantMatmulGeluExampleTestParam &param = GetParam();
    TestOneParamCase(param);
}

INSTANTIATE_TEST_SUITE_P(
    QuantMatmulGeluExampleTilingTests,
    QuantMatmulGeluExampleTilingTest,
    testing::ValuesIn(testCases));

}