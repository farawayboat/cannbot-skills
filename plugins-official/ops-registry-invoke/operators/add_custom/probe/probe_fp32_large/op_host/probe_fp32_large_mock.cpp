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
// CPU Mock 验证 - 模板穿刺 probe_fp32_large
// 验证目的: fp32 大 shape Tiling 参数正确性（CPU 模拟）
// 在无 NPU 硬件环境中，通过 CPU 执行相同的 Tiling + Add 算法逻辑验证正确性
//
// 穿刺参数（来自 PLAN.md 迭代二 穿刺6）:
//   Shape: [100000] float32
//   核数: 24 (上限)
//   blockFormer: 4608 (512对齐)
//   ubFormer: 15680
//   ubLoop: 1
// ============================================================================

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <algorithm>
#include "data_utils.h"

// Tiling 数据结构 - 与 kernel 端完全一致
struct AddCustomTilingData {
    int64_t totalLength;
    int32_t coreNum;
    int64_t blockFormer;
    int64_t blockNum;
    int64_t ubFormer;
    int64_t ubLoopOfFormerBlock;
    int64_t ubTailOfFormerBlock;
    int64_t ubLoopOfTailBlock;
    int64_t ubTailOfTailBlock;
};

// ============================================================================
// CPU Mock: 模拟 Kernel 的 Tiling + Add 逻辑
// 与 op_kernel/probe_fp32_large_kernel.asc 中的 KernelAddElewise 逻辑一致
// ============================================================================
void mockKernelProcess(const float* input1Gm, const float* input2Gm,
                       float* outputGm, const AddCustomTilingData& tiling,
                       int64_t blockIdx)
{
    int64_t blockNum = tiling.blockNum;
    bool isLastBlock = (blockIdx == blockNum - 1);

    int64_t loopNum = isLastBlock ? tiling.ubLoopOfTailBlock : tiling.ubLoopOfFormerBlock;
    int64_t tailNum = isLastBlock ? tiling.ubTailOfTailBlock : tiling.ubTailOfFormerBlock;

    int64_t coreGmOffset = blockIdx * tiling.blockFormer;

    for (int64_t i = 0; i < loopNum; i++) {
        int64_t curLen = (i == loopNum - 1) ? tailNum : tiling.ubFormer;
        int64_t gmOffset = coreGmOffset + i * tiling.ubFormer;

        // CPU 上执行 Add 计算 (float32 直接加法)
        for (int64_t j = 0; j < curLen; j++) {
            outputGm[gmOffset + j] = input1Gm[gmOffset + j] + input2Gm[gmOffset + j];
        }
    }
}

