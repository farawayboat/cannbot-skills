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
 * \file blaze_matmul_example_def.cpp
 * \brief BlazeMatmulExample 算子定义，声明输入输出和算子配置
 */
#include "register/op_def_registry.h"

namespace ops {
class BlazeMatmulExample : public OpDef {
public:
    explicit BlazeMatmulExample(const char* name) : OpDef(name)
    {
        this->Input("x1")                                       // 输入 x1 定义
            .ParamType(REQUIRED)                                // 必选输入
            .DataType({ge::DT_BF16, ge::DT_FLOAT16})           // 支持数据类型
            .Format({ge::FORMAT_ND, ge::FORMAT_ND})            // 支持format格式
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND})
            .AutoContiguous();                                  // 内存自动连续化
        this->Input("x2")                                       // 输入 x2 定义
            .ParamType(REQUIRED)
            .DataType({ge::DT_BF16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND})
            .AutoContiguous();
        this->Output("y")                                       // 输出 y 定义
            .ParamType(REQUIRED)
            .DataType({ge::DT_BF16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND})
            .AutoContiguous();

        // 属性: transpose_a (bool, default=false)
        this->Attr("transpose_a")
            .AttrType(REQUIRED)
            .Bool(false);

        // 属性: transpose_b (bool, default=true)
        // DNExtLayoutPtn(transB=true) 时，L2 层需将 x2 转置适配列主序格式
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
    }
};
OP_ADD(BlazeMatmulExample); // 添加算子信息库
} // namespace ops