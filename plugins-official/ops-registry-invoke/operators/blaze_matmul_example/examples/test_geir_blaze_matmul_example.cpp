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
 * @file test_geir_blaze_matmul_example.cpp
 * @brief GE IR 调用示例 - BlazeMatmulExample 算子
 *
 * 演示通过 GE IR 图模式调用 BlazeMatmulExample 算子:
 *   C = A × B^T  (transpose_a=false, transpose_b=true)
 *   A: (M, K) BF16, B: (K, N) BF16 → C: (M, N) BF16
 */

#include <iostream>
#include <fstream>
#include <string.h>
#include <stdint.h>
#include <vector>
#include <string>
#include <map>
#include <cmath>
#include "assert.h"

#include "graph.h"
#include "types.h"
#include "tensor.h"
#include "ge_error_codes.h"
#include "ge_api_types.h"
#include "ge_api.h"
#include "array_ops.h"
#include "ge_ir_build.h"

#include "../op_graph/blaze_matmul_example_proto.h"

#define FAILED -1
#define SUCCESS 0

using namespace ge;
using std::map;
using std::string;
using std::vector;

string GetTime()
{
    time_t timep;
    time(&timep);
    char tmp[64];
    strftime(tmp, sizeof(tmp), "%Y-%m-%d %H:%M:%S,000", localtime(&timep));
    return tmp;
}

uint32_t GetDataTypeSize(DataType dt)
{
    if (dt == ge::DT_FLOAT) {
        return 4;
    } else if (dt == ge::DT_FLOAT16) {
        return 2;
    } else if (dt == ge::DT_BF16) {
        return 2;
    } else if (dt == ge::DT_INT32) {
        return 4;
    } else if (dt == ge::DT_INT64) {
        return 8;
    } else if (dt == ge::DT_INT8) {
        return 1;
    }
    return 4;
}

static uint16_t FloatToBf16(float f)
{
    uint32_t bits;
    memcpy(&bits, &f, sizeof(float));
    return static_cast<uint16_t>(bits >> 16);
}

static float Bf16ToFloat(uint16_t bf16)
{
    uint32_t bits = static_cast<uint32_t>(bf16) << 16;
    float f;
    memcpy(&f, &bits, sizeof(float));
    return f;
}

int32_t GenBf16OnesData(vector<int64_t> shapes, Tensor& input_tensor, TensorDesc& input_tensor_desc, float value)
{
    input_tensor_desc.SetRealDimCnt(shapes.size());
    size_t size = 1;
    for (uint32_t i = 0; i < shapes.size(); i++) {
        size *= shapes[i];
    }
    uint32_t data_len = size * 2;
    uint16_t* pData = new (std::nothrow) uint16_t[size];
    for (size_t i = 0; i < size; ++i) {
        pData[i] = FloatToBf16(value);
    }
    input_tensor = Tensor(input_tensor_desc, reinterpret_cast<uint8_t*>(pData), data_len);
    return SUCCESS;
}

int32_t WriteDataToFile(string bin_file, uint64_t data_size, uint8_t* inputData)
{
    FILE* fp = fopen(bin_file.c_str(), "w");
    fwrite(inputData, sizeof(uint8_t), data_size, fp);
    fclose(fp);
    return SUCCESS;
}

int CreateOppInGraph(
    DataType inDtype, std::vector<ge::Tensor>& input, std::vector<Operator>& inputs, std::vector<Operator>& outputs,
    Graph& graph)
{
    Status ret = SUCCESS;

    // 2D GEMM: A(64,64) × B(64,64)^T → C(64,64)
    const int64_t M = 64;
    const int64_t K = 64;
    const int64_t N = 64;

    auto matmul1 = op::BlazeMatmulExample("matmul1");
    matmul1.set_attr_transpose_a(false);
    matmul1.set_attr_transpose_b(true);

    // 输入 x1: A (M, K) BF16
    vector<int64_t> x1Shape = {M, K};
    auto placeholder1 = op::Data("placeholder1").set_attr_index(0);
    TensorDesc x1_desc = TensorDesc(ge::Shape(x1Shape), FORMAT_ND, DT_BF16);
    x1_desc.SetPlacement(ge::kPlacementHost);
    x1_desc.SetFormat(FORMAT_ND);
    Tensor tensor_x1;
    ret = GenBf16OnesData(x1Shape, tensor_x1, x1_desc, 1.0f);
    if (ret != SUCCESS) {
        printf("%s - ERROR - Generate x1 data failed\n", GetTime().c_str());
        return FAILED;
    }
    placeholder1.update_input_desc_x(x1_desc);
    input.push_back(tensor_x1);
    graph.AddOp(placeholder1);
    matmul1.set_input_x1(placeholder1);

    // 输入 x2: B (K, N) BF16
    vector<int64_t> x2Shape = {K, N};
    auto placeholder2 = op::Data("placeholder2").set_attr_index(1);
    TensorDesc x2_desc = TensorDesc(ge::Shape(x2Shape), FORMAT_ND, DT_BF16);
    x2_desc.SetPlacement(ge::kPlacementHost);
    x2_desc.SetFormat(FORMAT_ND);
    Tensor tensor_x2;
    ret = GenBf16OnesData(x2Shape, tensor_x2, x2_desc, 1.0f);
    if (ret != SUCCESS) {
        printf("%s - ERROR - Generate x2 data failed\n", GetTime().c_str());
        return FAILED;
    }
    placeholder2.update_input_desc_x(x2_desc);
    input.push_back(tensor_x2);
    graph.AddOp(placeholder2);
    matmul1.set_input_x2(placeholder2);

    // 输出 y: C (M, N) BF16
    vector<int64_t> yShape = {M, N};
    TensorDesc y_desc = TensorDesc(ge::Shape(yShape), FORMAT_ND, DT_BF16);
    matmul1.update_output_desc_y(y_desc);

    outputs.push_back(matmul1);
    return SUCCESS;
}

