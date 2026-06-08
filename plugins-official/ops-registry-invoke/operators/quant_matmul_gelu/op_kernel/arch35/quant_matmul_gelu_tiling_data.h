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
 * \file quant_matmul_gelu_tiling_data.h
 * \brief quant_matmul_gelu 算子 TilingData 结构体定义
 *
 * 字段与 Blaze MatmulTilingData 完全一致，用于 Host/Kernel 双侧。
 * Host 侧通过 memcpy 把 Blaze MatmulTilingData 的公共字段拷入本结构，
 * 因此公共字段布局必须与 Blaze MatmulTilingData 保持一致。
 *
 * 本融合算子为 2D GEMM (无 batch)：A[m,k] int8 × B[n,k] int8^T → int32，
 * 再经 AIV Epilogue 做 perchannel scale(bf16) + pertoken scale(fp32) + gelu → bf16。
 */

#ifndef _QUANT_MATMUL_GELU_TILING_DATA_H_
#define _QUANT_MATMUL_GELU_TILING_DATA_H_

#include "kernel_tiling/kernel_tiling.h"

#pragma pack(push, 8)
struct alignas(8) QuantMatmulGeluTilingData {
    // ---- Blaze MatmulTilingData 公共字段（与 Blaze 结构体布局一致）----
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
    uint8_t l1BufferNum{0};
    uint8_t l0cDB{1};
    uint8_t reserved[6]{0}; // padding 对齐到 8 bytes
};
#pragma pack(pop)

#endif // _QUANT_MATMUL_GELU_TILING_DATA_H_
