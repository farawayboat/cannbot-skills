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
 * \file matmul_bf16.h
 * \brief matmul_bf16 算子 Kernel 头文件（arch35 架构）
 *
 * Blaze/tensor_api 纯 AIC 算子不使用传统 AscendC Vector 类模式（Init/Process），
 * 而是通过 MatmulKernel 模板驱动 BlockScheduler + BlockMmad 流水。
 * Kernel 入口使用 NDExtLayoutPtn (行主序) 作为 LayoutB，
 * NDExt→ZN copy path 产生 ZN 分形，MMAD 语义仍为 transB=true (C=A×B^T)。
 * 本文件为空定义，仅用于满足 registry-invoke 构建系统的文件存在要求。
 */

#ifndef MATMUL_BF16_H
#define MATMUL_BF16_H

#endif // MATMUL_BF16_H