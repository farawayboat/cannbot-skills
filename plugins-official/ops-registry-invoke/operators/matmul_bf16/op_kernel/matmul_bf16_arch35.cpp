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
 * \file matmul_bf16_arch35.cpp
 * \brief matmul_bf16 算子 Kernel 入口（arch35 架构，纯 AIC）
 *
 * 基于 Blaze/tensor_api 的 BF16 矩阵乘法 Kernel，纯 AIC 模板（AIV 直接 return）。
 *
 * [迭代三→修复] 全量覆盖版本：
 *   - 支持 2D GEMM (batch=1) 和 3D BMM (batch≥2)
 *   - LayoutB 固定 DNExtLayoutPtn (B 列主序, transB=true MMAD 语义)
 *   - 修复根因: DNExt 期望 x2 GM 数据为列主序 (K×N), 但 aclnn 传入行主序 (K×N)
 *   - K≠N 时行主序数据被 DNExt 误解为列主序 → stride 错误 → 161002
 *   - 修复方案: 在 aclnn L2 层将 x2 转置为 (N×K) 行主序 (= (K×N) 列主序),
 *     使 DNExt Layout 正确读取. 转置后 x2 shape=(N,K),
 *     tiling engine 需调整维度读取: N=x2[-2], K=x2[-1].
 *   - transB=false (NDExt 无转置语义) 仅在 kernel-direct-invoke 路径下可用
 *   - MatmulKernel 新增 BatchParams 和 batch 维循环
 *   - problemShape.b 从 TilingData.batch 读取（而非硬编码 1L）
 *
 * NOTE: registry-invoke (opbuild) 系统下不可使用 __cube__ 属性。
 *       纯 AIC 行为由 AIV early-return guard (`if ASCEND_IS_AIV { return; }`) 保证。
 *
 * [重要] LayoutB=DNExt 时 TagToTrans<DNExt>::value=true，即内核模板参数
 *       transB=true。数学结果为 C = A × B^T，因为 DNExt→ZN Copy 路径
 *       产生 ZN 分形，MMAD 硬件天然提供转置语义。
 *       但 DNExt 期望 x2 GM 数据为列主序，需在 aclnn 层预先转置 x2。
 */

#include "kernel_operator.h"
#include "arch35/include/block/block_scheduler_policy.h"
#include "arch35/common/kernel_utils/layout_utils.h"
#include "arch35/common/kernel_utils/common_utils.h"
#include "arch35/include/kernel/matmul_kernel.h"
#include "arch35/include/tiling/matmul_tiling_data.h"
#include "arch35/matmul_bf16_tiling_data.h"

// ============================================================================
// Kernel 入口 —— 非模板函数，单一 TilingKey (transB=true, DNExtLayoutPtn 列主序)
// NOTE: 使用 __global__ __aicore__ (无 __cube__)，因 opbuild 不支持 __cube__ 属性。
// NOTE: DNExt 期望 x2 GM 数据为列主序格式, aclnn L2 层需将 x2 转置为 (N×K) 行主序
// ============================================================================
__global__ __aicore__ void matmul_bf16(
    GM_ADDR x1, GM_ADDR x2, GM_ADDR y,
    GM_ADDR workspace, GM_ADDR tiling)
{
    // [PITFALL] 纯 AIC 算子：AIV 必须直接 return
    if ASCEND_IS_AIV {
        return;
    }

    using AType = bfloat16_t;
    using BType = bfloat16_t;
    using CType = bfloat16_t;

    // 固定 Layout 配置 (transB=true, DNExt 列主序):
    //   layoutA = NDExtLayoutPtn (A 行主序, M×K)
    //   layoutB = DNExtLayoutPtn (B 列主序 — 需要 x2 数据为列主序格式)
    //   layoutC = NDExtLayoutPtn (C 行主序, M×N)
    //
    // [修复 v3] DNExtLayoutPtn 期望 x2 GM 数据为列主序 (K×N) 格式,
    //   即物理存储为行主序 (N×K). 当 aclnn 接口传入的 x2 为行主序 (K×N) 时,
    //   需要在 aclnn L2 层将 x2 转置为 (N×K) 行主序 (= (K×N) 列主序),
    //   使 DNExt Layout 正确读取. 转置后 x2 shape 变为 (N,K),
    //   tiling engine 需同步调整: N=x2[-2], K=x2[-1] (而非原始 x2[-1]=N).
    //   DNExt→ZN CopyGmToCbufMultiDN2Zn 产生 ZN 分形, MMAD 语义为 C=A×B^T (transB=true).
    using layoutA = AscendC::Te::NDExtLayoutPtn;
    using layoutB = AscendC::Te::DNExtLayoutPtn;
    using layoutC = AscendC::Te::NDExtLayoutPtn;

    using BlockScheduler = MatmulSwatScheduler<NO_FULL_LOAD_MODE>;
    using DispatchPolicy = MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>;
    using ProblemShape = MatmulShape;

    using BlockMmad = Block::BlockMmad<DispatchPolicy, AType, layoutA, BType, layoutB, CType, layoutC>;
    using MatmulKernelImpl = Kernel::MatmulKernel<ProblemShape, BlockMmad, BlockScheduler>;

    using Params = typename MatmulKernelImpl::Params;
    using BlockMmadParams = typename BlockMmad::Params;
    using L1Params = typename MatmulKernelImpl::L1Params;
    using BlockSchedulerParams = typename MatmulKernelImpl::BlockSchedulerParams;
    using MatmulTiling = typename MatmulKernelImpl::MatmulTiling;
    using BatchParams = typename MatmulKernelImpl::BatchParams;

    REGISTER_TILING_DEFAULT(MatmulBf16TilingData);
    GET_TILING_DATA_WITH_STRUCT(MatmulBf16TilingData, tilingData, tiling);

    // [迭代三] problemShape.b 从 TilingData.batch 读取
    // batch=1: 2D GEMM (与迭代一/二行为一致)
    // batch≥2: 3D BMM (MatmulKernel 按 batch 维循环)
    ProblemShape problemShape{tilingData.m, tilingData.n, tilingData.k, static_cast<int64_t>(tilingData.batch)};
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

    // [迭代三] BatchParams：batch stride 用于 GM 地址偏移
    // strideA = M * K * sizeof(bfloat16_t), strideB = K * N * sizeof(bfloat16_t),
    // strideC = M * N * sizeof(bfloat16_t)
    // batch=1 时 stride 不影响计算（bIdx=0 → offset=0）
    // [SEC-2.2/TOPK-8 修复] 先提升为 uint64_t 再乘法，防止 uint32_t 乘法回绕
    BatchParams batchParams{
        static_cast<uint64_t>(tilingData.m) * static_cast<uint64_t>(tilingData.k) * sizeof(bfloat16_t),  // strideA
        static_cast<uint64_t>(tilingData.k) * static_cast<uint64_t>(tilingData.n) * sizeof(bfloat16_t),  // strideB
        static_cast<uint64_t>(tilingData.m) * static_cast<uint64_t>(tilingData.n) * sizeof(bfloat16_t)   // strideC
    };

    // [PITFALL] Params 聚合初始化字段顺序必须与 matmul_kernel.h 中声明完全一致
    Params params{problemShape, mmadParams, l1Params, schedulerParams, qbmmParams, batchParams};

    MatmulKernelImpl kernel;
    kernel(params);
}