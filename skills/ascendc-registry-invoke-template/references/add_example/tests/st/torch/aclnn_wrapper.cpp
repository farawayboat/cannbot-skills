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
 * @file aclnn_wrapper.cpp
 * @brief ACLNN 两段式调用封装
 *
 * 通过 ACLNN 两段式接口在 NPU 上执行算子。
 */

#include <vector>

#include "acl/acl.h"
#include "aclnn_add_example.h"
#include "aclnn_wrapper.h"

namespace aclnn_wrapper {

// ============================================================================
// 辅助函数：PyTorch at::ScalarType -> aclDataType 映射
// ============================================================================

aclDataType ScalarTypeToAclDType(int scalar_type) {
    switch (scalar_type) {
        case 0:  return ACL_UINT8;    // at::kByte
        case 1:  return ACL_INT8;     // at::kChar (int8_t)
        case 3:  return ACL_INT32;    // at::kInt
        case 4:  return ACL_INT64;    // at::kLong
        case 5:  return ACL_FLOAT16;  // at::kHalf
        case 6:  return ACL_FLOAT;    // at::kFloat
        case 7:  return ACL_DOUBLE;   // at::kDouble
        case 11: return ACL_BOOL;     // at::kBool
        default: return ACL_DT_UNDEFINED;
    }
}

// ============================================================================
// 辅助函数：从裸指针创建 aclTensor
// ============================================================================

static std::vector<int64_t> ComputeStrides(const std::vector<int64_t>& shape) {
    std::vector<int64_t> strides(shape.size(), 1);
    for (int64_t i = static_cast<int64_t>(shape.size()) - 2; i >= 0; i--) {
        strides[i] = shape[i + 1] * strides[i + 1];
    }
    return strides;
}

aclTensor* CreateAclTensor(const void* data_ptr,
                           const std::vector<int64_t>& shape,
                           aclDataType dtype) {
    auto strides = ComputeStrides(shape);

    aclTensor* tensor = aclCreateTensor(
        shape.data(),
        shape.size(),
        dtype,
        strides.data(),
        0,
        ACL_FORMAT_ND,
        shape.data(),
        shape.size(),
        const_cast<void*>(data_ptr)
    );

    return tensor;
}

// ============================================================================
// ACLNN 两段式调用
// ============================================================================

aclnnStatus AddExampleExecute(const void* x1_ptr,
                              const void* x2_ptr,
                              void* output_ptr,
                              const std::vector<int64_t>& shape,
                              aclDataType dtype,
                              aclrtStream stream) {
    aclTensor* x1_acl = CreateAclTensor(x1_ptr, shape, dtype);
    aclTensor* x2_acl = CreateAclTensor(x2_ptr, shape, dtype);
    aclTensor* out_acl = CreateAclTensor(output_ptr, shape, dtype);

    if (!x1_acl || !x2_acl || !out_acl) {
        if (x1_acl) aclDestroyTensor(x1_acl);
        if (x2_acl) aclDestroyTensor(x2_acl);
        if (out_acl) aclDestroyTensor(out_acl);
        return ACL_ERROR_INVALID_PARAM;
    }

    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    aclnnStatus status = aclnnAddExampleGetWorkspaceSize(
        x1_acl, x2_acl, out_acl, &workspaceSize, &executor);

    if (status != ACL_SUCCESS) {
        aclDestroyTensor(x1_acl);
        aclDestroyTensor(x2_acl);
        aclDestroyTensor(out_acl);
        return status;
    }

    void* workspace = nullptr;
    if (workspaceSize > 0) {
        aclError ret = aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
        if (ret != ACL_SUCCESS) {
            aclDestroyTensor(x1_acl);
            aclDestroyTensor(x2_acl);
            aclDestroyTensor(out_acl);
            return static_cast<aclnnStatus>(ret);
        }
    }

    status = aclnnAddExample(workspace, workspaceSize, executor, stream);

    // aclnnAddExample 是异步调用，必须等 stream 上的 kernel 执行完毕后
    // 才能释放 workspace 和 aclTensor
    aclrtSynchronizeStream(stream);

    if (workspace) aclrtFree(workspace);
    aclDestroyTensor(x1_acl);
    aclDestroyTensor(x2_acl);
    aclDestroyTensor(out_acl);

    return status;
}

} // namespace aclnn_wrapper
