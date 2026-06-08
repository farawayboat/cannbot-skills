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
 * \file matmul_bf16_tiling_data.h
 * \brief matmul_bf16 算子 TilingData 结构体定义
 *
 * 字段与 Blaze MatmulTilingData 完全一致（+ transB/batch 扩展），用于 Host/Kernel 双侧。
 * 使用独立 struct 定义（而非 using 别名）以避免跨目录 include 依赖。
 *
 * [迭代三] 新增 batch 字段：
 *   - batch=1: 2D GEMM（默认，与迭代一/二行为一致）
 *   - batch≥2: 3D BMM（Batch MatMul），MatmulKernel 按 batch 维循环处理
 *   - Host 侧从输入 shape 提取 batch 维度并写入 TilingData
 *   - Kernel 侧通过 problemShape.b 传入 MatmulKernel
 *
 * transB 字段仅用于 Host→Kernel 信息传递（调试/日志），不用于 LayoutB 选择。
 * LayoutB 在 kernel 中硬编码为 NDExtLayoutPtn (行主序 GM 数据),
 * NDExt→ZN copy path 产生 ZN 分形， MMAD 语义仍为 transB=true (C=A×B^T)。
 * registry-invoke 路径不支持 transB=false（opbuild 无法处理 template/dual SEL）。
 */

#ifndef _MATMUL_BF16_TILING_DATA_H_
#define _MATMUL_BF16_TILING_DATA_H_

#include "kernel_tiling/kernel_tiling.h"

#pragma pack(push, 8)
struct alignas(8) MatmulBf16TilingData {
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
    // ---- matmul_bf16 扩展字段 ----
    uint8_t transB{1};    // 信息字段: 1=true(DNExt), 0=false(NDExt)
                           // 注意: LayoutB 在 kernel 中硬编码为 DNExtLayoutPtn，
                           // 此字段仅供调试参考，kernel 不依赖此字段选择 LayoutB
    uint8_t reserved[3]{0}; // padding 对齐到 8 bytes (覆盖 Blaze MatmulTilingData 的尾部填充)
    // ---- [迭代三] batch 维度 ----
    uint32_t batch{1};    // batch 维度: 1=2D GEMM, ≥2=3D BMM
                           // Host 侧从输入 shape 提取，Kernel 侧通过 problemShape.b 使用
};
#pragma pack(pop)

#endif // _MATMUL_BF16_TILING_DATA_H_