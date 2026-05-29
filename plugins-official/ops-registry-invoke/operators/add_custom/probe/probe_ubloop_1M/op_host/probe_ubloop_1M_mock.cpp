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
// CPU Mock 验证 - 模板穿刺 probe_ubloop_1M
// 验证目的: UB分块循环和尾部处理正确性（CPU 模拟）
// 在无 NPU 硬件环境中，通过 CPU 执行相同的 Tiling + Add 算法逻辑验证正确性
//
// 穿刺参数（来自 PLAN.md 穿刺2）:
//   Shape: [1000000] float16
//   核数: 24 (上限)
//   blockFormer: 41984 (512对齐)
//   ubFormer: 31232
//   ubLoop: 2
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

// float16 类型（二进制兼容）
using float16 = uint16_t;

// ============================================================================
// float16 <-> float32 转换工具（IEEE 754）
// ============================================================================

static inline float halfToFloat(float16 h)
{
    // IEEE 754 float16 -> float32
    uint32_t sign = (h >> 15) & 1;
    uint32_t exp = (h >> 10) & 0x1F;
    uint32_t mant = h & 0x3FF;

    if (exp == 0) {
        if (mant == 0) {
            // 零
            uint32_t f = sign << 31;
            float result;
            memcpy(&result, &f, sizeof(float));
            return result;
        }
        // 次规格数 -> 规格化
        exp = 127 - 14;
        while ((mant & 0x400) == 0) {
            mant <<= 1;
            exp--;
        }
        mant &= 0x3FF;
        uint32_t f = (sign << 31) | (exp << 23) | (mant << 13);
        float result;
        memcpy(&result, &f, sizeof(float));
        return result;
    } else if (exp == 31) {
        // Inf / NaN
        uint32_t f = (sign << 31) | (0xFF << 23) | (mant << 13);
        float result;
        memcpy(&result, &f, sizeof(float));
        return result;
    }

    // 规格化数
    uint32_t f = (sign << 31) | ((exp + 127 - 15) << 23) | (mant << 13);
    float result;
    memcpy(&result, &f, sizeof(float));
    return result;
}

static inline float16 floatToHalf(float f)
{
    uint32_t fi;
    memcpy(&fi, &f, sizeof(float));

    uint32_t sign = (fi >> 31) & 1;
    int32_t exp = ((fi >> 23) & 0xFF) - 127 + 15;
    uint32_t mant = (fi >> 13) & 0x3FF;
    uint32_t mant_low = fi & 0x1FFF;
    uint32_t sticky = (fi & 0x1FFF) != 0 ? 1 : 0;

    if (exp >= 31) {
        if (exp > 31 || ((fi & 0x7FFFFFFF) == 0x7F800000)) {
            return (sign << 15) | (0x1F << 10);
        }
        if (mant == 0 && mant_low == 0) {
            return (sign << 15) | (0x1F << 10) | 0x200;
        }
        return (sign << 15) | (0x1F << 10) | (mant != 0 ? mant : 1);
    }

    if (exp <= 0) {
        if (exp < -10) {
            return sign << 15;
        }
        mant = ((mant | 0x400) >> (1 - exp)) | (sticky | (mant_low != 0 ? 1 : 0));
        exp = 0;
    }

    // 舍入 (round-to-nearest-even)
    uint32_t roundBit = (fi >> 12) & 1;
    uint32_t stickyBit = (fi & 0xFFF) != 0 ? 1 : 0;
    uint32_t lsb = mant & 1;

    if (roundBit && (stickyBit || lsb)) {
        mant++;
        if (mant >= 0x400) {
            mant = 0;
            exp++;
        }
    } else if (roundBit && lsb) {
        mant++;
        if (mant >= 0x400) {
            mant = 0;
            exp++;
        }
    }

    if (exp >= 31) {
        return (sign << 15) | (0x1F << 10);
    }

    return (sign << 15) | (static_cast<uint32_t>(exp) << 10) | mant;
}

