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
 * \file reduce_nansum_infershape.cpp
 * \brief ReduceNansum 算子形状推导实现
 *
 * 迭代一：仅支持 dim=None 全量归约，输出为标量（shape={}）或 shape={1}。
 * 迭代二将扩展支持任意 axis 和 keepdim。
 */

#include "register/op_impl_registry.h"
#include "exe_graph/runtime/infer_shape_context.h"

using namespace ge;

namespace ops {

static ge::graphStatus InferShape4ReduceNansum(gert::InferShapeContext* context)
{
    // 获取输入形状
    const gert::Shape* inputShape = context->GetInputShape(0);
    if (inputShape == nullptr) {
        return ge::GRAPH_FAILED;
    }

    // 获取输出形状指针
    gert::Shape* outputShape = context->GetOutputShape(0);
    if (outputShape == nullptr) {
        return ge::GRAPH_FAILED;
    }

    // 获取属性
    const auto* attrs = context->GetAttrs();

    bool keepdim = false;
    bool isFullReduce = true;
    std::vector<int64_t> dimList;

    if (attrs != nullptr) {
        // keepdim 属性（index=1）
        const bool* keepdimPtr = attrs->GetBool(1);
        if (keepdimPtr != nullptr) {
            keepdim = *keepdimPtr;
        }

        // dim 属性（index=0）
        auto listI = attrs->GetListInt(0);
        if (listI != nullptr && listI->GetSize() > 0) {
            isFullReduce = false;
            const int64_t* data = listI->GetData();
            for (size_t i = 0; i < listI->GetSize(); i++) {
                dimList.push_back(data[i]);
            }
        }
    }

    int64_t inputRank = static_cast<int64_t>(inputShape->GetDimNum());

    if (isFullReduce) {
        // dim=None，全量归约
        if (keepdim) {
            // 输出 shape 为全 1，与输入同维数
            outputShape->SetDimNum(inputRank);
            for (int64_t i = 0; i < inputRank; i++) {
                outputShape->SetDim(i, 1);
            }
        } else {
            // 输出为标量 shape={}
            // 标量在框架中表示为 1 维、大小为 1 的 tensor
            outputShape->SetDimNum(1);
            outputShape->SetDim(0, 1);
        }
    } else {
        // 任意轴归约（迭代二完善）
        // 规范化负索引
        std::vector<bool> reduceDims(inputRank, false);
        for (auto d : dimList) {
            if (d < 0) {
                d += inputRank;
            }
            if (d >= 0 && d < inputRank) {
                reduceDims[d] = true;
            }
        }

        if (keepdim) {
            outputShape->SetDimNum(inputRank);
            for (int64_t i = 0; i < inputRank; i++) {
                if (reduceDims[i]) {
                    outputShape->SetDim(i, 1);
                } else {
                    outputShape->SetDim(i, inputShape->GetDim(i));
                }
            }
        } else {
            int64_t outRank = 0;
            for (int64_t i = 0; i < inputRank; i++) {
                if (!reduceDims[i]) {
                    outRank++;
                }
            }
            if (outRank == 0) {
                // 所有轴都被归约，输出标量
                outputShape->SetDimNum(1);
                outputShape->SetDim(0, 1);
            } else {
                outputShape->SetDimNum(outRank);
                int64_t idx = 0;
                for (int64_t i = 0; i < inputRank; i++) {
                    if (!reduceDims[i]) {
                        outputShape->SetDim(idx, inputShape->GetDim(i));
                        idx++;
                    }
                }
            }
        }
    }

    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(ReduceNansum).InferShape(InferShape4ReduceNansum);

} // namespace ops
