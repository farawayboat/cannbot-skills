/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file blaze_matmul_example_proto.h
 * \brief BlazeMatmulExample IR 算子原型定义
 */

#ifndef OPS_OP_PROTO_INC_BLAZE_MATMUL_EXAMPLE_H_
#define OPS_OP_PROTO_INC_BLAZE_MATMUL_EXAMPLE_H_

#include "graph/operator_reg.h"
#include "graph/types.h"

namespace ge {

REG_OP(BlazeMatmulExample)
    .INPUT(x1, TensorType({DT_BF16, DT_FLOAT16}))
    .INPUT(x2, TensorType({DT_BF16, DT_FLOAT16}))
    .OUTPUT(y, TensorType({DT_BF16, DT_FLOAT16}))
    .ATTR(transpose_a, Bool, false)
    .ATTR(transpose_b, Bool, true)
    .OP_END_FACTORY_REG(BlazeMatmulExample)

} // namespace ge

#endif