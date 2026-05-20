/**
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * This file is a part of the CANN Open Software.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file catlass_basic_matmul.cpp
 * \brief catlass kernel 拼装的最小示例。
 *
 *   - 演示 catlass 模板的 using 链：DispatchPolicy / TileShape / GemmType / BlockMmad /
 *     BlockEpilogue / BlockScheduler / MatmulKernel
 *   - 演示 Device 调用：直接构造 MatmulKernel::Params，调 MatmulKernel{}(params)
 *   - 用 AscendC::GetUserWorkspace 取 user workspace
 *
 * 注意（不在 catlass-op-develop 范围内）：
 *   op_kernel 文件名 / 模板形参声明 / 取 tiling 宏 / 模板参数装配语法 / 分支选择机制
 *   由 cannbot 主线（ascendc-registry-invoke-template）决定，本示例不规定。
 */

#include "catlass/arch/arch.hpp"
#include "catlass/catlass.hpp"
#include "catlass/gemm/block/block_mmad.hpp"
#include "catlass/gemm/block/block_swizzle.hpp"
#include "catlass/gemm/dispatch_policy.hpp"
#include "catlass/gemm/gemm_type.hpp"
#include "catlass/gemm/kernel/basic_matmul.hpp"
#include "catlass/layout/layout.hpp"

#include "kernel_operator.h"
#include "lib/matmul_intf.h"

namespace Catlass {

template <class InputType, class OutputType>
CATLASS_DEVICE void CatlassBasicMatmulTemplate(GemmCoord problemShape,
                                               GM_ADDR gmA, GM_ADDR gmB, GM_ADDR gmC,
                                               GM_ADDR userWs)
{
    using ArchTag        = Arch::AtlasA2;
    using DispatchPolicy = Gemm::MmadAtlasA2Pingpong<true>;
    using L1TileShape    = GemmShape<128, 256, 256>;
    using L0TileShape    = GemmShape<128, 256, 64>;

    using LayoutA = layout::RowMajor;
    using LayoutB = layout::RowMajor;
    using LayoutC = layout::RowMajor;

    using AType = Gemm::GemmType<InputType,  LayoutA>;
    using BType = Gemm::GemmType<InputType,  LayoutB>;
    using CType = Gemm::GemmType<OutputType, LayoutC>;

    using BlockMmad      = Gemm::Block::BlockMmad<DispatchPolicy, L1TileShape, L0TileShape,
                                                  AType, BType, CType>;
    using BlockEpilogue  = void;
    using BlockScheduler = typename Gemm::Block::GemmIdentityBlockSwizzle<3, 0>;

    using MatmulKernel   = Gemm::Kernel::BasicMatmul<BlockMmad, BlockEpilogue, BlockScheduler>;

    LayoutA layoutA{problemShape.m(), problemShape.k()};
    LayoutB layoutB{problemShape.k(), problemShape.n()};
    LayoutC layoutC{problemShape.m(), problemShape.n()};
    typename MatmulKernel::Params params{problemShape,
                                         gmA, layoutA,
                                         gmB, layoutB,
                                         gmC, layoutC,
                                         userWs};
    MatmulKernel{}(params);
}

} // namespace Catlass

/*
 * 调用方（cannbot 主线）在 op_kernel 入口对应分支内取 user workspace、构造 problemShape，
 * 转发到 Catlass::CatlassBasicMatmulTemplate<InputType, OutputType>(...)。
 *
 * 例：
 *   GM_ADDR userWs = const_cast<GM_ADDR>(AscendC::GetUserWorkspace(workspace));
 *   Catlass::GemmCoord problemShape{m, n, k};
 *   Catlass::CatlassBasicMatmulTemplate<half, half>(problemShape, gmA, gmB, gmC, userWs);
 */
