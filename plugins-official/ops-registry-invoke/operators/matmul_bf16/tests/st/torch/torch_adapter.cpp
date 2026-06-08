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
 * @brief PyTorch 适配层 - ACLNN 两段式调用 + PyTorch 算子注册 (matmul_bf16)
 *
 * ACLNN 接口:
 *   aclnnMatmulBf16GetWorkspaceSize(x1, x2, transposeA, transposeB, out, workspaceSize, executor)
 *   aclnnMatmulBf16(workspace, workspaceSize, executor, stream)
 *
 * transB=true (默认，唯一支持路径):
 *   数学运算: C = A × x2 (标准矩阵乘法)
 *   数据布局: x2 使用 DNExt (列主序) 布局, 由 ACLNN/Kernel 内部 l0op::Transpose 适配
 *   适配层: 直接传递原始 x2 数据 + transB=true 标志, 不做额外转置
 *
 * transB=false (已知限制，不支持):
 *   仅用于路由验证，期望 ACLNN 返回错误
 *
 * 编译: 通过 CMake 构建 (见 CMakeLists.txt)
 * 使用:
 *   import torch
 *   torch.ops.load_library("libtorch_adapter.so")
 *   x1 = torch.randn(M, K, dtype=torch.bfloat16, device="npu")
 *   x2 = torch.randn(K, N, dtype=torch.bfloat16, device="npu")
 *   y = torch.ops.matmul_bf16.forward(x1, x2)  # transB=true by default
 */

#include <vector>

#include <ATen/Operators.h>
#include <torch/all.h>
#include <torch/library.h>

#include "acl/acl.h"
#include "aclnn_matmul_bf16.h"
#include "torch_npu/csrc/core/npu/NPUStream.h"
#include "torch_npu/csrc/framework/OpCommand.h"

#ifndef ACLNN_STATUS_DEFINED
typedef int aclnnStatus;
#define ACLNN_STATUS_DEFINED
#endif

namespace {

// ============================================================================
// PyTorch c10::ScalarType -> CANN aclDataType 映射
// ============================================================================

aclDataType ScalarTypeToAclDType(c10::ScalarType st) {
    switch (st) {
        case c10::ScalarType::Byte:    return ACL_UINT8;
        case c10::ScalarType::Char:    return ACL_INT8;
        case c10::ScalarType::Int:     return ACL_INT32;
        case c10::ScalarType::Long:    return ACL_INT64;
        case c10::ScalarType::Half:    return ACL_FLOAT16;
        case c10::ScalarType::Float:   return ACL_FLOAT;
        case c10::ScalarType::Double:  return ACL_DOUBLE;
        case c10::ScalarType::Bool:    return ACL_BOOL;
        case c10::ScalarType::BFloat16:return ACL_BF16;
        default: return ACL_DT_UNDEFINED;
    }
}

// ============================================================================
// 辅助函数: 从裸指针创建 aclTensor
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
// Workspace 封装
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
                             const std::vector<int64_t>& output_shape,
                             aclDataType dtype,
                             bool transpose_a,
                             bool transpose_b) {
    auto ws = new OpWorkspace();
    ws->x1_acl = CreateAclTensor(x1_ptr, x1_shape, dtype);
    ws->x2_acl = CreateAclTensor(x2_ptr, x2_shape, dtype);
    ws->output_acl = CreateAclTensor(output_ptr, output_shape, dtype);

    if (!ws->x1_acl || !ws->x2_acl || !ws->output_acl) {
        TORCH_CHECK(false, "OpGetWorkspace: CreateAclTensor failed, "
                    "x1=", (ws->x1_acl ? "ok" : "null"),
                    ", x2=", (ws->x2_acl ? "ok" : "null"),
                    ", out=", (ws->output_acl ? "ok" : "null"));
        delete ws;
        return nullptr;
    }

    aclnnStatus status = aclnnMatmulBf16GetWorkspaceSize(
        ws->x1_acl, ws->x2_acl, transpose_a, transpose_b,
        ws->output_acl, &ws->workspace_size, &ws->executor);

    if (status != ACL_SUCCESS) {
        TORCH_CHECK(false, "OpGetWorkspace: GetWorkspaceSize failed, aclnnStatus=", status,
                    ", transA=", transpose_a, ", transB=", transpose_b);
        delete ws;
        return nullptr;
    }

    return ws;
}

