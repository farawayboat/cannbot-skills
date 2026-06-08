/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file matmul_bf16_proto.h
 * \brief matmul_bf16 IR 算子原型定义
 *
 * 2 输入 (x1, x2: BF16) + 1 输出 (y: BF16)
 * 属性: transpose_a (bool, default=false), transpose_b (bool, default=true)
 */

#ifndef OPS_OP_PROTO_INC_MATMUL_BF16_H_
#define OPS_OP_PROTO_INC_MATMUL_BF16_H_

#include "graph/operator_reg.h"
#include "graph/types.h"

namespace ge {

REG_OP(MatmulBf16)
    .INPUT(x1, TensorType({DT_BF16}))
    .INPUT(x2, TensorType({DT_BF16}))
    .OUTPUT(y, TensorType({DT_BF16}))
    .ATTR(transpose_a, Bool, false)
    .ATTR(transpose_b, Bool, true)
    .OP_END_FACTORY_REG(MatmulBf16)

} // namespace ge

#endif // OPS_OP_PROTO_INC_MATMUL_BF16_H_