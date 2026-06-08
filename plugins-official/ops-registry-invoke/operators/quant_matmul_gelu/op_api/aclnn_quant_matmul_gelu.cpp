/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/**
 * @file aclnn_quant_matmul_gelu.cpp
 * @brief ACLNN L2 API 实现 - quant_matmul + gelu 融合算子
 *
 * out = gelu( (x1 @ x2^T) * scale[n] * pertoken_scale[m] + bias[n] )
 *   - x1[m, k]            int8
 *   - x2[n, k]            int8     (转置语义，物理 (N,K) 行主序 = (K,N) 列主序，直接匹配 DNExt)
 *   - scale[n]            float32  (perchannel)
 *   - pertoken_scale[m]   float    (pertoken)
 *   - bias[n]             bfloat16 (perchannel bias，L2 层 cast 为 float 后下发)
 *   - out[m, n]           bfloat16
 *
 * L2 API 职责: 参数检查、Contiguous 处理、bias bf16→float cast。x2 已转置，无需额外 Transpose。
 * L0 API 职责: 形状推导、Kernel 调度。
 */

#include "aclnn_quant_matmul_gelu.h"
#include "quant_matmul_gelu.h"
#include "aclnn_kernels/contiguous.h"
#include "aclnn_kernels/cast.h"
#include "aclnn_kernels/common/op_error_check.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/common_types.h"
#include "opdev/data_type_utils.h"
#include "opdev/make_op_executor.h"

using namespace op;

#define ACLNN_MAX_SHAPE_RANK 2

static bool CheckNotNull(const aclTensor* x1, const aclTensor* x2, const aclTensor* scale,
    const aclTensor* pertokenScale, const aclTensor* bias, const aclTensor* out)
{
    OP_CHECK_NULL(x1, return false);
    OP_CHECK_NULL(x2, return false);
    OP_CHECK_NULL(scale, return false);
    OP_CHECK_NULL(pertokenScale, return false);
    OP_CHECK_NULL(bias, return false);
    OP_CHECK_NULL(out, return false);
    return true;
}

static bool CheckDtypeValid(const aclTensor* x1, const aclTensor* x2, const aclTensor* scale,
    const aclTensor* pertokenScale, const aclTensor* bias, const aclTensor* out)
{
    OP_CHECK(x1->GetDataType() == DataType::DT_INT8 && x2->GetDataType() == DataType::DT_INT8,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "x1/x2 must be int8. x1_dtype=%d, x2_dtype=%d.",
            static_cast<int>(x1->GetDataType()), static_cast<int>(x2->GetDataType())),
        return false);
    OP_CHECK(scale->GetDataType() == DataType::DT_FLOAT,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "scale must be float32. got %d.",
            static_cast<int>(scale->GetDataType())),
        return false);
    OP_CHECK(pertokenScale->GetDataType() == DataType::DT_FLOAT,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "pertoken_scale must be float. got %d.",
            static_cast<int>(pertokenScale->GetDataType())),
        return false);
    OP_CHECK(bias->GetDataType() == DataType::DT_BF16,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "bias must be bfloat16. got %d.",
            static_cast<int>(bias->GetDataType())),
        return false);
    OP_CHECK(out->GetDataType() == DataType::DT_BF16,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "out must be bfloat16. got %d.",
            static_cast<int>(out->GetDataType())),
        return false);
    return true;
}

static bool CheckShape(const aclTensor* x1, const aclTensor* x2, const aclTensor* scale,
    const aclTensor* pertokenScale, const aclTensor* bias, const aclTensor* out)
{
    OP_CHECK_MAX_DIM(x1, ACLNN_MAX_SHAPE_RANK, return false);
    OP_CHECK_MAX_DIM(x2, ACLNN_MAX_SHAPE_RANK, return false);

    auto x1Shape = x1->GetViewShape();
    auto x2Shape = x2->GetViewShape();

    OP_CHECK(x1Shape.GetDimNum() == 2 && x2Shape.GetDimNum() == 2,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "x1/x2 must be 2D."),
        return false);

    int64_t M = x1Shape.GetDim(0);
    int64_t K = x1Shape.GetDim(1);
    int64_t N = x2Shape.GetDim(0);
    int64_t x2K = x2Shape.GetDim(1);

    OP_CHECK(K == x2K,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "K dimension mismatch: x1K=%ld, x2K=%ld", K, x2K),
        return false);
    OP_CHECK(M >= 16 && N >= 16,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "M/N must >= 16: M=%ld, N=%ld", M, N),
        return false);

    // scale shape (N), pertoken_scale shape (M)
    auto scaleShape = scale->GetViewShape();
    auto ptShape = pertokenScale->GetViewShape();
    int64_t scaleNumel = 1;
    for (size_t i = 0; i < scaleShape.GetDimNum(); ++i) { scaleNumel *= scaleShape.GetDim(i); }
    int64_t ptNumel = 1;
    for (size_t i = 0; i < ptShape.GetDimNum(); ++i) { ptNumel *= ptShape.GetDim(i); }
    OP_CHECK(scaleNumel == N,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "scale numel(%ld) must equal N(%ld)", scaleNumel, N),
        return false);
    OP_CHECK(ptNumel == M,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "pertoken_scale numel(%ld) must equal M(%ld)", ptNumel, M),
        return false);

    auto biasShape = bias->GetViewShape();
    int64_t biasNumel = 1;
    for (size_t i = 0; i < biasShape.GetDimNum(); ++i) { biasNumel *= biasShape.GetDim(i); }
    OP_CHECK(biasNumel == N,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "bias numel(%ld) must equal N(%ld)", biasNumel, N),
        return false);

    auto outShape = out->GetViewShape();
    OP_CHECK(outShape.GetDimNum() == 2 && outShape.GetDim(0) == M && outShape.GetDim(1) == N,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "out shape must be (M,N)=(%ld,%ld)", M, N),
        return false);
    return true;
}

