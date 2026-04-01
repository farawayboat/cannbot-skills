/**
 * @file aclnn_add_rms_norm.cpp
 * @brief ACLNN L2 API implementation for AddRmsNorm
 */

#include "aclnn_add_rms_norm.h"
#include "add_rms_norm.h"
#include "aclnn_kernels/contiguous.h"
#include "aclnn_kernels/common/op_error_check.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/common_types.h"
#include "opdev/data_type_utils.h"
#include "opdev/make_op_executor.h"
#include "opdev/platform.h"

using namespace op;

#define ACLNN_MAX_SHAPE_RANK 8

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_FLOAT, DataType::DT_FLOAT16, DataType::DT_BF16
};

static bool HasEmptyTensor(const aclTensor* x1, const aclTensor* x2)
{
    return x1->IsEmpty() || x2->IsEmpty();
}

static bool CheckNotNull(const aclTensor* x1, const aclTensor* x2,
                          const aclTensor* gamma,
                          const aclTensor* y, const aclTensor* rstd, const aclTensor* x)
{
    OP_CHECK_NULL(x1, return false);
    OP_CHECK_NULL(x2, return false);
    OP_CHECK_NULL(gamma, return false);
    OP_CHECK_NULL(y, return false);
    OP_CHECK_NULL(rstd, return false);
    OP_CHECK_NULL(x, return false);
    return true;
}

static bool CheckDtypeValid(const aclTensor* x1, const aclTensor* x2,
                              const aclTensor* gamma,
                              const aclTensor* y, const aclTensor* rstd, const aclTensor* x)
{
    OP_CHECK_DTYPE_NOT_MATCH(x1, x2->GetDataType(), return false);
    OP_CHECK_DTYPE_NOT_MATCH(gamma, x1->GetDataType(), return false);
    OP_CHECK_DTYPE_NOT_MATCH(y, x1->GetDataType(), return false);
    // rstd is always float32, no need to check against input dtype
    OP_CHECK_DTYPE_NOT_MATCH(x, x1->GetDataType(), return false);

    if (!CheckType(x1->GetDataType(), AICORE_DTYPE_SUPPORT_LIST)) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
                "Dtype not supported: dtype=%d. Supported: FLOAT, FLOAT16, BF16.",
                static_cast<int>(x1->GetDataType()));
        return false;
    }
    return true;
}

static bool CheckShape(const aclTensor* x1, const aclTensor* x2,
                        const aclTensor* gamma,
                        const aclTensor* y, const aclTensor* rstd, const aclTensor* x)
{
    OP_CHECK_MAX_DIM(x1, ACLNN_MAX_SHAPE_RANK, return false);
    OP_CHECK_MAX_DIM(x2, ACLNN_MAX_SHAPE_RANK, return false);
    OP_CHECK_MAX_DIM(y, ACLNN_MAX_SHAPE_RANK, return false);
    OP_CHECK_MAX_DIM(x, ACLNN_MAX_SHAPE_RANK, return false);
    return true;
}

static aclnnStatus CheckParams(const aclTensor* x1, const aclTensor* x2,
                                 const aclTensor* gamma,
                                 const aclTensor* y, const aclTensor* rstd, const aclTensor* x)
{
    if (!CheckNotNull(x1, x2, gamma, y, rstd, x)) {
        OP_LOGE(ACLNN_ERR_PARAM_NULLPTR, "CheckNotNull failed");
        return ACLNN_ERR_PARAM_NULLPTR;
    }
    if (!CheckDtypeValid(x1, x2, gamma, y, rstd, x)) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "CheckDtypeValid failed");
        return ACLNN_ERR_PARAM_INVALID;
    }
    if (!CheckShape(x1, x2, gamma, y, rstd, x)) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "CheckShape failed");
        return ACLNN_ERR_PARAM_INVALID;
    }
    return ACLNN_SUCCESS;
}

extern "C" aclnnStatus aclnnAddRmsNormCustomGetWorkspaceSize(
    const aclTensor* x1,
    const aclTensor* x2,
    const aclTensor* gamma,
    double epsilon,
    const aclTensor* y,
    const aclTensor* rstd,
    const aclTensor* x,
    uint64_t* workspaceSize,
    aclOpExecutor** executor)
{
    auto uniqueExecutor = CREATE_EXECUTOR();
    CHECK_RET(uniqueExecutor.get() != nullptr, ACLNN_ERR_INNER_CREATE_EXECUTOR);

    auto ret = CheckParams(x1, x2, gamma, y, rstd, x);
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

    auto gammaContiguous = l0op::Contiguous(gamma, uniqueExecutor.get());
    CHECK_RET(gammaContiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);

    auto result = l0op::AddRmsNormCustom(x1Contiguous, x2Contiguous, gammaContiguous,
                                    static_cast<float>(epsilon), uniqueExecutor.get());
    CHECK_RET(result.first != nullptr, ACLNN_ERR_INNER_NULLPTR);

    auto viewCopyY = l0op::ViewCopy(result.first, y, uniqueExecutor.get());
    CHECK_RET(viewCopyY != nullptr, ACLNN_ERR_INNER_NULLPTR);

    // rstd is computed internally by the kernel and written to the rstd output tensor
    // The L0 op handles rstd allocation internally

    auto viewCopyX = l0op::ViewCopy(result.second, x, uniqueExecutor.get());
    CHECK_RET(viewCopyX != nullptr, ACLNN_ERR_INNER_NULLPTR);

    *workspaceSize = uniqueExecutor->GetWorkspaceSize();
    uniqueExecutor.ReleaseTo(executor);
    return ACLNN_SUCCESS;
}

extern "C" aclnnStatus aclnnAddRmsNormCustom(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    aclrtStream stream)
{
    return CommonOpExecutorRun(workspace, workspaceSize, executor, stream);
}
