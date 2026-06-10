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
 * @file quant_matmul_gelu_example.cpp
 * @brief ACLNN L0 API 实现 - AIC+AIV 融合算子脚手架
 *
 * [MODIFY] 本文件是 L0 API 实现的骨架。开发新融合算子时：
 *   1. 修改 OP_TYPE_REGISTER 名称
 *   2. 修改 IsAiCoreSupport 中的架构和 dtype 校验
 *   3. 修改 InferShape 逻辑
 *   4. 修改 AllocTensor 的输出 dtype
 *   5. 修改 ADD_TO_LAUNCHER_LIST_AICORE 的 OP_INPUT/OP_OUTPUT 列表
 *     — 必须与 kernel 入口 GM 参数顺序一致
 */

#include "quant_matmul_gelu_example.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/shape_utils.h"
#include "opdev/make_op_executor.h"
#include "opdev/platform.h"
#include "opdev/data_type_utils.h"

using namespace op;

namespace l0op {

OP_TYPE_REGISTER(QuantMatmulGeluExample);

// [MODIFY] 架构和 dtype 校验
//
// 泛化场景 — 多 dtype 组合校验：
//   如需支持多种 x1/x2 dtype 组合，改用组合校验：
//     bool int8Combo = (x1->GetDataType() == DataType::DT_INT8 &&
//                       x2->GetDataType() == DataType::DT_INT8);
//     bool bf16Combo = (x1->GetDataType() == DataType::DT_BF16 &&
//                       x2->GetDataType() == DataType::DT_BF16);
//     OP_CHECK(int8Combo || bf16Combo, ...);
//   每种组合需要独立的 TilingKey + kernel entry（见 kernel 入口注释示例）
static bool IsAiCoreSupport(const aclTensor* x1, const aclTensor* x2)
{
    auto npuArch = GetCurrentPlatformInfo().GetCurNpuArch();
    OP_CHECK(npuArch == NpuArch::DAV_3510,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "QuantMatmulGeluExample only supported on DAV_3510 (Ascend950). npuArch=%d.",
            static_cast<int>(npuArch)),
        return false);
    // [MODIFY] dtype 校验 — 根据您的算子支持的输入 dtype 组合修改
    //   单一 TilingKey 场景：仅校验当前 kernel entry 对应的 dtype 组合
    //   多 TilingKey 场景：校验所有合法组合，Host 侧选择对应 TilingKey
    OP_CHECK(x1->GetDataType() == DataType::DT_INT8 && x2->GetDataType() == DataType::DT_INT8,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "QuantMatmulGeluExample only supports int8 x1/x2. x1_dtype=%d, x2_dtype=%d.",
            static_cast<int>(x1->GetDataType()), static_cast<int>(x2->GetDataType())),
        return false);
    return true;
}

// [MODIFY] InferShape — 根据您的算子输出 shape 推导规则修改
static bool QuantMatmulGeluExampleInferShape(const op::Shape& x1Shape, const op::Shape& x2Shape, op::Shape& outShape)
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

// [MODIFY] OP_INPUT 列表必须与 kernel 入口 GM 参数顺序一致
//   当前 kernel: (x1, x2, scale, pertokenScale, bias) → output y
//   注意：bias 在 L2 层已 cast 为 float，此处传入的是 float 版本
static const aclTensor* QuantMatmulGeluExampleAiCore(const aclTensor* x1, const aclTensor* x2,
    const aclTensor* scale, const aclTensor* pertokenScale, const aclTensor* bias,
    const aclTensor* out, aclOpExecutor* executor)
{
    L0_DFX(QuantMatmulGeluExampleAiCore, x1, x2, scale, pertokenScale, bias, out);

    auto ret = ADD_TO_LAUNCHER_LIST_AICORE(QuantMatmulGeluExample,
        OP_INPUT(x1, x2, scale, pertokenScale, bias), OP_OUTPUT(out));
    OP_CHECK(ret == ACLNN_SUCCESS,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "QuantMatmulGeluExampleAiCore ADD_TO_LAUNCHER_LIST_AICORE failed."),
        return nullptr);
    return out;
}

const aclTensor* QuantMatmulGeluExample(const aclTensor* x1, const aclTensor* x2,
    const aclTensor* scale, const aclTensor* pertokenScale, const aclTensor* bias,
    aclOpExecutor* executor)
{
    Shape outShape;
    OP_CHECK(QuantMatmulGeluExampleInferShape(x1->GetViewShape(), x2->GetViewShape(), outShape),
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "Infer shape failed."), return nullptr);

    // [MODIFY] 输出 dtype — 根据您的算子输出类型修改
    const aclTensor* out = executor->AllocTensor(outShape, DataType::DT_BF16);
    OP_CHECK(out != nullptr,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "AllocTensor failed."), return nullptr);

    OP_CHECK(IsAiCoreSupport(x1, x2),
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "AiCore not supported."), return nullptr);

    return QuantMatmulGeluExampleAiCore(x1, x2, scale, pertokenScale, bias, out, executor);
}

} // namespace l0op