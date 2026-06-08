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
 * \file quant_matmul_gelu_arch35.cpp
 * \brief quant_matmul_gelu 算子 Kernel 入口（arch35 架构，MIX：AIC matmul + AIV scale/gelu）
 *
 * 融合算子：out = gelu_tanh( (x1 @ x2^T)_int32 * scale[n] * pertokenScale[m] + bias[n] )
 *   - x1[m, k]            int8     (不转置, 行主序 NDExt)
 *   - x2[n, k]            int8     (转置语义, 物理行主序 (N,K) = 列主序 (K,N) → DNExt)
 *   - scale[n]            float32  (perchannel 反量化因子)
 *   - pertokenScale[m]    float    (pertoken 反量化因子)
 *   - bias[n]             float    (perchannel bias，aclnn 外部接口为 bf16，L2 层 cast 为 float)
 *   - out[m, n]           bfloat16
 *
 * 结构：
 *   - AIC: BlockMmad 做 int8×int8 → int32 matmul，结果经 CopyL0C2UB 落到 UB
 *   - AIV: ScaleGeluEpilogueRegBase 读取 UB int32，做 scale/pertoken/gelu，写回 GM bf16
 *   - AIC/AIV 通过 MatmulKernelFused 内部 CrossCoreSetFlag/WaitFlag 同步
 *
 * [LayoutB] x2 已是 (N,K) 行主序 = (K,N) 列主序，直接匹配 DNExtLayoutPtn，
 *   aclnn 层无需对 x2 做转置（区别于 matmul_bf16，后者输入 x2 为 (K,N) 需转置）。
 *
 * NOTE: registry-invoke (opbuild) 下不使用 __mix__/__cube__ 属性；
 *       opbuild 默认对 AIC+AIV 双侧编译，MIX 行为由 MatmulKernelFused 内的
 *       `if ASCEND_IS_AIC` / `if ASCEND_IS_AIV` 分支天然形成（不做 AIV early-return）。
 */

#include "kernel_operator.h"
#include "arch35/include/block/block_scheduler_policy.h"
#include "arch35/common/kernel_utils/layout_utils.h"
#include "arch35/common/kernel_utils/common_utils.h"
#include "arch35/include/kernel/matmul_kernel_fused.h"
#include "arch35/include/epilogue/scale_gelu_epilogue_regbase.h"
#include "arch35/include/tiling/matmul_tiling_data.h"
#include "arch35/quant_matmul_gelu_tiling_data.h"

// ============================================================================
// Kernel 入口 —— MIX (AIC matmul + AIV scale/gelu)，单一 TilingKey
// GM 参数顺序：inputs(x1,x2,scale,pertokenScale,bias) + output(y) + workspace + tiling
// ============================================================================
__global__ __aicore__ void quant_matmul_gelu(
    GM_ADDR x1, GM_ADDR x2, GM_ADDR scale, GM_ADDR pertokenScale, GM_ADDR bias, GM_ADDR y,
    GM_ADDR workspace, GM_ADDR tiling)
{
    using AType = int8_t;
    using BType = int8_t;
    using CType = bfloat16_t;  // 仅用于 BlockMmad gmC 签名，实际写回由 Epilogue 完成

    // 固定 Layout 配置：
    //   layoutA = NDExtLayoutPtn (A 行主序, M×K)
    //   layoutB = DNExtLayoutPtn (B 列主序 — x2 已是 (N,K) 行主序 = (K,N) 列主序)
    //   layoutC = NDExtLayoutPtn (C 行主序, M×N)
    using layoutA = AscendC::Te::NDExtLayoutPtn;
    using layoutB = AscendC::Te::DNExtLayoutPtn;
    using layoutC = AscendC::Te::NDExtLayoutPtn;

    using BlockScheduler = MatmulSwatScheduler<NO_FULL_LOAD_MODE>;
    using DispatchPolicy = MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>;
    using ProblemShape = MatmulShape;

    using BlockMmad = Block::BlockMmad<DispatchPolicy, AType, layoutA, BType, layoutB, CType, layoutC>;
    using EpilogueOp = ScaleGeluEpilogueRegBase;
    using MatmulKernelImpl = Kernel::MatmulKernelFused<ProblemShape, BlockMmad, BlockScheduler, EpilogueOp>;

    using Params = typename MatmulKernelImpl::Params;
    using BlockMmadParams = typename BlockMmad::Params;
    using L1Params = typename MatmulKernelImpl::L1Params;
    using BlockSchedulerParams = typename MatmulKernelImpl::BlockSchedulerParams;
    using MatmulTiling = typename MatmulKernelImpl::QBMMTiling;
    using EpilogueParams = typename MatmulKernelImpl::EpilogueParams;

    REGISTER_TILING_DEFAULT(QuantMatmulGeluTilingData);
    GET_TILING_DATA_WITH_STRUCT(QuantMatmulGeluTilingData, tilingData, tiling);

    ProblemShape problemShape{tilingData.m, tilingData.n, tilingData.k, 1L};
    BlockMmadParams mmadParams{x1, x2, y};
    L1Params l1Params{static_cast<uint64_t>(tilingData.kL1)};
    BlockSchedulerParams schedulerParams{
        tilingData.baseM,
        tilingData.baseN,
        tilingData.mTailCnt,
        tilingData.nTailCnt,
        tilingData.mBaseTailSplitCnt,
        tilingData.nBaseTailSplitCnt,
        tilingData.mTailMain,
        tilingData.nTailMain};
    MatmulTiling qbmmParams{
        tilingData.baseM,
        tilingData.baseN,
        tilingData.baseK,
        tilingData.l0cDB};
    EpilogueParams epilogueParams{scale, pertokenScale, bias, y};

    Params params{problemShape, mmadParams, l1Params, schedulerParams, qbmmParams, epilogueParams};

    MatmulKernelImpl kernel;
    kernel(params);
}
