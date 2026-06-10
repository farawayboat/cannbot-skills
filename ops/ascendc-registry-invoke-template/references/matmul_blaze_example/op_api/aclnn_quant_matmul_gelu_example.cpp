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
 * @file aclnn_quant_matmul_gelu_example.cpp
 * @brief ACLNN L2 API 实现 - AIC+AIV 融合算子脚手架
 *
 * [MODIFY] 本文件是 L2 API 实现的骨架。开发新融合算子时：
 *   1. 修改 CheckNotNull — 增减参数
 *   2. 修改 CheckDtypeValid — 调整支持的 dtype 组合
 *   3. 修改 CheckShape — 调整维度约束（2D/3D、最小值等）
 *   4. 修改 Contiguous + Cast 序列 — 增减 bf16→float 等类型转换
 *   5. 修改 L0 API 调用参数 — 增减 l0op::{OpName}() 参数
 *   6. 修改 OP_INPUT 列表 — 与 kernel 入口 GM 参数顺序匹配
 *
 * L2 API 职责: 参数检查、Contiguous 处理、bias bf16→float cast。
 * L0 API 职责: 形状推导、Kernel 调度。
 */

#include "aclnn_quant_matmul_gelu_example.h"
#include "quant_matmul_gelu_example.h"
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

// [MODIFY] dtype 校验 — 根据您的算子支持的 dtype 组合修改
//
// 泛化场景 — 多 dtype 组合校验示例：
//   如需支持多种 x1/x2 dtype，改用组合校验而非严格单一 dtype：
//     bool x1IsInt8 = (x1->GetDataType() == DataType::DT_INT8);
//     bool x1IsBf16 = (x1->GetDataType() == DataType::DT_BF16);
//     bool x2IsInt8 = (x2->GetDataType() == DataType::DT_INT8);
//     bool x2IsBf16 = (x2->GetDataType() == DataType::DT_BF16);
//     OP_CHECK((x1IsInt8 && x2IsInt8) || (x1IsBf16 && x2IsBf16),
//         OP_LOGE(..., "x1/x2 must be both int8 or both bf16..."), return false);
//
//   每种组合的 scale/bias/output 校验不同：
//     int8 组合: scale=float, pertoken=float, bias=bf16→float, out=bf16
//     bf16 组合: 无 scale/pertoken, bias=float, out=bf16
//
//   注意：多 dtype 组合需配合多 TilingKey + 多 kernel entry 使用。
//   单一 TilingKey 场景下，只需校验与 kernel entry 一致的 dtype 组合。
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
    // [MODIFY] bias 的外部接口 dtype。如不需要 bf16→float 转换，改为 DT_FLOAT 校验。
    //   泛化说明：bf16 组合下 bias 通常为 float，无 bf16→float cast 步骤。
    OP_CHECK(bias->GetDataType() == DataType::DT_BF16,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "bias must be bfloat16. got %d.",
            static_cast<int>(bias->GetDataType())),
        return false);
    // [MODIFY] 输出 dtype — 根据您的算子输出类型修改
    //   泛化说明：输出 dtype 与 Epilogue 的 OutputType 模板参数一致：
    //     ScaleGeluEpilogueRegBase.OutputType = bfloat16_t → DT_BF16
    //     ReluEpilogue<float, bfloat16_t, float>.OutputType = bfloat16_t → DT_BF16
    //     ReluEpilogue<float, half_t, float>.OutputType = half_t → DT_FLOAT16
    OP_CHECK(out->GetDataType() == DataType::DT_BF16,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "out must be bfloat16. got %d.",
            static_cast<int>(out->GetDataType())),
        return false);
    return true;
}

// [MODIFY] Shape 校验 — 根据您的算子维度约束修改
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

    auto scaleShape = scale->GetViewShape();
    int64_t scaleNumel = 1;
    for (size_t i = 0; i < scaleShape.GetDimNum(); ++i) { scaleNumel *= scaleShape.GetDim(i); }
    OP_CHECK(scaleNumel == N,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "scale numel(%ld) must equal N(%ld)", scaleNumel, N),
        return false);

    auto ptShape = pertokenScale->GetViewShape();
    int64_t ptNumel = 1;
    for (size_t i = 0; i < ptShape.GetDimNum(); ++i) { ptNumel *= ptShape.GetDim(i); }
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

extern "C" aclnnStatus aclnnQuantMatmulGeluExampleGetWorkspaceSize(
    const aclTensor* x1,
    const aclTensor* x2,
    const aclTensor* scale,
    const aclTensor* pertokenScale,
    const aclTensor* bias,
    const aclTensor* out,
    uint64_t* workspaceSize,
    aclOpExecutor** executor)
{
    L2_DFX_PHASE_1(aclnnQuantMatmulGeluExample, DFX_IN(x1, x2, scale, pertokenScale, bias), DFX_OUT(out));

    auto uniqueExecutor = CREATE_EXECUTOR();
    CHECK_RET(uniqueExecutor.get() != nullptr, ACLNN_ERR_INNER_CREATE_EXECUTOR);

    auto ret = CheckParams(x1, x2, scale, pertokenScale, bias, out);
    CHECK_RET(ret == ACLNN_SUCCESS, ret);

    // Contiguous 处理 — 保证 Kernel 输入连续
    auto x1Contiguous = l0op::Contiguous(x1, uniqueExecutor.get());
    CHECK_RET(x1Contiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);
    auto x2Contiguous = l0op::Contiguous(x2, uniqueExecutor.get());
    CHECK_RET(x2Contiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);
    auto scaleContiguous = l0op::Contiguous(scale, uniqueExecutor.get());
    CHECK_RET(scaleContiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);
    auto pertokenContiguous = l0op::Contiguous(pertokenScale, uniqueExecutor.get());
    CHECK_RET(pertokenContiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);

    // [MODIFY] bias bf16→float cast — 框架会将自定义 AiCore 算子的 bf16 输入
    //   自动 cast 为 float，故 kernel 侧按 float 注册，L2 层显式 cast。
    //   如您的 bias 输入不需要 bf16→float 转换，去掉 Cast 步骤，
    //   同时修改 _def.cpp 中 bias 的 DataType 为 DT_FLOAT。
    auto biasContiguous = l0op::Contiguous(bias, uniqueExecutor.get());
    CHECK_RET(biasContiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);
    auto biasFloat = l0op::Cast(biasContiguous, op::DataType::DT_FLOAT, uniqueExecutor.get());
    CHECK_RET(biasFloat != nullptr, ACLNN_ERR_INNER_NULLPTR);

    // [MODIFY] L0 API 调用参数 — 与 L0 API 签名匹配
    const aclTensor* opResult = l0op::QuantMatmulGeluExample(
        x1Contiguous, x2Contiguous, scaleContiguous, pertokenContiguous, biasFloat, uniqueExecutor.get());
    CHECK_RET(opResult != nullptr, ACLNN_ERR_INNER_NULLPTR);

    auto viewCopyResult = l0op::ViewCopy(opResult, out, uniqueExecutor.get());
    CHECK_RET(viewCopyResult != nullptr, ACLNN_ERR_INNER_NULLPTR);

    *workspaceSize = uniqueExecutor->GetWorkspaceSize();
    uniqueExecutor.ReleaseTo(executor);
    return ACLNN_SUCCESS;
}

extern "C" aclnnStatus aclnnQuantMatmulGeluExample(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    aclrtStream stream)
{
    L2_DFX_PHASE_2(aclnnQuantMatmulGeluExample);
    return CommonOpExecutorRun(workspace, workspaceSize, executor, stream);
}