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
 * \file matmul_bf16_tiling_key.h
 * \brief matmul_bf16 算子 TilingKey 定义（单一 TilingKey 版本）
 *
 * [修复 v3] 回退到单一 TilingKey（迭代一方案），因为:
 *   - opbuild (Bisheng v220) 在 DAV_3510 上无法处理 template kernel 函数
 *   - dual SEL + `#if TILING_KEY` 编译期分支也不兼容
 *   - 当前仅支持 transB=true 单一路径
 *
 * 本文件为空定义（无 SEL 条目），TilingKey 默认为 0。
 * Blaze/tensor_api 纯 Cube 算子不依赖多 TilingKey 实例化，
 * LayoutB 在 kernel 中硬编码为 NDExtLayoutPtn (行主序 GM, ZN L1, transB=true MMAD语义)。
 */

#ifndef __MATMUL_BF16_TILING_KEY_H__
#define __MATMUL_BF16_TILING_KEY_H__

// 单一 TilingKey (无 SEL): Blaze/tensor_api 纯 Cube 算子，LayoutB 硬编码 DNExtLayoutPtn

#endif // __MATMUL_BF16_TILING_KEY_H__