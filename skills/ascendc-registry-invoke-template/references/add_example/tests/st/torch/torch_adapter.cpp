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
 * @brief PyTorch 适配层 - 将 ACLNN 两段式接口接入 PyTorch
 *
 * 架构：PyTorch Tensor (NPU) -> aclnn_wrapper -> ACLNN 两段式 -> NPU 结果
 *
 * 编译：通过 CMake 构建（见 CMakeLists.txt）
 * 使用：
 *   import torch
 *   torch.ops.load_library("libtorch_adapter.so")
 *   x = torch.randn(2, 3, device="npu")
 *   y = torch.randn(2, 3, device="npu")
 *   z = torch.ops.ascendc_st_test.add_example(x, y)
 */

#include <ATen/Operators.h>
#include <torch/all.h>
#include <torch/library.h>
#include <vector>

#include "acl/acl.h"
#include "aclnn_wrapper.h"
#include "torch_npu/csrc/core/npu/NPUStream.h"

namespace ascendc_st_test {

// ============================================================================
// Meta 函数：形状推导
// ============================================================================

static torch::Tensor add_example_meta(const torch::Tensor& x1, const torch::Tensor& x2) {
    TORCH_CHECK(x1.sizes() == x2.sizes(),
                "add_example: shapes must match, got ", x1.sizes(), " vs ", x2.sizes());
    TORCH_CHECK(x1.scalar_type() == x2.scalar_type(),
                "add_example: dtypes must match, got ", x1.scalar_type(), " vs ", x2.scalar_type());
    return torch::empty_like(x1);
}

// ============================================================================
// NPU 实现：通过 aclnn_wrapper 调用 ACLNN 两段式
// ============================================================================

static torch::Tensor add_example_npu(const torch::Tensor& x1, const torch::Tensor& x2) {
    auto z = torch::empty_like(x1).contiguous();

    auto x1_contig = x1.contiguous();
    auto x2_contig = x2.contiguous();

    auto dtype = aclnn_wrapper::ScalarTypeToAclDType(static_cast<int>(x1.scalar_type()));
    auto shape = x1.sizes().vec();

    // 必须使用 stream()（而非 stream(false)）以确保 task queue 中的待处理操作
    // 先被分发到硬件 stream，否则直接提交的 kernel 可能在这些操作之前执行，导致偶现精度错误
    auto stream = c10_npu::getCurrentNPUStream().stream();

    aclnnStatus status = aclnn_wrapper::AddExampleExecute(
        x1_contig.data_ptr(),
        x2_contig.data_ptr(),
        z.data_ptr(),
        shape,
        dtype,
        stream);

    TORCH_CHECK(status == ACL_SUCCESS,
                "aclnn_wrapper::AddExampleExecute failed with status: ", status);

    return z;
}

// ============================================================================
// PyTorch 算子注册
// ============================================================================

TORCH_LIBRARY_FRAGMENT(ascendc_st_test, m) {
    m.def("add_example(Tensor x1, Tensor x2) -> Tensor");
}

TORCH_LIBRARY_IMPL(ascendc_st_test, Meta, m) {
    m.impl("add_example", add_example_meta);
}

TORCH_LIBRARY_IMPL(ascendc_st_test, PrivateUse1, m) {
    m.impl("add_example", add_example_npu);
}

} // namespace ascendc_st_test
