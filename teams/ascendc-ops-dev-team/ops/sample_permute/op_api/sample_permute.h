/**
 * @file sample_permute.h
 * @brief ACLNN L0 API declaration for SamplePermuteCustom
 */

#ifndef OP_API_INC_LEVEL0_SAMPLE_PERMUTE_H_
#define OP_API_INC_LEVEL0_SAMPLE_PERMUTE_H_

#include "opdev/op_executor.h"

namespace l0op {

const aclTensor* SamplePermuteCustom(
    const aclTensor* x,
    aclOpExecutor* executor);

} // namespace l0op

#endif // OP_API_INC_LEVEL0_SAMPLE_PERMUTE_H_
