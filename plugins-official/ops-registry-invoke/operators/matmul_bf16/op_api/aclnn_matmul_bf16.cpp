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
 * @file aclnn_matmul_bf16.cpp
 * @brief ACLNN L2 API 实现 - BF16 矩阵乘法算子
 *
 * L2 API 职责: 参数检查、x2 转置适配 DNExt Layout、Contiguous/ViewCopy 处理
 * L0 API 职责: 形状推导、Kernel 调度
 *
 * [修复 v3] 核心修复: DNExtLayoutPtn 期望 x2 GM 数据为列主序格式 (K×N),
 *   即物理存储为行主序 (N×K). 但 aclnn 接口传入的 x2 是行主序 (K×N).
 *   当 K≠N 时, DNExt 将行主序数据误解为列主序 → stride 错误 → 161002.
 *   修复方案: 在 L2 层将 x2 转置 (swap 最后两维: (K,N)→(N,K)),
 *   转置后 x2 的行主序 (N×K) 格式 = 原始 (K×N) 的列主序格式,
 *   DNExt Layout 可正确读取. 转置后 x2 shape 变为 (N,K),
 *   tiling engine 需调整维度读取: N=x2[-2], K=x2[-1].
 */

#include "aclnn_matmul_bf16.h"
#include "matmul_bf16.h"
#include "aclnn_kernels/contiguous.h"
#include "aclnn_kernels/transpose.h"
#include "aclnn_kernels/common/op_error_check.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/common_types.h"
#include "opdev/data_type_utils.h"
#include "opdev/make_op_executor.h"

using namespace op;

#define ACLNN_MAX_SHAPE_RANK 8

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_BF16
};

static bool IsDtypeSupported(DataType dtype)
{
    return CheckType(dtype, AICORE_DTYPE_SUPPORT_LIST);
}

static bool HasEmptyTensor(const aclTensor* x1, const aclTensor* x2)
{
    return x1->IsEmpty() || x2->IsEmpty();
}

static bool CheckNotNull(const aclTensor* x1, const aclTensor* x2, const aclTensor* out)
{
    OP_CHECK_NULL(x1, return false);
    OP_CHECK_NULL(x2, return false);
    OP_CHECK_NULL(out, return false);
    return true;
}

static bool CheckDtypeValid(const aclTensor* x1, const aclTensor* x2, const aclTensor* out)
{
    OP_CHECK_DTYPE_NOT_MATCH(x1, x2->GetDataType(), return false);
    OP_CHECK_DTYPE_NOT_MATCH(out, x1->GetDataType(), return false);

    OP_CHECK(IsDtypeSupported(x1->GetDataType()),
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "Dtype not supported: dtype=%d. Only BF16 supported.",
            static_cast<int>(x1->GetDataType())),
        return false);
    return true;
}

static bool CheckFormat(const aclTensor* x1, const aclTensor* x2, const aclTensor* out)
{
    auto format1 = x1->GetStorageFormat();
    auto format2 = x2->GetStorageFormat();
    auto formatOut = out->GetStorageFormat();

    OP_CHECK(!(IsPrivateFormat(format1) || IsPrivateFormat(format2) || IsPrivateFormat(formatOut)),
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "Private format not supported: x1=%d, x2=%d, out=%d",
            static_cast<int>(format1), static_cast<int>(format2), static_cast<int>(formatOut)),
        return false);
    return true;
}

static bool CheckShape(const aclTensor* x1, const aclTensor* x2, const aclTensor* out)
{
    OP_CHECK_MAX_DIM(x1, ACLNN_MAX_SHAPE_RANK, return false);
    OP_CHECK_MAX_DIM(x2, ACLNN_MAX_SHAPE_RANK, return false);
    OP_CHECK_MAX_DIM(out, ACLNN_MAX_SHAPE_RANK, return false);

    auto x1Shape = x1->GetViewShape();
    auto x2Shape = x2->GetViewShape();

    // K 维匹配: x1.shape[-1] == x2.shape[-2]
    int64_t x1K = x1Shape.GetDim(x1Shape.GetDimNum() - 1);
    int64_t x2K = x2Shape.GetDim(x2Shape.GetDimNum() - 2);
    OP_CHECK(x1K == x2K,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "K dimension mismatch: x1K=%ld, x2K=%ld", x1K, x2K),
        return false);

    // M/N >= 16 (BLOCK_CUBE 对齐要求)
    int64_t M = x1Shape.GetDim(x1Shape.GetDimNum() - 2);
    int64_t N = x2Shape.GetDim(x2Shape.GetDimNum() - 1);
    OP_CHECK(M >= 16 && N >= 16,
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "M/N must >= 16: M=%ld, N=%ld", M, N),
        return false);
    return true;
}

static bool CheckTranspose(bool transposeA, bool transposeB)
{
    // 当前版本仅支持 transposeA=false
    if (transposeA) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "transposeA=true not supported");
        return false;
    }
