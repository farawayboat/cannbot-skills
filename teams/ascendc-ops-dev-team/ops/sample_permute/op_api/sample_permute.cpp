/**
 * @file sample_permute.cpp
 * @brief ACLNN L0 API implementation for SamplePermuteCustom
 */

#include "sample_permute.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/make_op_executor.h"
#include "opdev/data_type_utils.h"

using namespace op;

namespace l0op {

OP_TYPE_REGISTER(SamplePermuteCustom);

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_FLOAT
};

static bool IsAiCoreSupport(const aclTensor* x)
{
    return CheckType(x->GetDataType(), AICORE_DTYPE_SUPPORT_LIST);
}

static const aclTensor* SamplePermuteCustomAiCore(const aclTensor* x,
                                                   const aclTensor* outY,
                                                   aclOpExecutor* executor)
{
    auto ret = ADD_TO_LAUNCHER_LIST_AICORE(SamplePermuteCustom,
        OP_INPUT(x), OP_OUTPUT(outY));
    OP_CHECK(
        ret == ACLNN_SUCCESS,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "SamplePermuteCustomAiCore failed."),
        return nullptr);
    return outY;
}

const aclTensor* SamplePermuteCustom(
    const aclTensor* x,
    aclOpExecutor* executor)
{
    if (!IsAiCoreSupport(x)) {
        return nullptr;
    }

    // Input shape [m, n] -> output shape [n, m]
    Shape inputShape = x->GetViewShape();
    int64_t m = inputShape.GetDim(0);
    int64_t n = inputShape.GetDim(1);

    Shape outShape({n, m});

    const aclTensor* outY = executor->AllocTensor(outShape, DataType::DT_UINT8);

    auto result = SamplePermuteCustomAiCore(x, outY, executor);
    if (result == nullptr) {
        return nullptr;
    }

    return outY;
}

} // namespace l0op
