/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include <torch/extension.h>
#include <torch/library.h>
#include "ops.h"

namespace {

// [MODIFY] 注册算子签名 - add_custom → <your_op>_custom
TORCH_LIBRARY_FRAGMENT(npu, m)
{
    m.def("add_custom(Tensor x1, Tensor x2) -> Tensor");
}

// [MODIFY] 绑定实现 - add_custom_host → <your_op>_custom_host
TORCH_LIBRARY_IMPL(npu, PrivateUse1, m)
{
    m.impl("add_custom", TORCH_FN(ascend_kernel::add_custom_host));
}

} // namespace