int main()
{
    printf("========================================\n");
    printf("CPU Mock 验证 - probe_fp32_large\n");
    printf("Shape: [100000] float32, 24核\n");
    printf("blockFormer=4608, ubFormer=15680, ubLoop=1\n");
    printf("========================================\n");

    // ============ 穿刺参数设置（与 kernel 端一致） ============
    int64_t totalLength = 100000;
    int32_t coreNum = 24;
    int64_t blockFormer = 4608;
    int64_t blockNum = (totalLength + blockFormer - 1) / blockFormer;
    int64_t ubFormer = 15680;
    int64_t ubLoopOfFormerBlock = (blockFormer + ubFormer - 1) / ubFormer;
    int64_t ubTailOfFormerBlock = blockFormer - (ubLoopOfFormerBlock - 1) * ubFormer;
    int64_t blockTail = totalLength - (blockNum - 1) * blockFormer;
    int64_t ubLoopOfTailBlock = (blockTail + ubFormer - 1) / ubFormer;
    int64_t ubTailOfTailBlock = blockTail - (ubLoopOfTailBlock - 1) * ubFormer;

    printf("\nTiling 参数:\n");
    printf("  totalLength:           %ld\n", totalLength);
    printf("  coreNum:               %d\n", coreNum);
    printf("  blockFormer:           %ld\n", blockFormer);
    printf("  blockNum:              %ld\n", blockNum);
    printf("  ubFormer:              %ld\n", ubFormer);
    printf("  ubLoopOfFormerBlock:   %ld\n", ubLoopOfFormerBlock);
    printf("  ubTailOfFormerBlock:   %ld\n", ubTailOfFormerBlock);
    printf("  blockTail:             %ld\n", blockTail);
    printf("  ubLoopOfTailBlock:     %ld\n", ubLoopOfTailBlock);
    printf("  ubTailOfTailBlock:     %ld\n", ubTailOfTailBlock);

    // 验证参数正确性
    printf("\n参数验证:\n");
    printf("  blockNum:              %ld (预期: 22)\n", blockNum);
    printf("  ubLoopOfFormerBlock:   %ld (预期: 1)\n", ubLoopOfFormerBlock);
    printf("  ubTailOfFormerBlock:   %ld (预期: 4608)\n", ubTailOfFormerBlock);
    printf("  ubLoopOfTailBlock:     %ld (预期: 1)\n", ubLoopOfTailBlock);
    printf("  ubTailOfTailBlock:     %ld (预期: 3232)\n", ubTailOfTailBlock);

    // 验证总覆盖
    int64_t totalCovered = (blockNum - 1) * blockFormer + blockTail;
    printf("  totalCovered:          %ld (预期: %ld, %s)\n",
           totalCovered, totalLength,
           totalCovered == totalLength ? "一致 ✅" : "不一致 ❌");

    // ============ 内存分配 ============
    size_t byteSize = totalLength * sizeof(float);
    std::vector<float> input1(totalLength);
    std::vector<float> input2(totalLength);
    std::vector<float> output(totalLength, 0.0f);

    // ============ 读取输入数据 ============
    printf("\n读取输入数据...\n");
    if (!ReadFile("input/input_x.bin", byteSize, input1.data(), byteSize)) {
        fprintf(stderr, "读取 input_x.bin 失败\n");
        return 1;
    }
    if (!ReadFile("input/input_y.bin", byteSize, input2.data(), byteSize)) {
        fprintf(stderr, "读取 input_y.bin 失败\n");
        return 1;
    }
    printf("  输入数据读取完成\n");

    // ============ 构建 TilingData ============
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

    // ============ 模拟多核执行 ============
    printf("\n模拟 %d 核并行执行...\n", coreNum);
    for (int64_t blockIdx = 0; blockIdx < blockNum; blockIdx++) {
        mockKernelProcess(input1.data(), input2.data(), output.data(), tiling, blockIdx);
    }
    printf("  模拟执行完成\n");

    // ============ 写回输出 ============
    printf("\n写回输出...\n");
    if (!WriteFile("output/output.bin", output.data(), byteSize)) {
        fprintf(stderr, "写入 output.bin 失败\n");
        return 1;
    }
    printf("  output.bin 已生成 (%zu bytes)\n", byteSize);

    // ============ 结果验证 ============
    printf("\n读入 golden 数据...\n");
    std::vector<float> golden(totalLength);
    if (!ReadFile("output/golden.bin", byteSize, golden.data(), byteSize)) {
        fprintf(stderr, "读取 golden.bin 失败\n");
        return 1;
    }

    printf("\n精度验证 (atol=1e-4, rtol=1e-4):\n");
    int64_t mismatchCount = 0;
    double maxDiff = 0.0;
    double sumDiff = 0.0;

    for (int64_t i = 0; i < totalLength; i++) {
        double diff = std::abs(static_cast<double>(output[i]) - static_cast<double>(golden[i]));
        double relDiff = (std::abs(static_cast<double>(golden[i])) > 1e-10)
                         ? diff / std::abs(static_cast<double>(golden[i]))
                         : diff;

        maxDiff = std::max(maxDiff, diff);
        sumDiff += diff;

        if (diff > 1e-4 && relDiff > 1e-4) {
            if (mismatchCount < 10) {
                printf("  MISMATCH [%ld]: output=%f, golden=%f, diff=%e\n",
                       i, output[i], golden[i], diff);
            }
            mismatchCount++;
        }
    }

    double meanDiff = sumDiff / totalLength;
    printf("  Max diff:  %e\n", maxDiff);
    printf("  Mean diff: %e\n", meanDiff);

    if (mismatchCount == 0) {
        printf("\n✅ CPU Mock 验证通过! 全部 %ld 个元素与 golden 一致\n", totalLength);
        printf("   结果: 算法逻辑正确，fp32 Tiling 参数有效\n");
        return 0;
    } else {
        printf("\n❌ CPU Mock 验证失败! %ld / %ld 个元素不匹配\n",
               mismatchCount, totalLength);
        return 1;
    }
}
