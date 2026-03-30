/**
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

 /*!
  * \file fallback_new_op.cpp
  * \brief
  *
  * 本文件为可选文件，用于无 NPU 环境下的 fallback 实现
  */

#include "acl/acl.h"
#include "acl/acl_op.h"
#include "graph/types.h"
#include "graph/operator_reg.h"
#include "kernel_operator.h"
#include "new_op_proto.h"

namespace ge {
namespace impl {

class NewOpFallbackKernel : public Kernel {
public:
    NewOpFallbackKernel()
    {
        opKernelInfo_.opKernelLibPath = "";
        opKernelInfo_.opKernelLibName = "";
    }

    ~NewOpFallbackKernel() override = default;

    Status Compute(const OpDescPtr opDescPtr, const std::vector<ge::TensorDataPtr> &inputs,
                 std::vector<ge::TensorDataPtr> &outputs) override
    {
        // TODO: 实现 fallback 逻辑
        return SUCCESS;
    }
};

REGISTER_KERNEL_CREATOR(NewOp, NewOpFallbackKernel);
} // namespace impl
} // namespace ge
