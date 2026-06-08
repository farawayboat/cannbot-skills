/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file blaze_matmul_example_arch35.cpp
 * \brief BlazeMatmulExample 算子 Kernel 入口（arch35 架构）
 * 
 * 模板参数说明（与 blaze_matmul_example_tiling_key.h 中 ASCENDC_TPL_ARGS_DECL 定义对应）：
 *   - D_T_A: A 矩阵数据类型，由 ASCENDC_TPL_DATATYPE_DECL 定义
 *   - D_T_B: B 矩阵数据类型，由 ASCENDC_TPL_DATATYPE_DECL 定义
 *   - D_T_C: C 矩阵数据类型，由 ASCENDC_TPL_DATATYPE_DECL 定义
 *   - LAYOUT_MODE: Layout 配置模式，由 ASCENDC_TPL_UINT_DECL 定义
 */

#include "kernel_operator.h"
#include "arch35/include/block/block_scheduler_policy.h"
#include "arch35/common/kernel_utils/layout_utils.h"
#include "arch35/common/kernel_utils/common_utils.h"
#include "arch35/include/kernel/matmul_kernel.h"
#include "arch35/include/tiling/matmul_tiling_data.h"
#include "arch35/blaze_matmul_example_tiling_data.h"

template <typename D_T_A, typename D_T_B, typename D_T_C, int LAYOUT_MODE>
__global__ __aicore__ void blaze_matmul_example(
    GM_ADDR x1, GM_ADDR x2, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    // 纯 Cube 算子：AIV 必须直接 return
    if ASCEND_IS_AIV {
        return;
    }

    REGISTER_TILING_DEFAULT(BlazeMatmulExampleTilingData);
    GET_TILING_DATA_WITH_STRUCT(BlazeMatmulExampleTilingData, tilingData, tiling);

    // Layout 配置按 LAYOUT_MODE 选择
    // LAYOUT_MODE=0: NDExt(A) + DNExt(B, transB=true) + NDExt(C)
    // LAYOUT_MODE=1: NDExt(A) + NDExt(B, transB=false) + NDExt(C)
    using layoutA = typename std::conditional_t<LAYOUT_MODE == 0,
        AscendC::Te::NDExtLayoutPtn, AscendC::Te::NDExtLayoutPtn>;
    using layoutB = typename std::conditional_t<LAYOUT_MODE == 0,
        AscendC::Te::DNExtLayoutPtn, AscendC::Te::NDExtLayoutPtn>;
    using layoutC = AscendC::Te::NDExtLayoutPtn;

    using BlockScheduler = MatmulSwatScheduler<NO_FULL_LOAD_MODE>;
    using DispatchPolicy = MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>;
    using ProblemShape = MatmulShape;

    using BlockMmad = Block::BlockMmad<DispatchPolicy,
        D_T_A, layoutA, D_T_B, layoutB, D_T_C, layoutC>;
    using MatmulKernelImpl = Kernel::MatmulKernel<ProblemShape, BlockMmad, BlockScheduler>;

    using Params = typename MatmulKernelImpl::Params;
    using BlockMmadParams = typename BlockMmad::Params;
    using L1Params = typename MatmulKernelImpl::L1Params;
    using BlockSchedulerParams = typename MatmulKernelImpl::BlockSchedulerParams;
    using MatmulTiling = typename MatmulKernelImpl::MatmulTiling;
    using BatchParams = typename MatmulKernelImpl::BatchParams;

    ProblemShape problemShape{tilingData.m, tilingData.n, tilingData.k,
        static_cast<int64_t>(tilingData.batch)};
    BlockMmadParams mmadParams{x1, x2, y};
    L1Params l1Params{static_cast<uint64_t>(tilingData.kL1)};
    BlockSchedulerParams schedulerParams{
        tilingData.baseM, tilingData.baseN,
        tilingData.mTailCnt, tilingData.nTailCnt,
        tilingData.mBaseTailSplitCnt, tilingData.nBaseTailSplitCnt,
        tilingData.mTailMain, tilingData.nTailMain};
    MatmulTiling qbmmParams{
        tilingData.baseM, tilingData.baseN, tilingData.baseK, tilingData.l0cDB};

    // BatchParams: stride = 维度乘积 * sizeof(type)
    BatchParams batchParams{
        static_cast<uint64_t>(tilingData.m) * static_cast<uint64_t>(tilingData.k) * sizeof(D_T_A),
        static_cast<uint64_t>(tilingData.k) * static_cast<uint64_t>(tilingData.n) * sizeof(D_T_B),
        static_cast<uint64_t>(tilingData.m) * static_cast<uint64_t>(tilingData.n) * sizeof(D_T_C)
    };

    Params params{problemShape, mmadParams, l1Params, schedulerParams, qbmmParams, batchParams};

    MatmulKernelImpl kernel;
    kernel(params);

    // if constexpr 典型用法示例（按需扩展，如融合 Gelu 等）：
    // if constexpr (LAYOUT_MODE == 0) { /* DNExt 专属逻辑 */ }
    // if constexpr (std::is_same_v<D_T_A, bfloat16_t>) { /* BF16 专属逻辑 */ }
    // 融合示例：在 matmul 后追加 Gelu Epilogue 处理 output GM
}