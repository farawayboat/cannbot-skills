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
at::Tensor custom_pybind_api(at::Tensor &add_0_input0, at::Tensor &add_0_input1, at::Tensor &mult_0_input1, at::Tensor &mult_1_input1, at::Tensor &mult_2_input1)
{
        
    // 获取所需维度
    int64_t dim0 = add_0_input0.size(0);
    int64_t dim2 = add_0_input0.size(2);

    // 创建与 add_0_input0 相同 dtype 和 device 的空张量
    at::Tensor result = torch::empty({dim0, dim2}, add_0_input0.options());

    EXEC_NPU_CMD(aclnnCustomOp, add_0_input0, add_0_input1, mult_0_input1,mult_1_input1, mult_2_input1, result);
    return result;
}


PYBIND11_MODULE(kernel_gen_ops, m) {
    m.doc() = "Python bindings for kernel_gen_ops";
    m.def("custom_pybind_api", &custom_pybind_api, "");
}