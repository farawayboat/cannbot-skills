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
 * \file quant_matmul_gelu_def.cpp
 * \brief quant_matmul_gelu 算子定义，声明输入输出和算子配置
 *
 * 4 输入 + 1 输出：
 *   - x1[m, k]            int8     (左矩阵, 不转置)
 *   - x2[n, k]            int8     (右矩阵, 转置语义)
 *   - scale[n]            float32  (perchannel 反量化因子)
 *   - pertoken_scale[m]   float    (pertoken 反量化因子)
 *   - bias[n]             float    (perchannel bias，aclnn 外部接口为 bf16，L2 层 cast 为 float)
 *   - y[m, n]             bfloat16 (out = gelu((x1@x2^T) * scale * pertoken_scale + bias))
 *
 * 仅支持 Ascend950 (DAV_3510) 架构。无属性（转置语义固定）。
 */

#include "register/op_def_registry.h"

namespace ops {
class QuantMatmulGelu : public OpDef {
public:
    explicit QuantMatmulGelu(const char* name) : OpDef(name)
    {
        this->Input("x1")
            .ParamType(REQUIRED)
            .DataType({ge::DT_INT8})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();
        this->Input("x2")
            .ParamType(REQUIRED)
            .DataType({ge::DT_INT8})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();
        this->Input("scale")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();
        this->Input("pertoken_scale")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();
        // bias: aclnn 外部接口为 bfloat16，框架会将自定义 AiCore 算子的 bf16 输入
        //       自动 cast 为 float，故 kernel 侧按 float 注册，L2 层显式 cast。
        this->Input("bias")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_BF16})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();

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
OP_ADD(QuantMatmulGelu);
} // namespace ops
