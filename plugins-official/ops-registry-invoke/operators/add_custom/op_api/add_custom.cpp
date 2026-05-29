/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/**
 * @file add_custom.cpp
 * @brief ACLNN L0 API 实现 - AddCustom 算子
 *
 * L0 API 职责：形状推导、Kernel 调度
 * L2 API 职责：参数检查、Contiguous/ViewCopy 处理
 */

#include "add_custom.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/shape_utils.h"
#include "opdev/make_op_executor.h"
#include "opdev/platform.h"

using namespace op;

namespace l0op {

OP_TYPE_REGISTER(AddCustom);

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_FLOAT16, DataType::DT_BF16, DataType::DT_FLOAT
};

static bool IsAiCoreSupport(const aclTensor* input1, const aclTensor* input2)
{
    auto npuArch = GetCurrentPlatformInfo().GetCurNpuArch();
    OP_CHECK(npuArch == NpuArch::DAV_2201,
             OP_LOGE(ACLNN_ERR_PARAM_INVALID,
                     "AddCustom not supported on this platform: npuArch=%d.",
                     static_cast<int>(npuArch)),
             return false);
    OP_CHECK(CheckType(input1->GetDataType(), AICORE_DTYPE_SUPPORT_LIST) &&
             CheckType(input2->GetDataType(), AICORE_DTYPE_SUPPORT_LIST),
             OP_LOGE(ACLNN_ERR_PARAM_INVALID,
                     "AddCustom not supported: dtype input1=%d, input2=%d. Supported: FLOAT16, BF16, FLOAT.",
                     static_cast<int>(input1->GetDataType()), static_cast<int>(input2->GetDataType())),
             return false);
    return true;
}

static bool AddCustomInferShape(const op::Shape& input1Shape, const op::Shape& input2Shape, op::Shape& outShape)
{
    OP_CHECK(BroadcastInferShape(input1Shape, input2Shape, outShape),
             OP_LOGE(ACLNN_ERR_PARAM_INVALID, "Shape broadcast failed."), return false);
    return true;
}

static const aclTensor* AddCustomAiCore(const aclTensor* input1, const aclTensor* input2,
                                        const aclTensor* out, aclOpExecutor* executor)
{
    L0_DFX(AddCustomAiCore, input1, input2, out);

    auto ret = ADD_TO_LAUNCHER_LIST_AICORE(AddCustom,
        OP_INPUT(input1, input2), OP_OUTPUT(out));
    OP_CHECK(
        ret == ACLNN_SUCCESS,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "AddCustomAiCore failed."),
        return nullptr);
    return out;
}

/**
 * @brief L0 API 入口
 *
 * 流程：
 * 1. InferShape      - 形状推导（广播规则）
 * 2. IsAiCoreSupport - 判断执行路径
 * 3. AllocTensor     - 分配输出 Tensor
 * 4. AddCustomAiCore - 调用 Kernel
 */
const aclTensor* AddCustom(const aclTensor* input1, const aclTensor* input2, aclOpExecutor* executor)
{
    Shape outShape;
    const aclTensor* out = nullptr;

    OP_CHECK(AddCustomInferShape(input1->GetViewShape(), input2->GetViewShape(), outShape),
             OP_LOGE(ACLNN_ERR_PARAM_INVALID, "Infer shape failed."), return nullptr);

    out = executor->AllocTensor(outShape, input1->GetDataType());

    OP_CHECK(IsAiCoreSupport(input1, input2),
             OP_LOGE(ACLNN_ERR_PARAM_INVALID, "IsAiCoreSupport check failed."),
             return nullptr);

    return AddCustomAiCore(input1, input2, out, executor);
}

} // namespace l0op
