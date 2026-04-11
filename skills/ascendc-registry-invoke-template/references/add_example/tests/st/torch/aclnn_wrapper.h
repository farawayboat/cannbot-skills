/**
 * @file aclnn_wrapper.h
 * @brief ACLNN 两段式调用封装 - 头文件
 *
 * 将 ACLNN 两段式接口封装为统一函数，供 PyTorch 适配层调用。
 */

#ifndef ACLNN_WRAPPER_H
#define ACLNN_WRAPPER_H

#include <cstdint>
#include <vector>

#include "acl/acl.h"
#include "aclnn/acl_meta.h"

#ifndef ACLNN_STATUS_DEFINED
typedef int aclnnStatus;
#define ACLNN_STATUS_DEFINED
#endif

namespace aclnn_wrapper {

// 将 PyTorch at::ScalarType 的整数值映射为 aclDataType
// at::ScalarType: Byte=0, Char=1, Short=2, Int=3, Long=4, Half=5, Float=6, Double=7, Bool=11
aclDataType ScalarTypeToAclDType(int scalar_type);

aclTensor* CreateAclTensor(const void* data_ptr,
                           const std::vector<int64_t>& shape,
                           aclDataType dtype);

// 执行算子：通过 ACLNN 两段式接口在 NPU 上执行
aclnnStatus AddExampleExecute(const void* x1_ptr,
                              const void* x2_ptr,
                              void* output_ptr,
                              const std::vector<int64_t>& shape,
                              aclDataType dtype,
                              aclrtStream stream);

} // namespace aclnn_wrapper

#endif // ACLNN_WRAPPER_H
