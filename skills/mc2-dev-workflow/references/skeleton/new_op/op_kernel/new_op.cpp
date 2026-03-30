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
 * \file new_op.cpp
 * \brief Kernel 入口文件，包含主函数和调度逻辑
 */

#include "new_op.h"

// TODO: 定义 TilingKey 枚举，用于区分不同的实现分支
enum class NewOpTilingKey : uint32_t
{
    TILING_KEY_MODE_0 = 0,
    TILING_KEY_MODE_1 = 1,
};

// 核函数定义
// schMode 是模板参数，用于支持不同计算路径
// __global__ __aicore__ 表示该函数是个全局函数，可以在 AI Core 上执行
template <uint32_t schMode>
__global__ __aicore__ void new_op(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    // Tiling 注册入口
    REGISTER_TILING_DEFAULT(NewOpTilingData);

    // 宏方式获取 TilingData
    GET_TILING_DATA_WITH_STRUCT(NewOpTilingData, tilingData, tiling);

    // 根据 TilingKey 实例化 Kernel 对象并完成计算
    if constexpr (schMode == static_cast<uint32_t>(NewOpTilingKey::TILING_KEY_MODE_0)) {
        NsNewOp::NewOp<float> op;       // 算子 Kernel 实例获取
        op.Init(x, y, &tilingData);     // 算子 Kernel 实例初始化
        op.Process();                   // 算子 Kernel 实例执行
    }
    if constexpr (schMode == static_cast<uint32_t>(NewOpTilingKey::TILING_KEY_MODE_1)) {
        NsNewOp::NewOp<half> op;        // 算子 Kernel 实例获取
        op.Init(x, y, &tilingData);     // 算子 Kernel 实例初始化
        op.Process();                   // 算子 Kernel 实例执行
    }
}