aclnnStatus OpExecute(OpWorkspace* ws, void* workspace_ptr, aclrtStream stream) {
    if (!ws || !ws->executor) {
        return ACL_ERROR_INVALID_PARAM;
    }
    return aclnnMatmulBf16(workspace_ptr, ws->workspace_size, ws->executor, stream);
}

} // anonymous namespace

// ============================================================================
// Meta 函数: 形状推导
// ============================================================================

static torch::Tensor forward_meta(const torch::Tensor& x1, const torch::Tensor& x2,
                                   bool transpose_a, bool transpose_b) {
    auto x1_sizes = x1.sizes().vec();
    auto x2_sizes = x2.sizes().vec();

bool is_3d = (x1.dim() == 3);
    int64_t M, K_x1, N;

    if (is_3d) {
        // x1: [B, M, K], x2: [B, K, N] (transB=true 或 transB=false 时均为 [B, K, N])
        M = x1_sizes[x1.dim() - 2];
        K_x1 = x1_sizes[x1.dim() - 1];
        // 不再对 x2 转置，N 直接取 x2 最后一维
        N = x2_sizes[x2.dim() - 1];
    } else {
        // x1: [M, K], x2: [K, N] (transB=true 或 transB=false 时均为 [K, N])
        M = x1_sizes[0];
        K_x1 = x1_sizes[1];
        // 不再对 x2 转置，N 直接取 x2 最后一维
        N = x2_sizes[x2.dim() - 1];
    }

    std::vector<int64_t> out_shape;
    if (is_3d) {
        int64_t B = x1_sizes[0];
        out_shape = {B, M, N};
    } else {
        out_shape = {M, N};
    }

    return torch::empty(out_shape, x1.options());
}

// ============================================================================
// NPU 实现
// ============================================================================

static torch::Tensor forward_npu(const torch::Tensor& x1, const torch::Tensor& x2,
                                  bool transpose_a, bool transpose_b) {
    auto x1_contig = x1.contiguous();

    torch::Tensor x2_for_aclnn;
    std::vector<int64_t> x2_aclnn_shape;

    // [修复] 不对 x2 做额外转置 — C++ 测试已验证直接传原始 x2 + transB=true 可正确工作
    // DNExt 列主序适配由 ACLNN/Kernel 内部 L0 层 l0op::Transpose 完成
    // adapter 层只负责传递原始数据 + transB 标志
    x2_for_aclnn = x2.contiguous();
    x2_aclnn_shape = x2_for_aclnn.sizes().vec();

    // 推导输出 shape — 不再对 x2 转置，N 直接取 x2 最后一维
    bool is_3d = (x1.dim() == 3);
    int64_t M = is_3d ? x1_contig.size(-2) : x1_contig.size(0);
    int64_t N = x2_for_aclnn.size(-1);

    std::vector<int64_t> output_shape;
    if (is_3d) {
        output_shape = {x1_contig.size(0), M, N};
    } else {
        output_shape = {M, N};
    }

    auto z = torch::empty(output_shape, x1.options()).contiguous();

    auto dtype = ScalarTypeToAclDType(x1.scalar_type());
    auto x1_shape = x1_contig.sizes().vec();

    OpWorkspace* ws = OpGetWorkspace(
        x1_contig.data_ptr(), x2_for_aclnn.data_ptr(), z.data_ptr(),
        x1_shape, x2_aclnn_shape, output_shape,
        dtype, transpose_a, transpose_b);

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

    at_npu::native::OpCommand::RunOpApiV2("ascendc_matmul_bf16", acl_call);

    return z;
}

// ============================================================================
// PyTorch 算子注册
// ============================================================================

TORCH_LIBRARY_FRAGMENT(matmul_bf16, m) {
    m.def("forward(Tensor x1, Tensor x2, bool transpose_a=False, bool transpose_b=True) -> Tensor");
}

TORCH_LIBRARY_IMPL(matmul_bf16, Meta, m) {
    m.impl("forward", forward_meta);
}

TORCH_LIBRARY_IMPL(matmul_bf16, PrivateUse1, m) {
    m.impl("forward", forward_npu);
}