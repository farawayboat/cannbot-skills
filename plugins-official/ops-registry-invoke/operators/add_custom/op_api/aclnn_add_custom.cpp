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
 * @file aclnn_add_custom.cpp
 * @brief ACLNN L2 API 实现 - AddCustom 算子
 */

#include "aclnn_add_custom.h"
#include "add_custom.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/common_types.h"
#include "opdev/data_type_utils.h"
#include "opdev/make_op_executor.h"

using namespace op;

#define ACLNN_MAX_SHAPE_RANK 8

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_FLOAT16, DataType::DT_BF16, DataType::DT_FLOAT
};

static aclnnStatus CheckParams(const aclTensor* input1, const aclTensor* input2, const aclTensor* output)
{
    // 非空检查
    OP_CHECK_NOTNULL(input1);
    OP_CHECK_NOTNULL(input2);
    OP_CHECK_NOTNULL(output);

    // dtype 匹配检查
    CHECK_COND(input1->GetDataType() == input2->GetDataType(),
               ACLNN_ERR_PARAM_INVALID,
               "dtype mismatch: input1=%d, input2=%d",
               static_cast<int>(input1->GetDataType()), static_cast<int>(input2->GetDataType()));

    CHECK_COND(output->GetDataType() == input1->GetDataType(),
               ACLNN_ERR_PARAM_INVALID,
               "dtype mismatch: output=%d, input1=%d",
               static_cast<int>(output->GetDataType()), static_cast<int>(input1->GetDataType()));

    // dtype 支持检查
    CHECK_COND(CheckType(input1->GetDataType(), AICORE_DTYPE_SUPPORT_LIST),
               ACLNN_ERR_PARAM_INVALID,
               "dtype not supported: %d. Supported: FLOAT16, BF16, FLOAT.",
               static_cast<int>(input1->GetDataType()));

    // Format 检查
    auto format1 = input1->GetStorageFormat();
    auto format2 = input2->GetStorageFormat();
    auto formatOut = output->GetStorageFormat();
    CHECK_COND(!(IsPrivateFormat(format1) || IsPrivateFormat(format2) || IsPrivateFormat(formatOut)),
               ACLNN_ERR_PARAM_INVALID,
               "Private format not supported: input1=%d, input2=%d, output=%d",
               static_cast<int>(format1), static_cast<int>(format2), static_cast<int>(formatOut));

    // Shape rank 检查
    CHECK_COND(input1->GetViewShape().GetDimNum() <= ACLNN_MAX_SHAPE_RANK,
               ACLNN_ERR_PARAM_INVALID,
               "input1 rank > %d: %zu", ACLNN_MAX_SHAPE_RANK, input1->GetViewShape().GetDimNum());
    CHECK_COND(input2->GetViewShape().GetDimNum() <= ACLNN_MAX_SHAPE_RANK,
               ACLNN_ERR_PARAM_INVALID,
               "input2 rank > %d: %zu", ACLNN_MAX_SHAPE_RANK, input2->GetViewShape().GetDimNum());
    CHECK_COND(output->GetViewShape().GetDimNum() <= ACLNN_MAX_SHAPE_RANK,
               ACLNN_ERR_PARAM_INVALID,
               "output rank > %d: %zu", ACLNN_MAX_SHAPE_RANK, output->GetViewShape().GetDimNum());

    return ACLNN_SUCCESS;
}

extern "C" aclnnStatus aclnnAddCustomGetWorkspaceSize(
    const aclTensor* input1,
    const aclTensor* input2,
    const aclTensor* output,
    uint64_t* workspaceSize,
    aclOpExecutor** executor)
{
    L2_DFX_PHASE_1(aclnnAddCustom, DFX_IN(input1, input2), DFX_OUT(output));

    auto uniqueExecutor = CREATE_EXECUTOR();
    CHECK_RET(uniqueExecutor.get() != nullptr, ACLNN_ERR_INNER_CREATE_EXECUTOR);

    aclnnStatus ret = CheckParams(input1, input2, output);
    CHECK_RET(ret == ACLNN_SUCCESS, ret);

    if (input1->IsEmpty() || input2->IsEmpty()) {
        *workspaceSize = 0;
        uniqueExecutor.ReleaseTo(executor);
        return ACLNN_SUCCESS;
    }

    const aclTensor* opResult = l0op::AddCustom(input1, input2, uniqueExecutor.get());
    CHECK_RET(opResult != nullptr, ACLNN_ERR_INNER_NULLPTR);

    *workspaceSize = uniqueExecutor->GetWorkspaceSize();
    uniqueExecutor.ReleaseTo(executor);
    return ACLNN_SUCCESS;
}

extern "C" aclnnStatus aclnnAddCustom(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    aclrtStream stream)
{
    L2_DFX_PHASE_2(aclnnAddCustom);
    return CommonOpExecutorRun(workspace, workspaceSize, executor, stream);
}
