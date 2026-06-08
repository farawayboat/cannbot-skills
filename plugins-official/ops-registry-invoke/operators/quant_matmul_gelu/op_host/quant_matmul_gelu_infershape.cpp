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
 * \file quant_matmul_gelu_infershape.cpp
 * \brief quant_matmul_gelu 算子形状推导与数据类型推导实现
 *
 * 输入 x1: (M, K) int8, x2: (N, K) int8 (转置语义), scale: (N) bf16, pertoken_scale: (M) fp32
 * 输出 y: (M, N) bf16
 * 仅支持 2D GEMM（无 batch）。K 维匹配: x1[-1] == x2[-1]。
 */

#include "register/op_impl_registry.h"
#include "exe_graph/runtime/infer_shape_context.h"
#include "op_common/log/log.h"

using namespace ge;

namespace ops {

static ge::graphStatus InferShape4QuantMatmulGelu(gert::InferShapeContext* context)
{
    const gert::Shape* x1Shape = context->GetInputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, x1Shape);
    const gert::Shape* x2Shape = context->GetInputShape(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, x2Shape);

    gert::Shape* yShape = context->GetOutputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, yShape);

    int64_t x1DimNum = x1Shape->GetDimNum();
    int64_t x2DimNum = x2Shape->GetDimNum();

    OP_CHECK_IF(x1DimNum != 2,
        OP_LOGE(context, "quant_matmul_gelu: x1 must be 2D (M,K), got rank %ld", x1DimNum),
        return ge::GRAPH_FAILED);
    OP_CHECK_IF(x2DimNum != 2,
        OP_LOGE(context, "quant_matmul_gelu: x2 must be 2D (N,K), got rank %ld", x2DimNum),
        return ge::GRAPH_FAILED);

    // x2 为 (N, K) 转置语义：K = x2[-1]，N = x2[-2]
    int64_t x1K = x1Shape->GetDim(x1DimNum - 1);
    int64_t x2K = x2Shape->GetDim(x2DimNum - 1);
    OP_CHECK_IF(x1K != x2K,
        OP_LOGE(context, "quant_matmul_gelu: K dimension mismatch. x1.K=%ld, x2.K=%ld", x1K, x2K),
        return ge::GRAPH_FAILED);

    int64_t M = x1Shape->GetDim(x1DimNum - 2);
    int64_t N = x2Shape->GetDim(x2DimNum - 2);
    OP_CHECK_IF(M < 16 || N < 16,
        OP_LOGE(context, "quant_matmul_gelu: M and N must >= 16 (BLOCK_CUBE alignment). M=%ld, N=%ld", M, N),
        return ge::GRAPH_FAILED);

    yShape->SetDimNum(2);
    yShape->SetDim(0, M);
    yShape->SetDim(1, N);

    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus InferDataType4QuantMatmulGelu(gert::InferDataTypeContext* context)
{
    // 输出 y 固定为 bfloat16
    context->SetOutputDataType(0, ge::DT_BF16);
    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(QuantMatmulGelu)
    .InferShape(InferShape4QuantMatmulGelu)
    .InferDataType(InferDataType4QuantMatmulGelu);

} // namespace ops
