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
 * \file quant_matmul_gelu_tiling_key.h
 * \brief quant_matmul_gelu 算子 TilingKey 定义（单一 TilingKey 版本）
 *
 * 单一 TilingKey（默认 0）：int8×int8 → int32 matmul + AIV scale/gelu 融合，
 * LayoutB 在 kernel 中硬编码为 DNExtLayoutPtn (列主序 GM)，
 * 与 matmul_bf16 一致，opbuild (Bisheng) 在 DAV_3510 不支持 template/dual SEL。
 */

#ifndef __QUANT_MATMUL_GELU_TILING_KEY_H__
#define __QUANT_MATMUL_GELU_TILING_KEY_H__

// 单一 TilingKey (无 SEL)

#endif // __QUANT_MATMUL_GELU_TILING_KEY_H__
