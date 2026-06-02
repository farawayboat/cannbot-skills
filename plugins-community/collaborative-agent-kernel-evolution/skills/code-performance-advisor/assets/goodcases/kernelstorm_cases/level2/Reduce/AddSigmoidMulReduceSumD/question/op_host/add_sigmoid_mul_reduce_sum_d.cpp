/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

namespace optiling {
static ge::graphStatus TilingFunc(gert::TilingContext* context) {
    context->SetBlockDim(platform_ascendc::PlatformAscendCManager::GetInstance()->GetCoreNumAiv());
    return ge::GRAPH_SUCCESS;
}
}

namespace ops
{
    class AddSigmoidMulReduceSumD : public OpDef
    {
    public:
        explicit AddSigmoidMulReduceSumD(const char *name) : OpDef(name)
        {
            this->Input("add_0_input0")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
                .Format({ge::FORMAT_FRACTAL_NZ, ge::FORMAT_NHWC, ge::FORMAT_ND})
                .UnknownShapeFormat({ge::FORMAT_FRACTAL_NZ, ge::FORMAT_NHWC, ge::FORMAT_ND});
            this->Input("add_0_input1")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
                .Format({ge::FORMAT_NHWC, ge::FORMAT_NHWC, ge::FORMAT_ND})
                .UnknownShapeFormat({ge::FORMAT_NHWC, ge::FORMAT_NHWC, ge::FORMAT_ND});
            this->Input("mul_0_input1")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
                .Format({ge::FORMAT_NHWC, ge::FORMAT_NHWC, ge::FORMAT_ND})
                .UnknownShapeFormat({ge::FORMAT_NHWC, ge::FORMAT_NHWC, ge::FORMAT_ND});
            this->Input("mult_1_input1")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
                .Format({ge::FORMAT_NHWC, ge::FORMAT_NHWC, ge::FORMAT_ND})
                .UnknownShapeFormat({ge::FORMAT_NHWC, ge::FORMAT_NHWC, ge::FORMAT_ND});
            this->Input("mult_2_input1")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
                .Format({ge::FORMAT_FRACTAL_NZ, ge::FORMAT_NHWC, ge::FORMAT_ND})
                .UnknownShapeFormat({ge::FORMAT_FRACTAL_NZ, ge::FORMAT_NHWC, ge::FORMAT_ND});
            this->Output("out")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
                .Format({ge::FORMAT_FRACTAL_NZ, ge::FORMAT_NHWC, ge::FORMAT_ND})
                .UnknownShapeFormat({ge::FORMAT_FRACTAL_NZ, ge::FORMAT_NHWC, ge::FORMAT_ND});

            this->AICore().SetTiling(optiling::TilingFunc);
            this->AICore().AddConfig("ascend910b");
            this->AICore().AddConfig("ascend910_93");
        }
    };

    OP_ADD(AddSigmoidMulReduceSumD);
}