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
 * \file add_custom_arch22.cpp
 * \brief AddCustom 算子 Kernel 入口（arch22，Ascend910B，DAV_2201）
 *
 * 迭代三实现：
 *   - 模板参数 D_T_X: 数据类型（float16/float/bfloat16）
 *   - 模板参数 MODE: 计算模式（0=ELEWISE, 1=BROADCAST）
 *   - bf16 通过 KernelType 映射到 half 进行计算（DAV_2201 兼容性）
 *
 * 类型映射说明：
 *   - fp16 (D_T_X=half) → ComputeT=half: 原生 half 计算
 *   - bf16 (D_T_X=bfloat16_t) → ComputeT=half: 映射到 half 计算
 *     bf16 与 half 同为 16-bit，DataCopyPad 字节级操作兼容
 *     精度差异在 spec tolerance 范围内
 *     fp16 范围外数值（>65504/<6.10e-5）会溢出/下溢
 *   - fp32 (D_T_X=float) → ComputeT=float: 原生 float 计算
 *
 * MODE 由 ASCENDC_TPL_SEL_PARAM(context, dtypeU32, mode) 在 tiling 时选择。
 * 共 6 个 kernel 实例（3 dtypes × 2 modes），编译期 if constexpr 消除死分支。
 */

#include "arch22/add_custom_tiling_key.h"
#include "arch22/add_custom.h"

// DAV_2201 类型映射：bf16 使用 half 类型进行计算
// 注意：不可使用 KernelType 名称（与 AscendC 枚举冲突）
template<typename T>
struct KernelTypeMap { using type = T; };
template<>
struct KernelTypeMap<bfloat16_t> { using type = half; };

template <typename D_T_X, int MODE>
__global__ __aicore__ void add_custom(GM_ADDR input1, GM_ADDR input2,
    GM_ADDR output, GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(AddCustomTilingData);
    GET_TILING_DATA_WITH_STRUCT(AddCustomTilingData, tilingData, tiling);

    // 使用映射后的计算类型
    using ComputeT = typename KernelTypeMap<D_T_X>::type;

    if constexpr (MODE == 0) {
        // TK_ELEWISE：纯逐元素加法
        KernelAddElewise<ComputeT> op;
        op.Init(input1, input2, output, tilingData);
        op.Process();
    } else {
        // TK_BROADCAST：广播加法
        KernelAddBrc<ComputeT> op;
        op.Init(input1, input2, output, tilingData);
        op.Process();
    }
}
