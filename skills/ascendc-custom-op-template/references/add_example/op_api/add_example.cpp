/**
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include "add_example.h"
#include "opdev/aicpu/aicpu_task.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/shape_utils.h"
#include "opdev/make_op_executor.h"

using namespace op;

namespace l0op {

OP_TYPE_REGISTER(AddExample);

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_FLOAT, DataType::DT_INT32
};

static const std::initializer_list<op::DataType> ASCEND910B_AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_FLOAT, DataType::DT_FLOAT16, DataType::DT_INT32
};

static bool IsAiCoreSupport(const aclTensor* x1, const aclTensor* x2)
{
    auto npuArch = GetCurrentPlatformInfo().GetCurNpuArch();
    if (npuArch == NpuArch::DAV_2201) {
        return CheckType(x1->GetDataType(), ASCEND910B_AICORE_DTYPE_SUPPORT_LIST) &&
               CheckType(x2->GetDataType(), ASCEND910B_AICORE_DTYPE_SUPPORT_LIST);
    }
    return CheckType(x1->GetDataType(), AICORE_DTYPE_SUPPORT_LIST) &&
           CheckType(x2->GetDataType(), AICORE_DTYPE_SUPPORT_LIST);
}

static bool AddExampleInferShape(const op::Shape& x1Shape, const op::Shape& x2Shape, op::Shape& outShape)
{
    if (!BroadcastInferShape(x1Shape, x2Shape, outShape)) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "Shape broadcast failed.");
        return false;
    }
    return true;
}

static const aclTensor* AddExampleAiCore(const aclTensor* x1, const aclTensor* x2,
                                          const aclTensor* out, aclOpExecutor* executor)
{
    L0_DFX(AddExampleAiCore, x1, x2, out);

    auto ret = ADD_TO_LAUNCHER_LIST_AICORE(AddExample,
        OP_INPUT(x1, x2), OP_OUTPUT(out));
    OP_CHECK(
        ret == ACLNN_SUCCESS,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "AddExampleAiCore failed."),
        return nullptr);
    return out;
}

static const aclTensor* AddExampleAiCpu(const aclTensor* x1, const aclTensor* x2,
                                         const aclTensor* out, aclOpExecutor* executor)
{
    L0_DFX(AddExampleAiCpu, x1, x2, out);

    static internal::AicpuTaskSpace space("AddExample", ge::DEPEND_IN_SHAPE, true);
    auto ret = ADD_TO_LAUNCHER_LIST_AICPU(AddExample,
        OP_ATTR_NAMES(), OP_INPUT(x1, x2), OP_OUTPUT(out));
    OP_CHECK(
        ret == ACLNN_SUCCESS,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "AddExampleAiCpu failed."),
        return nullptr);
    return out;
}

const aclTensor* AddExample(const aclTensor* x1, const aclTensor* x2, aclOpExecutor* executor)
{
    Shape outShape;
    const aclTensor* out = nullptr;

    if (!AddExampleInferShape(x1->GetViewShape(), x2->GetViewShape(), outShape)) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "Infer shape failed.");
        return nullptr;
    }

    out = executor->AllocTensor(outShape, x1->GetDataType());

    if (IsAiCoreSupport(x1, x2)) {
        return AddExampleAiCore(x1, x2, out, executor);
    } else {
        return AddExampleAiCpu(x1, x2, out, executor);
    }
}

} // namespace l0op
