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
 * @file matmul_bf16.cpp
 * @brief ACLNN L0 API 实现 - BF16 矩阵乘法算子
 *
 * L0 API 职责: 形状推导、AiCore 支持检查、Kernel 调度
 * [迭代三→修复] 全量覆盖:
 *   - 支持 2D GEMM (rank=2) 和 3D BMM (rank=3)
 *   - 仅支持 transB=true 单一路径
 *   - transA=true 和 transB=false 不支持（ACLNN L2 层拦截）
 * [修复 v3] x2 在 L2 层已转置 (swap 最后两维: (K,N)→(N,K))
 *   DNExt Layout 期望 x2 为列主序格式, L2 层通过 Transpose 适配.
 *   转置后 x2 shape=(N,K), InferShape 需调整: N=x2[-2], K=x2[-1].
 */

#include "matmul_bf16.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/shape_utils.h"
#include "opdev/make_op_executor.h"
#include "opdev/platform.h"
#include "opdev/data_type_utils.h"

using namespace op;

namespace l0op {

OP_TYPE_REGISTER(MatmulBf16);

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_BF16
};

static bool IsAiCoreSupport(const aclTensor* x1, const aclTensor* x2)
{
    auto npuArch = GetCurrentPlatformInfo().GetCurNpuArch();
    OP_CHECK(npuArch == NpuArch::DAV_3510,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "MatmulBf16 only supported on DAV_3510 (Ascend950). npuArch=%d.",
            static_cast<int>(npuArch)),
        return false);
    OP_CHECK(CheckType(x1->GetDataType(), AICORE_DTYPE_SUPPORT_LIST) &&
             CheckType(x2->GetDataType(), AICORE_DTYPE_SUPPORT_LIST),
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "MatmulBf16 only supports BF16. x1_dtype=%d, x2_dtype=%d.",
            static_cast<int>(x1->GetDataType()), static_cast<int>(x2->GetDataType())),
        return false);
    return true;
}

// 输出 shape: (M, N) 或 (B, M, N)
// [修复 v3] x2 在 L2 层已转置 (swap 最后两维: (K,N)→(N,K))
// 转置后: x2K=x2[-1], x2N=x2[-2] (而非原始 x2K=x2[-2], x2N=x2[-1])
static bool MatmulBf16InferShape(const op::Shape& x1Shape, const op::Shape& x2Shape, op::Shape& outShape)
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
    // [修复 v3] x2 已转置, K 从 x2[-1] 读取 (而非 x2[-2])
    int64_t x2K = x2Shape.GetDim(x2DimNum - 1);
    OP_CHECK(x1K == x2K,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "K dimension mismatch. x1K=%ld, x2K=%ld (x2 transposed)", x1K, x2K),
        return false);

    int64_t M = x1Shape.GetDim(x1DimNum - 2);
    // [修复 v3] x2 已转置, N 从 x2[-2] 读取 (而非 x2[-1])
    int64_t N = x2Shape.GetDim(x2DimNum - 2);
    OP_CHECK(M >= 16 && N >= 16,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "M/N must >= 16. M=%ld, N=%ld", M, N),
        return false);

    // [迭代三] 支持 2D 和 3D shape 推导
    if (x1DimNum == 2 && x2DimNum == 2) {
        // 2D GEMM: Y = (M, N)
        outShape = op::Shape({M, N});
    } else {
        // 3D BMM: Y = (B, M, N), batch 维不支持广播
        int64_t x1Batch = x1Shape.GetDim(0);
        int64_t x2Batch = x2Shape.GetDim(0);
        OP_CHECK(x1Batch == x2Batch,
            OP_LOGE(ACLNN_ERR_PARAM_INVALID, "batch mismatch. x1.batch=%ld, x2.batch=%ld", x1Batch, x2Batch),
            return false);
        outShape = op::Shape({x1Batch, M, N});
    }
    return true;
}

static const aclTensor* MatmulBf16AiCore(const aclTensor* x1, const aclTensor* x2,
    const aclTensor* out, bool transposeA, bool transposeB, aclOpExecutor* executor)
{
    L0_DFX(MatmulBf16AiCore, x1, x2, out);

    // 仅支持 transA=false
    OP_CHECK(!transposeA,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "transA=true not supported"),
        return nullptr);

    // 仅支持 transB=true (registry-invoke DNExt 列主序单一路径)
    // DNExt Layout 期望 x2 GM 数据为列主序, L2 层已将 x2 转置适配
    OP_CHECK(transposeB,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "transB=false not supported in registry-invoke mode. "
            "Only transB=true is available."),
        return nullptr);

    auto ret = ADD_TO_LAUNCHER_LIST_AICORE(MatmulBf16,
        OP_INPUT(x1, x2), OP_OUTPUT(out));
    OP_CHECK(ret == ACLNN_SUCCESS,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "MatmulBf16AiCore ADD_TO_LAUNCHER_LIST_AICORE failed."),
        return nullptr);
    return out;
}

/**
 * @brief L0 API 入口
 *
 * 流程:
 * 1. InferShape     - 形状推导 (M×K × K×N → M×N 或 B×M×K × B×K×N → B×M×N)
 * 2. IsAiCoreSupport - 判断执行路径 (DAV_3510 only, BF16 only)
 * 3. AllocTensor    - 分配输出 Tensor
 * 4. AiCore         - 调用 Kernel
 */
const aclTensor* MatmulBf16(const aclTensor* x1, const aclTensor* x2,
    bool transposeA, bool transposeB, aclOpExecutor* executor)
{
    Shape outShape;
    OP_CHECK(MatmulBf16InferShape(x1->GetViewShape(), x2->GetViewShape(), outShape),
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "Infer shape failed."), return nullptr);

    const aclTensor* out = executor->AllocTensor(outShape, x1->GetDataType());
    OP_CHECK(out != nullptr,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "AllocTensor failed."), return nullptr);

    OP_CHECK(IsAiCoreSupport(x1, x2),
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "AiCore not supported."), return nullptr);

    return MatmulBf16AiCore(x1, x2, out, transposeA, transposeB, executor);
}

} // namespace l0op