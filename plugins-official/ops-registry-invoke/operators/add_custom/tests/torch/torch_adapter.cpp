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
 * @file torch_adapter.cpp
 * @brief PyTorch 适配层 - ACLNN 两段式调用 + PyTorch 算子注册 (add_custom)
 *
 * 两段式调用架构：
 *   - 主线程：分配所有内存（输出 tensor + workspace tensor）+ GetWorkspace
 *   - lambda：执行算子，通过 OpCommand 入 queue
 *
 * 支持广播：输入 shape 可不同，输出为 broadcast 后的 shape。
 *
 * 编译：通过 CMake 构建（见 CMakeLists.txt）
 * 使用：
 *   import torch
 *   torch.ops.load_library("libtorch_adapter.so")
 *   x = torch.randn(2, 3, device="npu")
 *   y = torch.randn(2, 3, device="npu")
 *   z = torch.ops.add_custom.forward(x, y)
 */

#include <vector>
#include <algorithm>

#include <ATen/Operators.h>
#include <torch/all.h>
#include <torch/library.h>

#include "acl/acl.h"
#include "aclnn_add_custom.h"
#include "torch_npu/csrc/core/npu/NPUStream.h"
#include "torch_npu/csrc/framework/OpCommand.h"

#ifndef ACLNN_STATUS_DEFINED
typedef int aclnnStatus;
#define ACLNN_STATUS_DEFINED
#endif

