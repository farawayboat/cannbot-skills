/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include <torch/csrc/autograd/custom_function.h>
#include <torch/library.h>
#include "pytorch_npu_helper.hpp"

/**
 * register forward implementation for NPU device
 */
std::vector<at::Tensor> custom_pybind_fun(at::Tensor &grad, at::Tensor &varRef, at::Tensor &mRef,
                              at::Tensor &vRef, at::Tensor &sRef, at::Tensor &step,
                              double lr, double emaDecay, double beta1, double beta2,
                              double eps, int64_t mode, bool biasCorrection, double weightDecay)
{
    // 返回变量引用作为结果，实际上算子会原地修改这些引用
    EXEC_NPU_CMD(aclnnCustomOp, grad, varRef, mRef, vRef, sRef, step,
                 lr, emaDecay, beta1, beta2, eps, mode, biasCorrection, weightDecay);
    std::vector<at::Tensor> results = {varRef, mRef, vRef, sRef};
    return results;
}


PYBIND11_MODULE(kernel_gen_ops, m) {
    m.doc() = "Python bindings for kernel_gen_ops";
    m.def("custom_pybind_api", &custom_pybind_fun, "");
}