// [修复 v3] registry-invoke 路径不支持 transposeB=false
    // opbuild (Bisheng v220) 在 DAV_3510 无法处理 template/dual SEL,
    // LayoutB 硬编码为 DNExt (列主序), 需要 x2 数据为列主序格式
    // L2 层在 transB=true 时自动将 x2 转置为 (N,K) 行主序以适配 DNExt
    if (!transposeB) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "transposeB=false is not supported in registry-invoke mode. "
            "Only transposeB=true is available. "
            "For transposeB=false, use kernel-direct-invoke (<<<>>>).");
        return false;
    }
    return true;
}

static aclnnStatus CheckParams(const aclTensor* x1, const aclTensor* x2,
    bool transposeA, bool transposeB, const aclTensor* out)
{
    CHECK_COND(CheckNotNull(x1, x2, out), ACLNN_ERR_PARAM_NULLPTR, "CheckNotNull failed");
    CHECK_COND(CheckDtypeValid(x1, x2, out), ACLNN_ERR_PARAM_INVALID,
        "CheckDtypeValid failed: x1_dtype=%d, x2_dtype=%d, out_dtype=%d",
        static_cast<int>(x1->GetDataType()), static_cast<int>(x2->GetDataType()),
        static_cast<int>(out->GetDataType()));
    CHECK_COND(CheckFormat(x1, x2, out), ACLNN_ERR_PARAM_INVALID,
        "CheckFormat failed");
    CHECK_COND(CheckShape(x1, x2, out), ACLNN_ERR_PARAM_INVALID,
        "CheckShape failed");
    CHECK_COND(CheckTranspose(transposeA, transposeB), ACLNN_ERR_PARAM_INVALID,
        "transpose check failed: transposeA=%d, transposeB=%d", transposeA, transposeB);
    return ACLNN_SUCCESS;
}

/**
 * @brief 第一段接口：计算 workspace 大小
 */
extern "C" aclnnStatus aclnnMatmulBf16GetWorkspaceSize(
    const aclTensor* x1,
    const aclTensor* x2,
    bool transposeA,
    bool transposeB,
    const aclTensor* out,
    uint64_t* workspaceSize,
    aclOpExecutor** executor)
{
    L2_DFX_PHASE_1(aclnnMatmulBf16, DFX_IN(x1, x2), DFX_OUT(out));

    // [PITFALL] 必须在 CheckParams 之前直接检查 transB=false
    // OP_CHECK/CHECK_COND 宏可能不可靠执行 return 语句
    if (!transposeB) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
            "matmul_bf16: transposeB=false is not supported in registry-invoke mode. "
            "Only transposeB=true is available on DAV_3510.");
        return ACLNN_ERR_PARAM_INVALID;
    }

    auto uniqueExecutor = CREATE_EXECUTOR();
    CHECK_RET(uniqueExecutor.get() != nullptr, ACLNN_ERR_INNER_CREATE_EXECUTOR);

    auto ret = CheckParams(x1, x2, transposeA, transposeB, out);
    CHECK_RET(ret == ACLNN_SUCCESS, ret);

    if (HasEmptyTensor(x1, x2)) {
        *workspaceSize = 0;
        uniqueExecutor.ReleaseTo(executor);
        return ACLNN_SUCCESS;
    }

    auto x1Contiguous = l0op::Contiguous(x1, uniqueExecutor.get());
    CHECK_RET(x1Contiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);

    auto x2Contiguous = l0op::Contiguous(x2, uniqueExecutor.get());
    CHECK_RET(x2Contiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);

    // [修复 v3] DNExt Layout 期望 x2 数据为列主序格式 (K×N),
    // 即物理存储为行主序 (N×K). 用户传入的 x2 是行主序 (K×N).
    // 将 x2 转置 (swap 最后两维: (K,N)→(N,K)), 转置后的行主序 (N×K) 格式
    // = 原始 (K×N) 的列主序格式, DNExt Layout 可正确读取.
    // 转置后 x2 shape 变为 (N,K), tiling engine 需调整: N=x2[-2], K=x2[-1].
    auto x2Shape = x2Contiguous->GetViewShape();
    int64_t x2DimNum = x2Shape.GetDimNum();
    // 构建 perm: swap 最后两维, 其余不变
    // 例: 2D (K,N) → perm=[1,0], 3D (B,K,N) → perm=[0,2,1]
    std::vector<int64_t> permVec;
    for (int64_t i = 0; i < x2DimNum - 2; ++i) {
        permVec.push_back(i);
    }
    permVec.push_back(x2DimNum - 1);  // swap: N dim moves to position -2
    permVec.push_back(x2DimNum - 2);  // swap: K dim moves to position -1
    auto perm = aclCreateIntArray(permVec.data(), static_cast<int64_t>(permVec.size()));
    OP_CHECK_NULL(perm, ACLNN_ERR_INNER_NULLPTR);
    auto x2Transposed = l0op::Transpose(x2Contiguous, perm, uniqueExecutor.get());
    CHECK_RET(x2Transposed != nullptr, ACLNN_ERR_INNER_NULLPTR);

    const aclTensor* opResult = l0op::MatmulBf16(x1Contiguous, x2Transposed,
        transposeA, transposeB, uniqueExecutor.get());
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
extern "C" aclnnStatus aclnnMatmulBf16(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    aclrtStream stream)
{
    L2_DFX_PHASE_2(aclnnMatmulBf16);
    return CommonOpExecutorRun(workspace, workspaceSize, executor, stream);
}