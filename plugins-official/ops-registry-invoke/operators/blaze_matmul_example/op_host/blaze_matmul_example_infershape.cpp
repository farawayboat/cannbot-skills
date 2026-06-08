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
 * \file blaze_matmul_example_infershape.cpp
 * \brief BlazeMatmulExample 算子形状推导实现
 *
 * 输入 A: (..., M, K), 输入 B: (..., K, N)
 * 输出 Y: (..., M, N)
 */

#include "register/op_impl_registry.h"
#include "exe_graph/runtime/infer_shape_context.h"
#include "op_common/log/log.h"

using namespace ge;

namespace ops {

static ge::graphStatus InferShape4BlazeMatmulExample(gert::InferShapeContext* context)
{
    const gert::Shape* x1Shape = context->GetInputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, x1Shape);
    const gert::Shape* x2Shape = context->GetInputShape(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, x2Shape);

    gert::Shape* yShape = context->GetOutputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, yShape);

    int64_t x1DimNum = x1Shape->GetDimNum();
    int64_t x2DimNum = x2Shape->GetDimNum();

    // rank 约束: ∈ [2, 8]
    OP_CHECK_IF(x1DimNum < 2 || x1DimNum > 8,
        OP_LOGE(context, "x1 rank must be [2, 8], got %ld", x1DimNum),
        return ge::GRAPH_FAILED);
    OP_CHECK_IF(x2DimNum < 2 || x2DimNum > 8,
        OP_LOGE(context, "x2 rank must be [2, 8], got %ld", x2DimNum),
        return ge::GRAPH_FAILED);

    // K 维必须匹配: x1.shape[-1] == x2.shape[-2]
    int64_t x1K = x1Shape->GetDim(x1DimNum - 1);
    int64_t x2K = x2Shape->GetDim(x2DimNum - 2);
    OP_CHECK_IF(x1K != x2K,
        OP_LOGE(context, "K mismatch. x1K=%ld, x2K=%ld", x1K, x2K),
        return ge::GRAPH_FAILED);

    // BLOCK_CUBE=16 对齐: M >= 16, N >= 16
    int64_t M = x1Shape->GetDim(x1DimNum - 2);
    int64_t N = x2Shape->GetDim(x2DimNum - 1);
    OP_CHECK_IF(M < 16 || N < 16,
        OP_LOGE(context, "M/N must >= 16. M=%ld, N=%ld", M, N),
        return ge::GRAPH_FAILED);

    // 输出 shape:
    // 2D: y = (M, N)
    // 3D+: y = (B, M, N), batch 维不支持广播
    if (x1DimNum == 2 && x2DimNum == 2) {
        yShape->SetDimNum(2);
        yShape->SetDim(0, M);
        yShape->SetDim(1, N);
    } else {
        int64_t x1Batch = x1Shape->GetDim(0);
        int64_t x2Batch = x2Shape->GetDim(0);
        OP_CHECK_IF(x1Batch != x2Batch,
            OP_LOGE(context, "batch mismatch. x1=%ld, x2=%ld", x1Batch, x2Batch),
            return ge::GRAPH_FAILED);
        yShape->SetDimNum(3);
        yShape->SetDim(0, x1Batch);
        yShape->SetDim(1, M);
        yShape->SetDim(2, N);
    }

    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(BlazeMatmulExample).InferShape(InferShape4BlazeMatmulExample);

} // namespace ops