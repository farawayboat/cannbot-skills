/**
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file new_op_tiling_key.h
 * \brief TilingKey 宏参数模板声明（MC2推荐范式）。所有 kernel dispatch 相关属性（如类型/layout/batch/分组/算法模式等）均应参数化，不建议魔数/死写。
 *        详细官方参数声明/宏用法见：https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/900beta1/opdevg/Ascendcopdevg/atlas_ascendc_10_00025.html
 */

#ifndef NEW_OP_TILING_KEY_H
#define NEW_OP_TILING_KEY_H

#include "ascendc/host_api/tiling/template_argument.h"

// ===== 1. 类型/布局/数值等可复用枚举宏 =====
#define TYPE_FLOAT16  0
#define TYPE_FLOAT32  1
#define LAYOUT_NCHW   0
#define LAYOUT_NHWC   1

// ===== 2. TilingKey 参数声明（与 kernel 行为相关的，均参数化）=====
ASCENDC_TPL_ARGS_DECL(NewOp,
    ASCENDC_TPL_DTYPE_DECL(DTYPE_X, TYPE_FLOAT16, TYPE_FLOAT32),   // 输入X数据类型
    ASCENDC_TPL_DTYPE_DECL(DTYPE_Y, TYPE_FLOAT16, TYPE_FLOAT32),   // 输入Y数据类型
    ASCENDC_TPL_DTYPE_DECL(DTYPE_Z, TYPE_FLOAT16, TYPE_FLOAT32),   // 输出Z数据类型
    ASCENDC_TPL_LAYOUT_DECL(LAYOUT, LAYOUT_NCHW, LAYOUT_NHWC),     // 数据布局
    ASCENDC_TPL_UINT_DECL(BATCH, 5, ASCENDC_TPL_UI_LIST, 1, 8, 16),// 支持 1/8/16 batch
    ASCENDC_TPL_BOOL_DECL(IS_SPLIT, 0, 1)                          // 分块开关
    // ...其它BOOL/ENUM/UINT参数，如算法模式/量化/组等均可加入
);

// ===== 3. 支持特定分支/多组参数选择（如有实际需求）=====
ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DTYPE_SEL(DTYPE_X, TYPE_FLOAT16, TYPE_FLOAT32),
        ASCENDC_TPL_DTYPE_SEL(DTYPE_Y, TYPE_FLOAT16, TYPE_FLOAT32),
        ASCENDC_TPL_DTYPE_SEL(DTYPE_Z, TYPE_FLOAT16, TYPE_FLOAT32),
        ASCENDC_TPL_LAYOUT_SEL(LAYOUT, LAYOUT_NCHW, LAYOUT_NHWC),
        ASCENDC_TPL_UINT_SEL(BATCH, ASCENDC_TPL_UI_LIST, 1, 8, 16),
        ASCENDC_TPL_BOOL_SEL(IS_SPLIT, 0, 1)
    )
    // ...如实际支持更多分组，可继续添加
);

#endif // NEW_OP_TILING_KEY_H
