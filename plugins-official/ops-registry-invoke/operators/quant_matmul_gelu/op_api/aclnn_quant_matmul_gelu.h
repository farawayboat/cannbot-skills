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
 * @file aclnn_quant_matmul_gelu.h
 * @brief ACLNN L2 API 接口声明 - quant_matmul + gelu 融合算子
 *
 * out = gelu( (x1 @ x2^T) * scale[n] * pertoken_scale[m] + bias[n] )
 *   - x1[m, k]            int8
 *   - x2[n, k]            int8     (转置语义)
 *   - scale[n]            float32  (perchannel)
 *   - pertoken_scale[m]   float    (pertoken)
 *   - bias[n]             bfloat16 (perchannel bias)
 *   - out[m, n]           bfloat16
 *
 * ACLNN 接口采用两段式设计：
 * - GetWorkspaceSize: 计算 workspace 大小，创建执行器
 * - aclnnQuantMatmulGelu: 执行计算
 */

#ifndef ACLNN_QUANT_MATMUL_GELU_H_
#define ACLNN_QUANT_MATMUL_GELU_H_

#include "aclnn/aclnn_base.h"

#ifndef ACLNN_API
#define ACLNN_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief 计算执行 aclnnQuantMatmulGelu 所需的 workspace 大小
 * @param x1 [in] 输入张量 A, dtype=int8, shape=(M,K)
 * @param x2 [in] 输入张量 B, dtype=int8, shape=(N,K) (转置语义)
 * @param scale [in] perchannel 反量化因子, dtype=float32, shape=(N)
 * @param pertokenScale [in] pertoken 反量化因子, dtype=float, shape=(M)
 * @param bias [in] perchannel bias, dtype=bfloat16, shape=(N)
 * @param out [in] 输出张量 C, dtype=bfloat16, shape=(M,N)
 * @param workspaceSize [out] 返回所需 workspace 大小
 * @param executor [out] 返回执行器
 * @return aclnnStatus 状态码
 */
ACLNN_API aclnnStatus aclnnQuantMatmulGeluGetWorkspaceSize(
    const aclTensor *x1,
    const aclTensor *x2,
    const aclTensor *scale,
    const aclTensor *pertokenScale,
    const aclTensor *bias,
    const aclTensor *out,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);

/**
 * @brief 执行 QuantMatmulGelu 算子计算
 * @param workspace [in] workspace 内存地址
 * @param workspaceSize [in] workspace 大小
 * @param executor [in] 执行器
 * @param stream [in] ACL 流
 * @return aclnnStatus 状态码
 */
ACLNN_API aclnnStatus aclnnQuantMatmulGelu(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    aclrtStream stream);

#ifdef __cplusplus
}
#endif

#endif // ACLNN_QUANT_MATMUL_GELU_H_
