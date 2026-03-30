/**
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOTktED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

 /*!
  * \file new_op_proto.h
  * \brief
  */

#ifndef NEW_OP_PROTO_H
#define NEW_OP_PROTO_H

#include "graph/operator_reg.h"

namespace ge {
REG_OP(NewOp)
    .INPUT(input, TensorType({DT_FLOAT16, DT_FLOAT32}))
    .OUTPUT(output, TensorType({DT_FLOAT16, DT_FLOAT32}))
    .OP_END_FACTORY_REG(NewOp);
} // namespace ge

#endif // NEW_OP_PROTO_H
