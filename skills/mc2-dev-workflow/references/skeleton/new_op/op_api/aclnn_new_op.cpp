/**
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file aclnn_new_op.cpp
 * \brief 新算子 ACLNN 接口实现
 */

#include "aclnn_new_op.h"
#include "securec.h"                         // 若涉及字符串/内存安全，可按需保留
#include "acl/acl.h"
#include "op_mc2.h"
#include "op_mc2_def.h"
#include "aclnn_kernels/common/op_error_check.h"
#include "opdev/common_types.h"
#include "opdev/op_log.h"
// #include "hccl_util.h"                    // 如涉及 HCCL 分组相关可补充
// #include ... 其他根据需求引入附加头文件

using namespace op;

#ifdef __cplusplus
extern "C" {
#endif

// 可选: 匿名namespace定义静态Dtype支持表等辅助
// namespace {
//   // 静态常量、判型辅助等
// }

extern aclnnStatus aclnnInnerNewOpGetWorkspaceSize(const aclTensor *input, aclTensor *output, uint64_t *workspaceSize,
                                                   aclOpExecutor **executor);
extern aclnnStatus aclnnInnerNewOp(void *workspace, uint64_t workspaceSize, aclOpExecutor *executor,
                                   aclrtStream stream);

aclnnStatus aclnnNewOpGetWorkspaceSize(const aclTensor *input, aclTensor *output, uint64_t *workspaceSize,
                                       aclOpExecutor **executor)
{
    OP_CHECK_NULL(input, return ACLNN_ERR_PARAM_NULLPTR);
    OP_CHECK_NULL(output, return ACLNN_ERR_PARAM_NULLPTR);
    OP_CHECK_NULL(workspaceSize, return ACLNN_ERR_PARAM_NULLPTR);
    OP_CHECK_NULL(executor, return ACLNN_ERR_PARAM_NULLPTR);
    return aclnnInnerNewOpGetWorkspaceSize(input, output, workspaceSize, executor);
}

aclnnStatus aclnnNewOp(void *workspace, uint64_t workspaceSize, aclOpExecutor *executor, aclrtStream stream)
{
    OP_CHECK_NULL(workspace, return ACLNN_ERR_PARAM_NULLPTR);
    OP_CHECK_NULL(executor, return ACLNN_ERR_PARAM_NULLPTR);
    OP_CHECK_NULL(stream, return ACLNN_ERR_PARAM_NULLPTR);
    return aclnnInnerNewOp(workspace, workspaceSize, executor, stream);
}

#ifdef __cplusplus
}
#endif


// 可选: 匿名namespace定义静态Dtype支持表等辅助
// namespace {
//   // 静态常量、判型辅助等
// }

extern aclnnStatus aclnnInnerNewOpGetWorkspaceSize(const aclTensor *input, aclTensor *output, uint64_t *workspaceSize,
                                                   aclOpExecutor **executor);
extern aclnnStatus aclnnInnerNewOp(void *workspace, uint64_t workspaceSize, aclOpExecutor *executor,
                                   aclrtStream stream);

aclnnStatus aclnnNewOpGetWorkspaceSize(const aclTensor *input, aclTensor *output, uint64_t *workspaceSize,
                                       aclOpExecutor **executor)
{
    OP_CHECK_NULL(input, return ACLNN_ERR_PARAM_NULLPTR);
    OP_CHECK_NULL(output, return ACLNN_ERR_PARAM_NULLPTR);
    OP_CHECK_NULL(workspaceSize, return ACLNN_ERR_PARAM_NULLPTR);
    OP_CHECK_NULL(executor, return ACLNN_ERR_PARAM_NULLPTR);
    return aclnnInnerNewOpGetWorkspaceSize(input, output, workspaceSize, executor);
}

aclnnStatus aclnnNewOp(void *workspace, uint64_t workspaceSize, aclOpExecutor *executor, aclrtStream stream)
{
    OP_CHECK_NULL(workspace, return ACLNN_ERR_PARAM_NULLPTR);
    OP_CHECK_NULL(executor, return ACLNN_ERR_PARAM_NULLPTR);
    OP_CHECK_NULL(stream, return ACLNN_ERR_PARAM_NULLPTR);
    return aclnnInnerNewOp(workspace, workspaceSize, executor, stream);
}

#ifdef __cplusplus
}
#endif
