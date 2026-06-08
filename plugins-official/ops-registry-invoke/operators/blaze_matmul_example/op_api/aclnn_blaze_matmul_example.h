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
 * @file aclnn_blaze_matmul_example.h
 * @brief ACLNN L2 API 接口声明 - 矩阵乘法算子
 *
 * ACLNN 接口采用两段式设计：
 * - GetWorkspaceSize: 计算 workspace 大小，创建执行器
 * - aclnn{Op}: 执行计算
 *
 * 文件命名规范：
 * - L2 API: aclnn_{op}.h/cpp
 * - L0 API: {op}.h/cpp
 */

#ifndef ACLNN_BLAZE_MATMUL_EXAMPLE_H_
#define ACLNN_BLAZE_MATMUL_EXAMPLE_H_

#include "aclnn/aclnn_base.h"

#ifndef ACLNN_API
#define ACLNN_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief 计算执行 aclnnBlazeMatmulExample 所需的 workspace 大小
 * @param x1 [in] 输入张量 A, shape=(...,M,K)
 * @param x2 [in] 输入张量 B, shape=(...,K,N)
 * @param transposeA [in] 是否转置 A (当前仅支持 false)
 * @param transposeB [in] 是否转置 B (当前仅支持 true)
 * @param out [in] 输出张量 C, shape=(...,M,N)
 * @param workspaceSize [out] 返回所需 workspace 大小
 * @param executor [out] 返回执行器
 * @return aclnnStatus 状态码
 */
ACLNN_API aclnnStatus aclnnBlazeMatmulExampleGetWorkspaceSize(
    const aclTensor *x1,
    const aclTensor *x2,
    bool transposeA,
    bool transposeB,
    const aclTensor *out,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);

/**
 * @brief 执行 BlazeMatmulExample 算子计算
 * @param workspace [in] workspace 内存地址
 * @param workspaceSize [in] workspace 大小
 * @param executor [in] 执行器
 * @param stream [in] ACL 流
 * @return aclnnStatus 状态码
 */
ACLNN_API aclnnStatus aclnnBlazeMatmulExample(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    aclrtStream stream);

#ifdef __cplusplus
}
#endif

#endif