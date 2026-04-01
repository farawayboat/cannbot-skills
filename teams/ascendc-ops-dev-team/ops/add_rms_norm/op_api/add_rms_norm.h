/**
 * @file add_rms_norm.h
 * @brief ACLNN L0 API declaration for AddRmsNormCustom
 */

#ifndef OP_API_INC_LEVEL0_ADD_RMS_NORM_H_
#define OP_API_INC_LEVEL0_ADD_RMS_NORM_H_

#include "opdev/op_executor.h"
#include <utility>

namespace l0op {

std::pair<const aclTensor*, const aclTensor*> AddRmsNormCustom(
    const aclTensor* x1,
    const aclTensor* x2,
    const aclTensor* gamma,
    float epsilon,
    aclOpExecutor* executor);

} // namespace l0op

#endif // OP_API_INC_LEVEL0_ADD_RMS_NORM_H_