static aclnnStatus CheckParams(const aclTensor* x1, const aclTensor* x2, const aclTensor* scale,
    const aclTensor* pertokenScale, const aclTensor* bias, const aclTensor* out)
{
    CHECK_COND(CheckNotNull(x1, x2, scale, pertokenScale, bias, out), ACLNN_ERR_PARAM_NULLPTR,
        "CheckNotNull failed");
    CHECK_COND(CheckDtypeValid(x1, x2, scale, pertokenScale, bias, out), ACLNN_ERR_PARAM_INVALID,
        "CheckDtypeValid failed");
    CHECK_COND(CheckShape(x1, x2, scale, pertokenScale, bias, out), ACLNN_ERR_PARAM_INVALID,
        "CheckShape failed");
    return ACLNN_SUCCESS;
}

/**
 * @brief 第一段接口：计算 workspace 大小
 */
extern "C" aclnnStatus aclnnQuantMatmulGeluGetWorkspaceSize(
    const aclTensor* x1,
    const aclTensor* x2,
    const aclTensor* scale,
    const aclTensor* pertokenScale,
    const aclTensor* bias,
    const aclTensor* out,
    uint64_t* workspaceSize,
    aclOpExecutor** executor)
{
    L2_DFX_PHASE_1(aclnnQuantMatmulGelu, DFX_IN(x1, x2, scale, pertokenScale, bias), DFX_OUT(out));

    auto uniqueExecutor = CREATE_EXECUTOR();
    CHECK_RET(uniqueExecutor.get() != nullptr, ACLNN_ERR_INNER_CREATE_EXECUTOR);

    auto ret = CheckParams(x1, x2, scale, pertokenScale, bias, out);
    CHECK_RET(ret == ACLNN_SUCCESS, ret);

    auto x1Contiguous = l0op::Contiguous(x1, uniqueExecutor.get());
    CHECK_RET(x1Contiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);
    auto x2Contiguous = l0op::Contiguous(x2, uniqueExecutor.get());
    CHECK_RET(x2Contiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);
    auto scaleContiguous = l0op::Contiguous(scale, uniqueExecutor.get());
    CHECK_RET(scaleContiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);
    auto pertokenContiguous = l0op::Contiguous(pertokenScale, uniqueExecutor.get());
    CHECK_RET(pertokenContiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);

    // bias 外部接口为 bf16，kernel 侧注册为 float，此处显式 cast bf16 → float 后下发
    auto biasContiguous = l0op::Contiguous(bias, uniqueExecutor.get());
    CHECK_RET(biasContiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);
    auto biasFloat = l0op::Cast(biasContiguous, op::DataType::DT_FLOAT, uniqueExecutor.get());
    CHECK_RET(biasFloat != nullptr, ACLNN_ERR_INNER_NULLPTR);

    const aclTensor* opResult = l0op::QuantMatmulGelu(
        x1Contiguous, x2Contiguous, scaleContiguous, pertokenContiguous, biasFloat, uniqueExecutor.get());
    CHECK_RET(opResult != nullptr, ACLNN_ERR_INNER_NULLPTR);

    auto viewCopyResult = l0op::ViewCopy(opResult, out, uniqueExecutor.get());
    CHECK_RET(viewCopyResult != nullptr, ACLNN_ERR_INNER_NULLPTR);

    *workspaceSize = uniqueExecutor->GetWorkspaceSize();
    uniqueExecutor.ReleaseTo(executor);
    return ACLNN_SUCCESS;
}

/**
 * @brief 第二段接口：执行计算
 */
extern "C" aclnnStatus aclnnQuantMatmulGelu(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    aclrtStream stream)
{
    L2_DFX_PHASE_2(aclnnQuantMatmulGelu);
    return CommonOpExecutorRun(workspace, workspaceSize, executor, stream);
}