int main(int argc, char* argv[])
{
    const char* graph_name = "blaze_matmul_example_ge_irrun_test";
    Graph graph(graph_name);
    std::vector<ge::Tensor> input;

    printf("%s - INFO - Initialize ge\n", GetTime().c_str());
    std::map<AscendString, AscendString> global_options = {{"ge.exec.deviceId", "0"}, {"ge.graphRunMode", "1"}};
    Status ret = ge::GEInitialize(global_options);
    if (ret != SUCCESS) {
        printf("%s - ERROR - GEInitialize failed\n", GetTime().c_str());
        return FAILED;
    }

    std::vector<Operator> inputs{};
    std::vector<Operator> outputs{};

    DataType inDtype = DT_BF16;
    ret = CreateOppInGraph(inDtype, input, inputs, outputs, graph);
    if (ret != SUCCESS) {
        printf("%s - ERROR - CreateOppInGraph failed\n", GetTime().c_str());
        return FAILED;
    }

    if (!inputs.empty() && !outputs.empty()) {
        graph.SetInputs(inputs).SetOutputs(outputs);
    }

    std::map<AscendString, AscendString> build_options = {};
    printf("%s - INFO - Create session\n", GetTime().c_str());
    ge::Session* session = new Session(build_options);
    if (session == nullptr) {
        printf("%s - ERROR - Create session failed\n", GetTime().c_str());
        return FAILED;
    }

    std::map<AscendString, AscendString> graph_options = {};
    uint32_t graph_id = 0;
    ret = session->AddGraph(graph_id, graph, graph_options);
    printf("%s - INFO - AddGraph success\n", GetTime().c_str());

    // Dump graph
    std::string dump_path = "./dump";
    aclgrphDumpGraph(graph, dump_path.c_str(), dump_path.length());

    printf("%s - INFO - RunGraph\n", GetTime().c_str());
    std::vector<ge::Tensor> output;
    ret = session->RunGraph(graph_id, input, output);
    if (ret != SUCCESS) {
        printf("%s - ERROR - RunGraph failed\n", GetTime().c_str());
        delete session;
        GEFinalize();
        return FAILED;
    }
    printf("%s - INFO - RunGraph success\n", GetTime().c_str());

    // 验证输出
    bool allPassed = true;
    int output_num = output.size();
    for (int i = 0; i < output_num; i++) {
        std::cout << "output " << i << " dtype: " << output[i].GetTensorDesc().GetDataType() << std::endl;
        string output_file = "./blaze_matmul_example_ge_irrun_test_npu_output_" + std::to_string(i) + ".bin";
        uint8_t* output_data = output[i].GetData();
        int64_t output_shape_size = output[i].GetTensorDesc().GetShape().GetShapeSize();
        uint32_t data_size = output_shape_size * GetDataTypeSize(output[i].GetTensorDesc().GetDataType());
        WriteDataToFile(output_file, data_size, output_data);

        // BF16 验证: A=1.0, B=1.0 → C[i,j] = K = 64
        if (output[i].GetTensorDesc().GetDataType() == DT_BF16) {
            uint16_t* bf16_data = reinterpret_cast<uint16_t*>(output_data);
            float expected = 64.0f;
            int64_t checkCount = std::min(output_shape_size, static_cast<int64_t>(16));
            for (int64_t j = 0; j < checkCount; ++j) {
                float actual = Bf16ToFloat(bf16_data[j]);
                float diff = std::fabs(actual - expected);
                if (diff > 0.02f * std::fabs(expected) && diff > 0.02f) {
                    printf("FAIL: output[%ld] = %f, expected = %f\n", j, actual, expected);
                    allPassed = false;
                }
            }
        }
    }

    if (allPassed) {
        printf("PASS: BlazeMatmulExample GE IR example verified\n");
    }

    ge::AscendString error_msg = ge::GEGetErrorMsgV2();
    std::string error_str(error_msg.GetString());
    std::cout << "Error message: " << error_str << std::endl;
    ge::AscendString warning_msg = ge::GEGetWarningMsgV2();
    std::string warning_str(warning_msg.GetString());
    std::cout << "Warning message: " << warning_str << std::endl;

    printf("%s - INFO - Finalize ge\n", GetTime().c_str());
    ret = ge::GEFinalize();
    if (ret != SUCCESS) {
        printf("%s - ERROR - GEFinalize failed\n", GetTime().c_str());
        return FAILED;
    }

    delete session;
    return allPassed ? SUCCESS : FAILED;
}