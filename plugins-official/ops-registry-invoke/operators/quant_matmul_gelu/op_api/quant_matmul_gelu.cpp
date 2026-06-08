/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/**
 * @file quant_matmul_gelu.cpp
 * @brief ACLNN L0 API 实现 - quant_matmul + gelu 融合算子
 *
 * L0 API 职责: 形状推导、AiCore 支持检查、Kernel 调度。
 *   - 2D GEMM: x1(M,K) int8, x2(N,K) int8 → y(M,N) bf16
 *   - x2 已是 (N,K) 转置语义，直接匹配 kernel DNExt 列主序，无需转置
 */

#include "quant_matmul_gelu.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/shape_utils.h"
#include "opdev/make_op_executor.h"
#include "opdev/platform.h"
#include "opdev/data_type_utils.h"

using namespace op;

namespace l0op {

OP_TYPE_REGISTER(QuantMatmulGelu);

static bool IsAiCoreSupport(const aclTensor* x1, const aclTensor* x2)
{
    auto npuArch = GetCurrentPlatformInfo().GetCurNpuArch();
    OP_CHECK(npuArch == NpuArch::DAV_3510,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "QuantMatmulGelu only supported on DAV_3510 (Ascend950). npuArch=%d.",
            static_cast<int>(npuArch)),
        return false);
    OP_CHECK(x1->GetDataType() == DataType::DT_INT8 && x2->GetDataType() == DataType::DT_INT8,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "QuantMatmulGelu only supports int8 x1/x2. x1_dtype=%d, x2_dtype=%d.",
            static_cast<int>(x1->GetDataType()), static_cast<int>(x2->GetDataType())),
        return false);
    return true;
}

// 输出 shape: (M, N)
// x1=(M,K), x2=(N,K) 转置语义 → M=x1[-2], K=x1[-1], N=x2[-2] (K 与 x2[-1] 匹配)
static bool QuantMatmulGeluInferShape(const op::Shape& x1Shape, const op::Shape& x2Shape, op::Shape& outShape)
{
    int64_t x1DimNum = x1Shape.GetDimNum();
    int64_t x2DimNum = x2Shape.GetDimNum();

    OP_CHECK(x1DimNum == 2 && x2DimNum == 2,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "x1/x2 must be 2D. got x1 rank=%ld, x2 rank=%ld", x1DimNum, x2DimNum),
        return false);

    int64_t x1K = x1Shape.GetDim(x1DimNum - 1);
    int64_t x2K = x2Shape.GetDim(x2DimNum - 1);
    OP_CHECK(x1K == x2K,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "K dimension mismatch. x1K=%ld, x2K=%ld", x1K, x2K),
        return false);

    int64_t M = x1Shape.GetDim(x1DimNum - 2);
    int64_t N = x2Shape.GetDim(x2DimNum - 2);
    OP_CHECK(M >= 16 && N >= 16,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "M/N must >= 16. M=%ld, N=%ld", M, N),
        return false);

    outShape = op::Shape({M, N});
    return true;
}

static const aclTensor* QuantMatmulGeluAiCore(const aclTensor* x1, const aclTensor* x2,
    const aclTensor* scale, const aclTensor* pertokenScale, const aclTensor* bias,
    const aclTensor* out, aclOpExecutor* executor)
{
    L0_DFX(QuantMatmulGeluAiCore, x1, x2, scale, pertokenScale, bias, out);

    auto ret = ADD_TO_LAUNCHER_LIST_AICORE(QuantMatmulGelu,
        OP_INPUT(x1, x2, scale, pertokenScale, bias), OP_OUTPUT(out));
    OP_CHECK(ret == ACLNN_SUCCESS,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "QuantMatmulGeluAiCore ADD_TO_LAUNCHER_LIST_AICORE failed."),
        return nullptr);
    return out;
}

/**
 * @brief L0 API 入口
 */
const aclTensor* QuantMatmulGelu(const aclTensor* x1, const aclTensor* x2,
    const aclTensor* scale, const aclTensor* pertokenScale, const aclTensor* bias,
    aclOpExecutor* executor)
{
    Shape outShape;
    OP_CHECK(QuantMatmulGeluInferShape(x1->GetViewShape(), x2->GetViewShape(), outShape),
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "Infer shape failed."), return nullptr);

    // 输出固定为 bfloat16
    const aclTensor* out = executor->AllocTensor(outShape, DataType::DT_BF16);
    OP_CHECK(out != nullptr,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "AllocTensor failed."), return nullptr);

    OP_CHECK(IsAiCoreSupport(x1, x2),
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "AiCore not supported."), return nullptr);

    return QuantMatmulGeluAiCore(x1, x2, scale, pertokenScale, bias, out, executor);
}

} // namespace l0op
