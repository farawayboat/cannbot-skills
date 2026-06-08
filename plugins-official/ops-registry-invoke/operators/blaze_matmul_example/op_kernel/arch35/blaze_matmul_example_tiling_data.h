/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file blaze_matmul_example_tiling_data.h
 * \brief TilingData 结构体定义
 *
 * ✅ 必须使用标准 C++ struct 定义 TilingData
 * ❌ 禁止使用废弃的 BEGIN_TILING_DATA_DEF 宏
 *
 * 公共字段与 Blaze MatmulTilingData 布局一致，
 * 扩展字段按算子需求增减（如 bias、fusion 等）。
 *
 * 注意：使用 #pragma pack(push, 8) + alignas(8) 保持与 Blaze 结构体对齐一致。
 */

#ifndef _BLAZE_MATMUL_EXAMPLE_TILING_DATA_H_
#define _BLAZE_MATMUL_EXAMPLE_TILING_DATA_H_

#include "kernel_tiling/kernel_tiling.h"

#pragma pack(push, 8)
struct alignas(8) BlazeMatmulExampleTilingData {
    // ---- Blaze MatmulTilingData 公共字段 ----
    uint32_t m{0};
    uint32_t n{0};
    uint32_t k{0};
    uint32_t mL1{0};
    uint32_t nL1{0};
    uint32_t kL1{0};
    uint32_t baseM{0};
    uint32_t baseN{0};
    uint32_t baseK{0};
    uint32_t mTailCnt{0};
    uint32_t nTailCnt{0};
    uint32_t mBaseTailSplitCnt{1};
    uint32_t nBaseTailSplitCnt{1};
    uint32_t mTailMain{0};
    uint32_t nTailMain{0};
    uint32_t usedCoreNum{0};
    uint8_t  l1BufferNum{0};
    uint8_t  l0cDB{1};
    // ---- 算子扩展字段 ----
    uint8_t  transB{1};      // LayoutB 模式: 1=DNExt(transB=true), 0=NDExt(transB=false)
    uint8_t  hasBias{0};     // 是否有 bias（预留）
    uint8_t  fusedType{0};   // 融合类型（预留: 0=无融合, 1=Gelu, 2=Relu 等）
    uint8_t  reserved[1]{0}; // padding
    uint32_t batch{1};       // batch 维度: 1=2D GEMM, ≥2=3D BMM
};
#pragma pack(pop)

#endif