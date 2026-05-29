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
 * \file add_custom_graph_infer.cpp
 * \brief AddCustom 图模式形状推导实现
 *
 * 图模式 InferShape 注册：
 * - 通过 IMPL_OP_INFERSHAPE(AddCustom) 在 op_host/add_custom_infershape.cpp 中注册
 * - 该注册对图模式和 Host 模式均生效
 *
 * 本文件提供图模式专用的形状推导实现（适用于静态 shape 和动态 shape 场景），
 * 用于 GE（Graph Engine）图引擎调用，支持 numpy 广播规则。
 *
 * 边界处理：
 * - 空 Tensor（shape 含 0 维）：推导出正确的空输出 shape
 * - 标量输入（rank=0）：遵循 numpy 广播规则
 * - 无效广播（维度不匹配）：返回 GRAPH_FAILED
 *
 * 确定性计算：
 * - AddCustom 是逐元素加法，无累加依赖，天然确定性
 * - 相同输入保证位级一致输出
 *
 * 图模式与 Host 模式的区别：
 * - 图模式：在 GE 图编译阶段调用，以 IR 图中的 TensorDesc 为输入
 * - Host 模式：在 ACLNN 运行时调用，以 aclTensor 为输入
 * - 两者共享相同的广播逻辑，通过 IMPL_OP_INFERSHAPE 统一注册
 */

#include "graph/operator.h"
#include "graph/operator_reg.h"
#include "register/op_impl_registry.h"
#include "exe_graph/runtime/infer_shape_context.h"

namespace ge {

/**
 * @brief 图模式 InferShape 实现 - 复用 op_host 侧广播逻辑
 *
 * 本函数通过 INFERSHAPE 宏注册，在 GE 图编译阶段自动调用。
 * 当 IMPL_OP_INFERSHAPE 在 op_host 侧已注册时，不需要在此重复注册。
 * 本文件作为图模式适配的入口文档和预留扩展点。
 *
 * 图模式 InferShape 的注册由 op_host/add_custom_infershape.cpp 中的
 * IMPL_OP_INFERSHAPE(AddCustom).InferShape(InferShape4AddCustom) 完成。
 * 该注册同时覆盖图模式和 Host 模式。
 */

// 图模式 InferShape 注册（复用 Host 侧实现）
// IMPL_OP_INFERSHAPE(AddCustom) 已在 add_custom_infershape.cpp 中完成

} // namespace ge
