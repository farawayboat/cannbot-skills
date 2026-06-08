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
 * \file matmul_bf16_def.cpp
 * \brief matmul_bf16 算子定义，声明输入输出和算子配置
 *
 * 2 输入（x1, x2: bfloat16）+ 1 输出（y: bfloat16）
 * 属性: transpose_a (bool, default=false), transpose_b (bool, default=true)
 * 仅支持 Ascend950 (DAV_3510) 架构
 */

#include "register/op_def_registry.h"

namespace ops {
class MatmulBf16 : public OpDef {
public:
    explicit MatmulBf16(const char* name) : OpDef(name)
    {
        this->Input("x1")
            .ParamType(REQUIRED)
            .DataType({ge::DT_BF16})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();
        this->Input("x2")
            .ParamType(REQUIRED)
            .DataType({ge::DT_BF16})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_BF16})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();

        // 属性: transpose_a (bool, default=false)
        this->Attr("transpose_a")
            .AttrType(REQUIRED)
            .Bool(false);

        // 属性: transpose_b (bool, default=true)
        this->Attr("transpose_b")
            .AttrType(REQUIRED)
            .Bool(true);

        // 仅支持 Ascend950 (DAV_3510)
        OpAICoreConfig aicoreConfig950;
        aicoreConfig950.DynamicCompileStaticFlag(true)
            .DynamicFormatFlag(false)
            .DynamicRankSupportFlag(true)
            .DynamicShapeSupportFlag(true)
            .NeedCheckSupportFlag(false)
            .PrecisionReduceFlag(true);
        this->AICore().AddConfig("ascend950", aicoreConfig950);

        // Kernel 入口文件名由 op_kernel/CMakeLists.txt 中的 KERNEL_FILE 决定
    }
};
OP_ADD(MatmulBf16);
} // namespace ops