/**
 * @file aclnn_add_rms_norm.h
 * @brief ACLNN L2 API for AddRmsNorm operator
 *
 * Two-phase API:
 * - aclnnAddRmsNormCustomGetWorkspaceSize: compute workspace size, create executor
 * - aclnnAddRmsNormCustom: execute computation
 */

#ifndef ACLNN_ADD_RMS_NORM_H_
#define ACLNN_ADD_RMS_NORM_H_

#include "aclnn/aclnn_base.h"

#ifndef ACLNN_API
#define ACLNN_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Compute workspace size for aclnnAddRmsNormCustom
 * @param x1 [in] input tensor 1 (residual input)
 * @param x2 [in] input tensor 2 (residual input)
 * @param gamma [in] scale weight tensor [hidden_size]
 * @param epsilon [in] epsilon for numerical stability
 * @param y [in] output tensor (normalized result)
 * @param x [in] output tensor (residual sum)
 * @param workspaceSize [out] required workspace size
 * @param executor [out] executor handle
 * @return aclnnStatus
 */
ACLNN_API aclnnStatus aclnnAddRmsNormCustomGetWorkspaceSize(
    const aclTensor *x1,
    const aclTensor *x2,
    const aclTensor *gamma,
    double epsilon,
    const aclTensor *y,
    const aclTensor *rstd,
    const aclTensor *x,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);

/**
 * @brief Execute AddRmsNorm computation
 * @param workspace [in] workspace memory
 * @param workspaceSize [in] workspace size
 * @param executor [in] executor handle
 * @param stream [in] ACL stream
 * @return aclnnStatus
 */
ACLNN_API aclnnStatus aclnnAddRmsNormCustom(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    aclrtStream stream);

#ifdef __cplusplus
}
#endif

#endif // ACLNN_ADD_RMS_NORM_H_
