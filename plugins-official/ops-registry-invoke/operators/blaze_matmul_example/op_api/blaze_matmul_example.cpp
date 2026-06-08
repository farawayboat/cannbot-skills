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
 * @file blaze_matmul_example.cpp
 * @brief ACLNN L0 API 实现 - 矩阵乘法算子
 *
 * L0 API 职责：形状推导、Kernel 调度
 * L2 API 职责：参数检查、Contiguous/Transpose/ViewCopy 处理
 */

#include "blaze_matmul_example.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/shape_utils.h"
#include "opdev/make_op_executor.h"
#include "opdev/platform.h"
#include "opdev/data_type_utils.h"

using namespace op;

namespace l0op {

OP_TYPE_REGISTER(BlazeMatmulExample);

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_BF16, DataType::DT_FLOAT16
};

static bool IsAiCoreSupport(const aclTensor* x1, const aclTensor* x2)
{
    auto npuArch = GetCurrentPlatformInfo().GetCurNpuArch();
    OP_CHECK(npuArch == NpuArch::DAV_3510,
             OP_LOGE(ACLNN_ERR_PARAM_INVALID,
                     "BlazeMatmulExample not supported on this platform: npuArch=%d. Only DAV_3510.",
                     static_cast<int>(npuArch)),
             return false);
    OP_CHECK(CheckType(x1->GetDataType(), AICORE_DTYPE_SUPPORT_LIST) &&
             CheckType(x2->GetDataType(), AICORE_DTYPE_SUPPORT_LIST),
             OP_LOGE(ACLNN_ERR_PARAM_INVALID,
                     "BlazeMatmulExample not supported: dtype x1=%d, x2=%d. Supported dtypes: BF16, FP16.",
                     static_cast<int>(x1->GetDataType()), static_cast<int>(x2->GetDataType())),
             return false);
    return true;
}

// 输出 shape: (M, N) 或 (B, M, N)
// NOTE: x2 在 L2 层已转置 (swap 最后两维), 所以:
//   x2K = x2[-1] (而非原始 x2[-2])
//   x2N = x2[-2] (而非原始 x2[-1])
static bool BlazeMatmulExampleInferShape(const op::Shape& x1Shape, const op::Shape& x2Shape, op::Shape& outShape)
{
    int64_t x1DimNum = x1Shape.GetDimNum();
    int64_t x2DimNum = x2Shape.GetDimNum();

    OP_CHECK(x1DimNum >= 2 && x1DimNum <= 8,
             OP_LOGE(ACLNN_ERR_PARAM_INVALID, "x1 rank must be [2, 8]. got %ld", x1DimNum),
             return false);
    OP_CHECK(x2DimNum >= 2 && x2DimNum <= 8,
             OP_LOGE(ACLNN_ERR_PARAM_INVALID, "x2 rank must be [2, 8]. got %ld", x2DimNum),
             return false);

    int64_t x1K = x1Shape.GetDim(x1DimNum - 1);
    int64_t x2K = x2Shape.GetDim(x2DimNum - 1);
    OP_CHECK(x1K == x2K,
             OP_LOGE(ACLNN_ERR_PARAM_INVALID, "K mismatch. x1K=%ld, x2K=%ld", x1K, x2K),
             return false);

    int64_t M = x1Shape.GetDim(x1DimNum - 2);
    int64_t N = x2Shape.GetDim(x2DimNum - 2);
    OP_CHECK(M >= 16 && N >= 16,
             OP_LOGE(ACLNN_ERR_PARAM_INVALID, "M/N must >= 16. M=%ld, N=%ld", M, N),
             return false);

    if (x1DimNum == 2 && x2DimNum == 2) {
        outShape = op::Shape({M, N});
    } else {
        int64_t x1Batch = x1Shape.GetDim(0);
        int64_t x2Batch = x2Shape.GetDim(0);
        OP_CHECK(x1Batch == x2Batch,
                 OP_LOGE(ACLNN_ERR_PARAM_INVALID, "batch mismatch. x1=%ld, x2=%ld", x1Batch, x2Batch),
                 return false);
        outShape = op::Shape({x1Batch, M, N});
    }
    return true;
}

static const aclTensor* BlazeMatmulExampleAiCore(const aclTensor* x1, const aclTensor* x2,
    const aclTensor* out, bool transposeA, bool transposeB, aclOpExecutor* executor)
{
    L0_DFX(BlazeMatmulExampleAiCore, x1, x2, out);

    // 带属性调用：
    //   ADD_TO_LAUNCHER_LIST_AICORE({Op}, OP_INPUT(...), OP_OUTPUT(out), OP_ATTR(attrs...));
    // 属性通过 tiling context 传递到 kernel，kernel 不直接使用 OP_ATTR 值
    auto ret = ADD_TO_LAUNCHER_LIST_AICORE(BlazeMatmulExample,
        OP_INPUT(x1, x2), OP_OUTPUT(out), OP_ATTR(transposeA, transposeB));
    OP_CHECK(
        ret == ACLNN_SUCCESS,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "BlazeMatmulExampleAiCore failed."),
        return nullptr);
    return out;
}

/**
 * @brief L0 API 入口
 *
 * 流程：
 * 1. InferShape      - 形状推导（matmul: M×K × K×N → M×N）
 * 2. IsAiCoreSupport - 判断执行路径
 * 3. AllocTensor     - 分配输出 Tensor
 * 4. {Op}AiCore      - 调用 Kernel
 */
const aclTensor* BlazeMatmulExample(const aclTensor* x1, const aclTensor* x2,
    bool transposeA, bool transposeB, aclOpExecutor* executor)
{
    Shape outShape;
    const aclTensor* out = nullptr;

    OP_CHECK(BlazeMatmulExampleInferShape(x1->GetViewShape(), x2->GetViewShape(), outShape),
             OP_LOGE(ACLNN_ERR_PARAM_INVALID, "Infer shape failed."), return nullptr);

    out = executor->AllocTensor(outShape, x1->GetDataType());

    OP_CHECK(IsAiCoreSupport(x1, x2),
             OP_LOGE(ACLNN_ERR_PARAM_INVALID, "IsAiCoreSupport check failed."),
             return nullptr);

    return BlazeMatmulExampleAiCore(x1, x2, out, transposeA, transposeB, executor);
}

} // namespace l0op