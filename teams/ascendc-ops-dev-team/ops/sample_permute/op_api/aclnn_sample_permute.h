/**
 * @file aclnn_sample_permute.h
 * @brief ACLNN L2 API for SamplePermuteCustom operator
 *
 * Two-phase API:
 * - aclnnSamplePermuteCustomGetWorkspaceSize: compute workspace size, create executor
 * - aclnnSamplePermuteCustom: execute computation
 */

#ifndef ACLNN_SAMPLE_PERMUTE_H_
#define ACLNN_SAMPLE_PERMUTE_H_

#include "aclnn/aclnn_base.h"

#ifndef ACLNN_API
#define ACLNN_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Compute workspace size for aclnnSamplePermuteCustom
 * @param x [in] input tensor [m, n], dtype float32 or bfloat16
 * @param y [in] output tensor [n, m], dtype uint8
 * @param workspaceSize [out] required workspace size
 * @param executor [out] executor handle
 * @return aclnnStatus
 */
ACLNN_API aclnnStatus aclnnSamplePermuteCustomGetWorkspaceSize(
    const aclTensor *x,
    const aclTensor *y,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);

/**
 * @brief Execute SamplePermuteCustom computation
 * @param workspace [in] workspace memory
 * @param workspaceSize [in] workspace size
 * @param executor [in] executor handle
 * @param stream [in] ACL stream
 * @return aclnnStatus
 */
ACLNN_API aclnnStatus aclnnSamplePermuteCustom(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    aclrtStream stream);

#ifdef __cplusplus
}
#endif

#endif // ACLNN_SAMPLE_PERMUTE_H_
