/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

// Tiling 常量和结构体 - kernel 和 host 共用
// 此文件只含纯 C/C++ 语法，不含 __aicore__、__gm__ 等 ASC 关键字

#pragma once

#include <cstdint>

// UB 容量常量（A2/A3架构）
constexpr int64_t UB_SIZE = 192 * 1024;  // 192KB
constexpr int64_t ALIGN_256 = 256;       // UB 对齐字节数
constexpr int64_t ALIGN_32 = 32;         // DataCopy 对齐字节数
constexpr int64_t ELEM_ALIGN_FACTOR = 512;  // block 对齐元素数
constexpr int64_t MIN_TILING_BITS = 32768;  // 4KB, 单位 bits

// Tiling 数据结构 - 向核函数传递的运行时参数
struct AbsTilingData {
    int64_t dim0;                   // 元素总数量
    int32_t coreNum;                // 实际核数
    int64_t blockFormer;            // 每个核的基础数据量
    int64_t blockNum;               // block 数量
    int64_t ubFormer;               // UB 基础大小
    int64_t ubLoopOfFormerBlock;    // 首块的 UB 循环次数
    int64_t ubTailOfFormerBlock;    // 首块的尾部大小
    int64_t ubLoopOfTailBlock;      // 尾块的 UB 循环次数
    int64_t ubTailOfTailBlock;      // 尾块的尾部大小
};