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
 * \file new_op_def.cpp
 * \brief 算子信息库，定义算子基本信息（输入输出、数据类型、属性、SOC 配置）
 */
#include "register/op_def_registry.h"

namespace ops {
class NewOp : public OpDef
{
public:
    explicit NewOp(const char* name) : OpDef(name)
    {
        // TODO: 定义输入
        this->Input("x1")
            .ParamType(REQUIRED)                                // 必选输入
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})           // 支持的数据类型
            .Format({ge::FORMAT_ND, ge::FORMAT_ND})             // 支持的 format
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND}) // 动态 shape 的 format
            .AutoContiguous();                                  // 内存自动连续化

        // TODO: 定义输出
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND})
            .AutoContiguous();

        // TODO: 定义属性（如有）
        // this->Attr("scale").AttrType(OPTIONAL).Float(1.0f);

        // AICore 配置
        OpAICoreConfig aicoreConfig;
        aicoreConfig.DynamicCompileStaticFlag(true)
            .DynamicFormatFlag(false)
            .DynamicRankSupportFlag(true)
            .DynamicShapeSupportFlag(true)
            .NeedCheckSupportFlag(false)
            .PrecisionReduceFlag(true)
            .ExtendCfgInfo("opFile.value", "new_op");  // 指定 kernel 入口文件名
        this->AICore().AddConfig("ascend910b", aicoreConfig);
        this->AICore().AddConfig("ascend910_93", aicoreConfig);
        this->AICore().AddConfig("ascend950", aicoreConfig);

        // TODO: 通信域配置（如果需要）
        // this->MC2().HcclGroup({"group_ep", "group_tp"});
    }
};
OP_ADD(NewOp);  // 添加算子信息库
} // namespace ops