// ============================================================================
// CPU Mock: 模拟 Kernel 的 Tiling + Add 逻辑
// 与 op_kernel/probe_ubloop_1M_kernel.asc 中的 KernelAddElewise 逻辑一致
// ============================================================================
void mockKernelProcess(const float16* input1Gm, const float16* input2Gm,
                       float16* outputGm, const AddCustomTilingData& tiling,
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

        // CPU 上执行 Add 计算
        for (int64_t j = 0; j < curLen; j++) {
            // float16 加法: 转 float32 计算再截断回 float16
            float a = halfToFloat(input1Gm[gmOffset + j]);
            float b = halfToFloat(input2Gm[gmOffset + j]);
            float c = a + b;
            outputGm[gmOffset + j] = floatToHalf(c);
        }
    }
}

int main()
{
    printf("========================================\n");
    printf("CPU Mock 验证 - probe_ubloop_1M\n");
    printf("Shape: [1000000] float16, 24核\n");
    printf("blockFormer=41984, ubFormer=31232, ubLoop=2\n");
    printf("========================================\n");

    // ============ 穿刺参数设置（与 kernel 端一致） ============
    int64_t totalLength = 1000000;
    int32_t coreNum = 24;
    int64_t blockFormer = 41984;
    int64_t blockNum = (totalLength + blockFormer - 1) / blockFormer;
    int64_t ubFormer = 31232;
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

    // 验证参数与 PLAN.md 一致
    printf("\n参数验证:\n");
    printf("  blockNum == coreNum:   %s (blockNum=%ld, coreNum=%d)\n",
           blockNum == coreNum ? "YES" : "NO", blockNum, coreNum);
    printf("  ubLoopOfFormerBlock:   %ld (预期: 2)\n", ubLoopOfFormerBlock);
    printf("  ubTailOfFormerBlock:   %ld (预期: 10752)\n", ubTailOfFormerBlock);
    printf("  ubLoopOfTailBlock:     %ld (预期: 2)\n", ubLoopOfTailBlock);
    printf("  ubTailOfTailBlock:     %ld (预期: 3136)\n", ubTailOfTailBlock);

    // ============ 内存分配 ============
    size_t byteSize = totalLength * sizeof(float16);
    std::vector<float16> input1(totalLength);
    std::vector<float16> input2(totalLength);
    std::vector<float16> output(totalLength, 0);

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
    std::vector<float16> golden(totalLength);
    if (!ReadFile("output/golden.bin", byteSize, golden.data(), byteSize)) {
        fprintf(stderr, "读取 golden.bin 失败\n");
        return 1;
    }

    printf("\n精度验证 (atol=1e-3, rtol=1e-3):\n");
    int64_t mismatchCount = 0;
    double maxDiff = 0.0;
    double sumDiff = 0.0;

    for (int64_t i = 0; i < totalLength; i++) {
        float a = halfToFloat(output[i]);
        float b = halfToFloat(golden[i]);

        double diff = std::abs(static_cast<double>(a) - static_cast<double>(b));
        double relDiff = (std::abs(static_cast<double>(b)) > 1e-10)
                         ? diff / std::abs(static_cast<double>(b))
                         : diff;

        maxDiff = std::max(maxDiff, diff);
        sumDiff += diff;

        if (diff > 1e-3 && relDiff > 1e-3) {
            if (mismatchCount < 10) {
                printf("  MISMATCH [%ld]: output=%f, golden=%f, diff=%e\n",
                       i, a, b, diff);
            }
            mismatchCount++;
        }
    }

    double meanDiff = sumDiff / totalLength;
    printf("  Max diff:  %e\n", maxDiff);
    printf("  Mean diff: %e\n", meanDiff);

    if (mismatchCount == 0) {
        printf("\n✅ CPU Mock 验证通过! 全部 %ld 个元素与 golden 一致\n", totalLength);
        printf("   结果: 算法逻辑正确，Tiling 参数有效\n");
        return 0;
    } else {
        printf("\n❌ CPU Mock 验证失败! %ld / %ld 个元素不匹配\n",
               mismatchCount, totalLength);
        return 1;
    }
}
