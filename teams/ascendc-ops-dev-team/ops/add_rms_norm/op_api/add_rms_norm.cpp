/**
 * @file add_rms_norm.cpp
 * @brief ACLNN L0 API implementation for AddRmsNormCustom
 */

#include "add_rms_norm.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/shape_utils.h"
#include "opdev/make_op_executor.h"

using namespace op;

namespace l0op {

OP_TYPE_REGISTER(AddRmsNormCustom);

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_FLOAT, DataType::DT_FLOAT16, DataType::DT_BF16
};

static bool IsAiCoreSupport(const aclTensor* x1)
{
    return CheckType(x1->GetDataType(), AICORE_DTYPE_SUPPORT_LIST);
}

static const aclTensor* AddRmsNormCustomAiCore(const aclTensor* x1, const aclTensor* x2,
                                           const aclTensor* gamma,
                                           const aclScalar* epsilonScalar,
                                           const aclTensor* outY, const aclTensor* outRstd,
                                           const aclTensor* outX,
                                           aclOpExecutor* executor)
{
    auto ret = ADD_TO_LAUNCHER_LIST_AICORE(AddRmsNormCustom,
        OP_INPUT(x1, x2, gamma), OP_OUTPUT(outY, outRstd, outX), OP_ATTR(epsilonScalar));
    OP_CHECK(
        ret == ACLNN_SUCCESS,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "AddRmsNormCustomAiCore failed."),
        return nullptr);
    return outY;
}

std::pair<const aclTensor*, const aclTensor*> AddRmsNormCustom(
    const aclTensor* x1,
    const aclTensor* x2,
    const aclTensor* gamma,
    float epsilon,
    aclOpExecutor* executor)
{
    if (!IsAiCoreSupport(x1)) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
                "AddRmsNormCustom not supported: dtype=%d.",
                static_cast<int>(x1->GetDataType()));
        return {nullptr, nullptr};
    }

    Shape outShape = x1->GetViewShape();

    const aclTensor* outY = executor->AllocTensor(outShape, x1->GetDataType());
    const aclTensor* outX = executor->AllocTensor(outShape, x1->GetDataType());

    // rstd shape: same as input but last dim = 1
    Shape rstdShape = outShape;
    if (rstdShape.GetDimNum() > 0) {
        rstdShape.SetDim(rstdShape.GetDimNum() - 1, 1);
    }
    const aclTensor* outRstd = executor->AllocTensor(rstdShape, DataType::DT_FLOAT);

    // Create aclScalar for epsilon attribute
    aclScalar* epsilonScalar = aclCreateScalar(&epsilon, ACL_FLOAT);

    auto result = AddRmsNormCustomAiCore(x1, x2, gamma, epsilonScalar, outY, outRstd, outX, executor);
    if (result == nullptr) {
        return {nullptr, nullptr};
    }

    return {outY, outX};
}

} // namespace l0op
