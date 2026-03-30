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
  * \file new_op_gen_task.cpp
  * \brief
  */

#include "new_op_gen_task.h"
#include "ops/mc2_gen_task_ops_utils.h"

namespace ops {
ge::Status NewOpGenTaskFunc(const gert::ExeResGenerationContext *context,
                                  std::vector<std::vector<uint8_t>> &tasks)
{
    // TODO: 调用通用 gen_task 函数
    return Mc2GenTaskOpsUtils::CommonKFCMc2GenTask(context, tasks);
}

static ge::Status NewOpCalcOpParamFunc(gert::ExeResGenerationContext *context)
{
    // TODO: 调用通用 calc_param 函数
    return Mc2GenTaskOpsUtils::CommonKFCMc2CalcParamFunc(context, "aicpu kfc server", "kfc_stream");
}

IMPL_OP(NewOp)
    .CalcOpParam(NewOpCalcOpParamFunc)
    .GenerateTask(NewOpGenTaskFunc);
} // namespace ops
