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
std::vector<at::Tensor> apply_adam_wv2(at::Tensor &var_ref, at::Tensor &m_ref, at::Tensor &v_ref, at::Tensor &grad,
                                       at::Tensor &step, at::Tensor max_grad_norm_ref,
                                       float lr, float beta1, float beta2,
                                       float weight_decay, float eps, bool amsgrad, bool maximize)
{
     EXEC_NPU_CMD(aclnnApplyAdamWV2, var_ref, m_ref, v_ref, grad, step, max_grad_norm_ref,
                    lr, beta1, beta2, weight_decay, eps, amsgrad, maximize);

    std::vector<at::Tensor> result;
    // 根据输入准备输出张量
    if (amsgrad) {
        result = {var_ref, m_ref, v_ref, max_grad_norm_ref};
    } else {
        result = {var_ref, m_ref, v_ref};
    }
    return result;
}


PYBIND11_MODULE(kernel_gen_ops, m) {
    m.doc() = "Python bindings for kernel_gen_ops";
    m.def("apply_adam_wv2", &apply_adam_wv2, "ApplyAdamWV2 optimizer operation");
}