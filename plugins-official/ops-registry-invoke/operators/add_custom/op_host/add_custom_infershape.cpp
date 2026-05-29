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
 * \file add_custom_infershape.cpp
 * \brief AddCustom 算子形状推导实现
 *
 * 遵循 numpy broadcast 规则：
 *   output.shape = broadcast(input1.shape, input2.shape)
 *   output.dtype = input1.dtype
 */

#include "register/op_impl_registry.h"
#include "exe_graph/runtime/infer_shape_context.h"
#include "op_common/log/log.h"

namespace ops {

static ge::graphStatus InferShape4AddCustom(gert::InferShapeContext* context)
{
    const gert::Shape* inputShape0 = context->GetInputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputShape0);

    const gert::Shape* inputShape1 = context->GetInputShape(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputShape1);

    gert::Shape* outputShape = context->GetOutputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, outputShape);

    size_t dimNum0 = inputShape0->GetDimNum();
    size_t dimNum1 = inputShape1->GetDimNum();
    size_t maxDim = (dimNum0 > dimNum1) ? dimNum0 : dimNum1;

    // numpy 广播规则：从最后一个维度向前对齐
    // 输出 shape = max(dim[i], dim[j]) 其中 i,j 为对齐的维度
    int64_t outDims[8];
    for (size_t k = 0; k < maxDim; k++) {
        int64_t d0 = (k < maxDim - dimNum0) ? 1 : inputShape0->GetDim(k - (maxDim - dimNum0));
        int64_t d1 = (k < maxDim - dimNum1) ? 1 : inputShape1->GetDim(k - (maxDim - dimNum1));

        if (d0 != d1 && d0 != 1 && d1 != 1) {
            OP_LOGE(context,
                    "Shape mismatch for broadcast: input0 dim[%zu]=%ld, input1 dim[%zu]=%ld",
                    k, d0, k, d1);
            return ge::GRAPH_FAILED;
        }
        outDims[k] = (d0 > d1) ? d0 : d1;
    }

    outputShape->SetDimNum(maxDim);
    for (size_t k = 0; k < maxDim; k++) {
        outputShape->SetDim(k, outDims[k]);
    }

    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(AddCustom).InferShape(InferShape4AddCustom);

} // namespace ops
