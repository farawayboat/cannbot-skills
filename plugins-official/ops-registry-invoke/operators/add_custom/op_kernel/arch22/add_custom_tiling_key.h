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
 * \file add_custom_tiling_key.h
 * \brief AddCustom 算子 TilingKey 与模板参数定义
 *
 * 模板参数（迭代三）：
 *   - D_T_X: 输入数据类型（DT_FLOAT16 / DT_FLOAT / DT_BF16），由输入0自动推断
 *   - MODE:  计算模式（0=TK_ELEWISE, 1=TK_BROADCAST），由 tiling 函数设置
 *
 * 模板实例化：3 dtypes × 2 modes = 6 个 kernel 实例
 *   fp16 + ELEWISE | fp32 + ELEWISE | bf16 + ELEWISE
 *   fp16 + BROADCAST | fp32 + BROADCAST | bf16 + BROADCAST
 *
 * bf16 说明：
 *   DAV_2201 上 bfloat16_t 不直接支持 Add/Adds 向量指令。
 *   bf16 模板实例在 Kernel 内部使用 half 类型进行计算（通过 KernelType 映射），
 *   DataCopyPad 复制 16-bit 数据在 bf16 和 half 间兼容。
 *   精度差异在 spec tolerance 范围内（bf16: rtol=1e-2, atol=1e-2）。
 *   注：超过 fp16 数值范围（>65504 或 <6.10e-5）的 bf16 值会溢出/下溢。
 *
 * TilingKey 由 ASCENDC_TPL_SEL_PARAM(context, dtypeU32, mode) 自动配置。
 */

#ifndef ADD_CUSTOM_TILING_KEY_H
#define ADD_CUSTOM_TILING_KEY_H

#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(AddCustom,
    ASCENDC_TPL_DATATYPE_DECL(D_T_X, C_DT_FLOAT16, C_DT_FLOAT, C_DT_BF16, ASCENDC_TPL_INPUT(0)),
    ASCENDC_TPL_UINT_DECL(MODE, 8, ASCENDC_TPL_UI_LIST, 0, 1)
);

// TK_ELEWISE (MODE=0): 纯逐元素加法
// TK_BROADCAST (MODE=1): 广播加法
ASCENDC_TPL_SEL(
    // TK_ELEWISE 实例
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT16),
        ASCENDC_TPL_UINT_SEL(MODE, ASCENDC_TPL_UI_LIST, 0)
    ),
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT),
        ASCENDC_TPL_UINT_SEL(MODE, ASCENDC_TPL_UI_LIST, 0)
    ),
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_BF16),
        ASCENDC_TPL_UINT_SEL(MODE, ASCENDC_TPL_UI_LIST, 0)
    ),
    // TK_BROADCAST 实例
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT16),
        ASCENDC_TPL_UINT_SEL(MODE, ASCENDC_TPL_UI_LIST, 1)
    ),
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT),
        ASCENDC_TPL_UINT_SEL(MODE, ASCENDC_TPL_UI_LIST, 1)
    ),
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_BF16),
        ASCENDC_TPL_UINT_SEL(MODE, ASCENDC_TPL_UI_LIST, 1)
    ),
);

#endif // ADD_CUSTOM_TILING_KEY_H
