/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

// ============================================================================
// CPU Mock 验证程序 - probe_broadcast_scalar_scalar
// 模拟 Kernel 的 OneDim 分支 Adds 逻辑
// TilingKey: TK_BROADCAST (0x01)
// Dtype: float32
// Shape: input1=[], input2=[] (双标量)
// 策略: Adds 路径 (input2 标量 → Adds(output, input1, scalar, 1))
// ============================================================================

#include <cstdint>
#include <cstdio>
#include <cmath>
#include <vector>
#include <cstring>

#include "../op_kernel/probe_broadcast_scalar_scalar_tiling.h"
#include "data_utils.h"

// === Adds 模拟实现 (OneDim 分支) ===
// 双标量场景: input1=[], input2=[]
// 输出: output[] = input1[] + input2[]
// 使用 Adds 路径: isInput2Scalar = true
//   scalar = input2Gm[0]
//   output = input1Local[0] + scalar
void mock_kernel_broadcast_onedim(const float* input1, const float* input2, float* output,
                                  const AddCustomTilingData& tiling)
{
    // OneDim 分支：双标量输入
    // 检测标量: stride == 0
    bool isInput2Scalar = (tiling.input1Strides[0] == 0);
    bool isInput1Scalar = (tiling.input0Strides[0] == 0);

    printf("[Mock] OneDim Branch: isInput1Scalar=%d, isInput2Scalar=%d\n",
           isInput1Scalar, isInput2Scalar);

    if (isInput2Scalar) {
        // 路径 A: input2 是标量 → Adds(output, input1, scalar)
        float scalar = input2[0];
        printf("[Mock] Using Adds path: output = input1 + scalar(%f)\n", scalar);
        output[0] = input1[0] + scalar;
    } else if (isInput1Scalar) {
        // 路径 B: input1 是标量 → Adds(output, input2, scalar)
        float scalar = input1[0];
        printf("[Mock] Using Adds path: output = input2 + scalar(%f)\n", scalar);
        output[0] = input2[0] + scalar;
    } else {
        // 路径 C: 两者均非标量 → Add
        printf("[Mock] Using Add path: output = input1 + input2\n");
        output[0] = input1[0] + input2[0];
    }
}

int main(int argc, char* argv[])
{
    printf("=== CPU Mock: probe_broadcast_scalar_scalar ===\n");

    // ============ 穿刺参数设置 ============
    // TilingKey: TK_BROADCAST (0x01)
    // Dtype: float32
    // Shape: input1=[], input2=[] (双标量)
    // ====================================

    int64_t totalLength = 1;
    int32_t coreNum = 1;

    // Elewise 字段（不使用，设默认值）
    int64_t blockFormer = 1;
    int64_t blockNum = 1;
    int64_t ubFormer = 1;
    int64_t ubLoopOfFormerBlock = 1;
    int64_t ubTailOfFormerBlock = 1;
    int64_t ubLoopOfTailBlock = 1;
    int64_t ubTailOfTailBlock = 1;

    // Broadcast 字段
    int64_t shapeLen = 1;
    int64_t outputDims[BROADCAST_DIMS_MAX] = {1};
    int64_t input0Strides[BROADCAST_DIMS_MAX] = {0}; // input1 标量
    int64_t input1Strides[BROADCAST_DIMS_MAX] = {0}; // input2 标量
    int64_t outputStrides[BROADCAST_DIMS_MAX] = {1};
    int64_t ubSplitAxis = 0;
    int64_t ubFormerBrc = 1;
    int64_t ubOuter = 1;
    int64_t ubTailBrc = 1;
    int64_t dimProductBeforeUbInner = 1;

    constexpr size_t elemSize = 4;  // float32
    size_t byteSize = totalLength * elemSize;

    // 设置 Tiling 数据
    AddCustomTilingData tiling;
    tiling.totalLength = totalLength;
    tiling.coreNum = coreNum;
    tiling.blockFormer = blockFormer;
    tiling.blockNum = blockNum;
    tiling.ubFormer = ubFormer;
    tiling.ubLoopOfFormerBlock = ubLoopOfFormerBlock;
    tiling.ubTailOfFormerBlock = ubTailOfFormerBlock;
    tiling.ubLoopOfTailBlock = ubLoopOfTailBlock;
    tiling.ubTailOfTailBlock = ubTailOfTailBlock;
    tiling.shapeLen = shapeLen;
    for (int64_t i = 0; i < BROADCAST_DIMS_MAX; i++) {
        tiling.outputDims[i] = outputDims[i];
        tiling.input0Strides[i] = input0Strides[i];
        tiling.input1Strides[i] = input1Strides[i];
        tiling.outputStrides[i] = outputStrides[i];
    }
    tiling.ubSplitAxis = ubSplitAxis;
    tiling.ubFormerBrc = ubFormerBrc;
    tiling.ubOuter = ubOuter;
    tiling.ubTailBrc = ubTailBrc;
    tiling.dimProductBeforeUbInner = dimProductBeforeUbInner;

    // 读取输入数据
    std::vector<float> input1Data(totalLength);
    std::vector<float> input2Data(totalLength);

    if (!ReadFile("./input/input_x.bin", byteSize, input1Data.data(), byteSize)) {
        fprintf(stderr, "Failed to read input_x.bin\n");
        return 1;
    }
    if (!ReadFile("./input/input_y.bin", byteSize, input2Data.data(), byteSize)) {
        fprintf(stderr, "Failed to read input_y.bin\n");
        return 1;
    }

    printf("input1 = %f\n", input1Data[0]);
    printf("input2 = %f\n", input2Data[0]);

    // 执行 Kernel 模拟
    std::vector<float> outputData(totalLength, 0.0f);
    mock_kernel_broadcast_onedim(input1Data.data(), input2Data.data(), outputData.data(), tiling);

    printf("output = %f\n", outputData[0]);

    // 计算 golden: output = input1 + input2
    float golden = input1Data[0] + input2Data[0];
    printf("golden = %f\n", golden);

    // 写入输出文件
    if (!WriteFile("./output/output.bin", outputData.data(), byteSize)) {
        fprintf(stderr, "Failed to write output.bin\n");
        return 1;
    }

    // 精度验证
    float diff = std::fabs(outputData[0] - golden);
    float rtol = 1e-4f;   // float32: rtol=1e-4
    float atol = 1e-4f;   // float32: atol=1e-4
    bool pass = (diff <= atol + rtol * std::fabs(golden));

    printf("\n=== 验证结果 ===\n");
    printf("output = %.10f\n", outputData[0]);
    printf("golden = %.10f\n", golden);
    printf("diff   = %.10f\n", diff);
    printf("rtol   = %.6f, atol = %.6f\n", rtol, atol);
    printf("status = %s\n", pass ? "PASSED" : "FAILED");

    return pass ? 0 : 1;
}