namespace {

// ============================================================================
// 辅助函数：NumPy 风格广播 shape 计算
// ============================================================================

std::vector<int64_t> BroadcastShape(const std::vector<int64_t>& s1,
                                     const std::vector<int64_t>& s2) {
    std::vector<int64_t> out;
    int64_t i = static_cast<int64_t>(s1.size()) - 1;
    int64_t j = static_cast<int64_t>(s2.size()) - 1;
    while (i >= 0 || j >= 0) {
        int64_t d1 = (i >= 0) ? s1[i] : 1;
        int64_t d2 = (j >= 0) ? s2[j] : 1;
        if (d1 != d2 && d1 != 1 && d2 != 1) {
            // 广播不兼容，返回空
            return {};
        }
        out.insert(out.begin(), std::max(d1, d2));
        i--;
        j--;
    }
    return out;
}

// ============================================================================
// PyTorch c10::ScalarType -> CANN aclDataType 映射
// ============================================================================

aclDataType ScalarTypeToAclDType(c10::ScalarType st) {
    switch (st) {
        case c10::ScalarType::Half:    return ACL_FLOAT16;
        case c10::ScalarType::Float:   return ACL_FLOAT;
        case c10::ScalarType::BFloat16:return ACL_BF16;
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
    if (shape.empty()) {
        // rank=0 标量：shape 为空，需要特殊处理
        // aclCreateTensor 要求 nDims >= 0
        int64_t ndim = 0;
        aclTensor* tensor = aclCreateTensor(
            nullptr, ndim, dtype,
            nullptr, 0, ACL_FORMAT_ND,
            nullptr, 0,
            const_cast<void*>(data_ptr)
        );
        return tensor;
    }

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
// Workspace 封装（不包含内存指针，内存由 PyTorch tensor 管理）
// ============================================================================

struct OpWorkspace {
    uint64_t workspace_size = 0;
    aclOpExecutor* executor = nullptr;
    aclTensor* x1_acl = nullptr;
    aclTensor* x2_acl = nullptr;
    aclTensor* output_acl = nullptr;

    ~OpWorkspace() {
        if (x1_acl) { aclDestroyTensor(x1_acl); x1_acl = nullptr; }
        if (x2_acl) { aclDestroyTensor(x2_acl); x2_acl = nullptr; }
        if (output_acl) { aclDestroyTensor(output_acl); output_acl = nullptr; }
        executor = nullptr;
    }
};

OpWorkspace* OpGetWorkspace(const void* x1_ptr,
                            const void* x2_ptr,
                            void* output_ptr,
                            const std::vector<int64_t>& x1_shape,
                            const std::vector<int64_t>& x2_shape,
                            const std::vector<int64_t>& out_shape,
                            aclDataType dtype) {
    auto ws = new OpWorkspace();
    ws->x1_acl = CreateAclTensor(x1_ptr, x1_shape, dtype);
    ws->x2_acl = CreateAclTensor(x2_ptr, x2_shape, dtype);
    ws->output_acl = CreateAclTensor(output_ptr, out_shape, dtype);

    if (!ws->x1_acl || !ws->x2_acl || !ws->output_acl) {
        TORCH_CHECK(false, "OpGetWorkspace: CreateAclTensor failed");
        delete ws;
        return nullptr;
    }

    aclnnStatus status = aclnnAddCustomGetWorkspaceSize(
        ws->x1_acl, ws->x2_acl, ws->output_acl,
        &ws->workspace_size, &ws->executor);

    if (status != ACL_SUCCESS) {
        TORCH_CHECK(false, "OpGetWorkspace: GetWorkspaceSize failed, aclnnStatus=", status);
        delete ws;
        return nullptr;
    }

    return ws;
}

aclnnStatus OpExecute(OpWorkspace* ws, void* workspace_ptr, aclrtStream stream) {
    if (!ws || !ws->executor) {
        return ACL_ERROR_INVALID_PARAM;
    }
    return aclnnAddCustom(workspace_ptr, ws->workspace_size, ws->executor, stream);
}

} // anonymous namespace

// ============================================================================
// Meta 函数：形状推导（支持广播）
// ============================================================================

static torch::Tensor forward_meta(const torch::Tensor& x1, const torch::Tensor& x2) {
    TORCH_CHECK(x1.scalar_type() == x2.scalar_type(),
                "forward: dtypes must match, got ", x1.scalar_type(), " vs ", x2.scalar_type());

    auto x1_sizes = x1.sizes().vec();
    auto x2_sizes = x2.sizes().vec();
    auto out_shape = BroadcastShape(x1_sizes, x2_sizes);

    TORCH_CHECK(!out_shape.empty(),
                "forward: shapes are not broadcastable, got ",
                x1_sizes, " vs ", x2_sizes);

    return torch::empty(out_shape, x1.options());
}

// ============================================================================
// NPU 实现：OpCommand + lambda 入 queue
// ============================================================================

static torch::Tensor forward_npu(const torch::Tensor& x1, const torch::Tensor& x2) {
    auto x1_contig = x1.contiguous();
    auto x2_contig = x2.contiguous();

    auto x1_shape = x1_contig.sizes().vec();
    auto x2_shape = x2_contig.sizes().vec();
    auto out_shape = BroadcastShape(x1_shape, x2_shape);

    TORCH_CHECK(!out_shape.empty(),
                "forward: shapes are not broadcastable");

    auto dtype = ScalarTypeToAclDType(x1.scalar_type());

    // 创建输出 tensor（NPU 设备内存）
    auto z = torch::empty(out_shape, x1.options()).contiguous();

    OpWorkspace* ws = OpGetWorkspace(
        x1_contig.data_ptr(), x2_contig.data_ptr(), z.data_ptr(),
        x1_shape, x2_shape, out_shape, dtype);

    TORCH_CHECK(ws != nullptr, "OpGetWorkspace returned null (see above for details)");

    torch::Tensor workspace_tensor;
    void* workspace_ptr = nullptr;
    if (ws->workspace_size > 0) {
        workspace_tensor = torch::empty({static_cast<int64_t>(ws->workspace_size)},
                                        torch::dtype(torch::kByte).device(x1.device()));
        workspace_ptr = workspace_tensor.data_ptr();
    }

    auto acl_stream = c10_npu::getCurrentNPUStream().stream(false);

    auto acl_call = [ws, workspace_ptr, acl_stream]() -> int {
        aclnnStatus status = OpExecute(ws, workspace_ptr, acl_stream);
        delete ws;
        return status == ACL_SUCCESS ? 0 : 1;
    };

    at_npu::native::OpCommand::RunOpApiV2("ascendc_add_custom", acl_call);

    return z;
}

// ============================================================================
// PyTorch 算子注册
// ============================================================================

TORCH_LIBRARY_FRAGMENT(add_custom, m) {
    m.def("forward(Tensor x1, Tensor x2) -> Tensor");
}

TORCH_LIBRARY_IMPL(add_custom, Meta, m) {
    m.impl("forward", forward_meta);
}

TORCH_LIBRARY_IMPL(add_custom, PrivateUse1, m) {
    m.impl("forward", forward_npu);
}
