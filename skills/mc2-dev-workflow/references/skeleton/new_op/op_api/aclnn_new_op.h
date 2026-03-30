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
  * \file aclnn_new_op.h
  * \brief
  */

#ifndef OP_API_INC_NEW_OP_
#define OP_API_INC_NEW_OP_

#include <string>

#include "aclnn/aclnn_base.h"
#include "aclnn_util.h"
#include "hccl/hccl_types.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @ingroup AscendCANN
 * @brief TODO: 添加函数简要说明
 *
 * @param input TODO: 添加参数说明
 * @param output TODO: 添加参数说明
 * @param workspaceSize TODO: 添加参数说明
 * @param executor TODO: 添加参数说明
 * @return ACLNN_SUCCESS: 成功；ACLNN_ERR_PARAM_NULLPTR: 输入参数为空指针；ACLNN_ERR_PARAM_INVALID: 输入参数无效
 */
aclnnStatus aclnnNewOpGetWorkspaceSize(
    const aclTensor* input,
    aclTensor* output,
    uint64_t* workspaceSize,
    aclOpExecutor** executor);

/**
 * @ingroup AscendCANN
 * @brief TODO: 添加函数简要说明
 *
 * @param workspace TODO: 添加参数说明
 * @param workspaceSize TODO: 添加参数说明
 * @param executor TODO: 添加参数说明
 * @param stream TODO: 添加参数说明
 * @return ACLNN_SUCCESS: 成功；ACLNN_ERR_PARAM_NULLPTR: 输入参数为空指针；ACLNN_ERR_PARAM_INVALID: 输入参数无效
 */
aclnnStatus aclnnNewOp(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    aclrtStream stream);

#ifdef __cplusplus
}
#endif

#endif // OP_API_INC_NEW_OP_
