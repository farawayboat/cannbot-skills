/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file add_custom_tiling_data.h
 * \brief TilingData 结构体定义
 */

#ifndef ADD_CUSTOM_TILING_DATA_H
#define ADD_CUSTOM_TILING_DATA_H

#include <cstdint>

constexpr int64_t BROADCAST_DIMS_MAX = 8;
constexpr int64_t UB_POOL_SIZE = 184 * 1024;  // DAV_2201 (Ascend910B) UB pool size in bytes

struct AddCustomTilingData {
    // === 通用字段 ===
    int64_t totalLength;          // 总元素数（广播后）
    int32_t coreNum;              // 实际使用核数

    // === Elewise 字段（TK_ELEWISE） ===
    int64_t blockFormer;          // 每核基础元素数（512对齐）
    int64_t blockNum;             // block 数量
    int64_t ubFormer;             // UB 基础元素数（256B对齐）
    int64_t ubLoopOfFormerBlock;  // 首块 UB 循环次数
    int64_t ubTailOfFormerBlock;  // 首块 UB 尾部大小
    int64_t ubLoopOfTailBlock;    // 尾块 UB 循环次数
    int64_t ubTailOfTailBlock;    // 尾块 UB 尾部大小

    // === Broadcast 字段（TK_BROADCAST） ===
    int64_t shapeLen;             // 合轴后维度数
    int64_t outputDims[BROADCAST_DIMS_MAX];        // 合轴后输出各维大小
    int64_t input0Strides[BROADCAST_DIMS_MAX];     // input1 各轴 stride（广播轴 stride=0）
    int64_t input1Strides[BROADCAST_DIMS_MAX];     // input2 各轴 stride（广播轴 stride=0）
    int64_t outputStrides[BROADCAST_DIMS_MAX];     // output 各轴 stride
    int64_t ubSplitAxis;          // UB 切分轴
    int64_t ubFormerBrc;          // Broadcast 单次 UB 块大小
    int64_t ubOuter;              // ubSplitAxis 轴外层循环数
    int64_t ubTailBrc;            // 最后一块大小
    int64_t dimProductBeforeUbInner; // ubSplitAxis 以内轴乘积
};

#endif // ADD_CUSTOM_TILING_DATA_H
