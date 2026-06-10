/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * PyTorch 适配层 — quant_matmul_gelu_example
 *
 * ACLNN 两段式调用 + TORCH_LIBRARY 注册
 * 输入: x1(M,K) int8, x2(N,K) int8, scale(N) float, pertoken(M) float, bias(N) bf16
 * 输出: y(M,N) bf16
 */

#include <torch/extension.h>
#include <torch_npu/csrc/core/npu/OpCommand.h>
#include "aclnn_quant_matmul_gelu_example.h"

at::Tensor quant_matmul_gelu_example_op(
    const at::Tensor& x1,
    const at::Tensor& x2,
    const at::Tensor& scale,
    const at::Tensor& pertoken_scale,
    const at::Tensor& bias,
    at::Tensor& out) {

    at_npu::native::OpCommand cmd;
    cmd.Name("quant_matmul_gelu_example");

    aclTensor* acl_x1 = at_npu::native::aclOpExecutor::ConvertToAclTensor(x1);
    aclTensor* acl_x2 = at_npu::native::aclOpExecutor::ConvertToAclTensor(x2);
    aclTensor* acl_scale = at_npu::native::aclOpExecutor::ConvertToAclTensor(scale);
    aclTensor* acl_pertoken = at_npu::native::aclOpExecutor::ConvertToAclTensor(pertoken_scale);
    aclTensor* acl_bias = at_npu::native::aclOpExecutor::ConvertToAclTensor(bias);
    aclTensor* acl_out = at_npu::native::aclOpExecutor::ConvertToAclTensor(out);

    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    auto ret = aclnnQuantMatmulGeluExampleGetWorkspaceSize(
        acl_x1, acl_x2, acl_scale, acl_pertoken, acl_bias, acl_out,
        &workspaceSize, &executor);

    TORCH_CHECK(ret == ACLNN_SUCCESS, "aclnnQuantMatmulGeluExampleGetWorkspaceSize failed: ", ret);

    at_npu::native::AclOpExecutor::ExecuteCommand(
        cmd, workspaceSize, executor,
        {acl_x1, acl_x2, acl_scale, acl_pertoken, acl_bias},
        {acl_out});

    return out;
}

TORCH_LIBRARY(npu, m) {
    m.def("quant_matmul_gelu_example(Tensor x1, Tensor x2, Tensor scale, Tensor pertoken_scale, Tensor bias, Tensor(a!) out) -> Tensor(a!)");
}

TORCH_LIBRARY_IMPL(npu, PrivateUse1, m) {
    m.impl("quant_matmul_gelu_example", &quant_matmul_gelu_example_op);
}