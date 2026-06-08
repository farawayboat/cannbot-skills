/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the CANN Open Software License Agreement Version 2.0.
 *
 * \file matmul_kernel.h
 * \brief Top-level kernel template: builds GM tensors and drives BlockScheduler + BlockMmad.
 *
 * [BMM 改造] 增加 BatchParams 和 batch 循环：
 *   - Params 增加 BatchParams 字段（strideA, strideB, strideC）
 *   - Process() 按 problemShape.b 遍历 batch 维，每个 batch 做独立 2D GEMM
 *   - 每个 batch 的 GM 地址按 stride 偏移
 */

#ifndef MATMUL_KERNEL_H
#define MATMUL_KERNEL_H

#if ASC_DEVKIT_MAJOR >= 9
#include "kernel_basic_intf.h"
#else
#include "kernel_operator.h"
#include "kernel_operator_intf.h"
#endif

#include "kernel_utils/common_utils.h"
#include "kernel_utils/layout_utils.h"
#include "kernel_utils/tuple_utils.h"
#include "include/tensor_api/tensor.h"

#include "../block/matmul_block_mmad.h"
#include "../block/matmul_block_scheduler.h"
#include "../utils/matmul_constant.h"

namespace Kernel {

#define MATMUL_KERNEL_CLASS_TEM_PARAMS \
    template <class ProblemShape, class BlockMmad, class BlockScheduler>
#define MATMUL_KERNEL_FUN_TEM_PARAMS ProblemShape, BlockMmad, BlockScheduler

using namespace AscendC;

MATMUL_KERNEL_CLASS_TEM_PARAMS
class MatmulKernel {
public:
    __aicore__ inline MatmulKernel()
    {}
    __aicore__ inline ~MatmulKernel()
    {}

    static constexpr bool transA = BlockMmad::transA;
    static constexpr bool transB = BlockMmad::transB;

    using BlockSchedulerOp =
        typename Block::BlockSchedulerSelector<ProblemShape, BlockScheduler, transA, transB>::SchedulerOp;

    using BlockMmadParams = typename BlockMmad::Params;
    using L1Params = typename BlockMmad::L1Params;
    using AType = typename BlockMmad::AType;
    using BType = typename BlockMmad::BType;
    using CType = typename BlockMmad::CType;
    using LayoutA = typename BlockMmad::LayoutA;
    using LayoutB = typename BlockMmad::LayoutB;

    using TupleShape = AscendC::Shape<int64_t, int64_t, int64_t>;
    using BlockShape = AscendC::Shape<int64_t, int64_t, int64_t, int64_t>;
    using BlockCoord = AscendC::Coord<int64_t, int64_t, int64_t, int64_t>;
    using BlockSchedulerParams = typename BlockSchedulerOp::Params;

    using MakeLayoutA = AscendC::Te::FrameLayoutFormat<LayoutA>;
    using MakeLayoutB = AscendC::Te::FrameLayoutFormat<LayoutB>;

    struct MatmulTiling {
        uint32_t baseM;
        uint32_t baseN;
        uint32_t baseK;
        uint8_t dbL0C;
    };

    // [BMM] Batch stride params：每个 batch 在 GM 中的字节偏移
    struct BatchParams {
        uint64_t strideA;  // batch stride for A (bytes)
        uint64_t strideB;  // batch stride for B (bytes)
        uint64_t strideC;  // batch stride for C (bytes)
    };

    struct Params {
        ProblemShape problemShape;
        BlockMmadParams mmadParams;
        L1Params l1Params;
        BlockSchedulerParams schParams;
        MatmulTiling qbmmParams;
        BatchParams batchParams;  // [BMM] 新增字段，位于 Params 尾部
    };

public:
    __aicore__ inline void operator()(const Params& params);

private:
    __aicore__ inline void ResetGmAddr(const Params& params, int64_t bIdx);
    __aicore__ inline void Process(const Params& params, int64_t bIdx);
    __aicore__ inline TupleShape ToShapeTuple(const ProblemShape& problemShape)
    {
        return {problemShape.m, problemShape.n, problemShape.k};
    }

private:
    BlockMmad mmadOp_;
    __gm__ AType* aGmAddr_;
    __gm__ BType* bGmAddr_;
    __gm__ CType* cGmAddr_;
};

MATMUL_KERNEL_CLASS_TEM_PARAMS
__aicore__ inline void MatmulKernel<MATMUL_KERNEL_FUN_TEM_PARAMS>::operator()(const Params& params)
{
    // AIV 直接返回（纯 AIC Cube 算子）
    if ASCEND_IS_AIV {
        return;
    }

    TupleShape problemShape_ = ToShapeTuple(params.problemShape);
    BlockShape l0TileShape{params.qbmmParams.baseM, params.qbmmParams.baseN, params.qbmmParams.baseK, 0};
    bool enableL0cPingPong = (params.qbmmParams.dbL0C > 1);

    // [BMM] 按 problemShape.b 遍历 batch 维度
    // batch=1 时退化为标准 2D GEMM（与原模板完全一致）
    int64_t batchSize = params.problemShape.b;
    for (int64_t bIdx = 0; bIdx < batchSize; ++bIdx) {
        ResetGmAddr(params, bIdx);
        BlockSchedulerOp bs(params.problemShape, params.schParams);
        mmadOp_.Init(problemShape_, l0TileShape, params.l1Params, enableL0cPingPong);
        Process(params, bIdx);
    }
}

MATMUL_KERNEL_CLASS_TEM_PARAMS
__aicore__ inline void MatmulKernel<MATMUL_KERNEL_FUN_TEM_PARAMS>::ResetGmAddr(
    const Params& params, int64_t bIdx)
{
    // [BMM] 按 batch stride 偏移 GM 地址
    auto baseAddrA = reinterpret_cast<uintptr_t>(params.mmadParams.aGmAddr);
    auto baseAddrB = reinterpret_cast<uintptr_t>(params.mmadParams.bGmAddr);
    auto baseAddrC = reinterpret_cast<uintptr_t>(params.mmadParams.cGmAddr);
    aGmAddr_ = reinterpret_cast<__gm__ AType*>(baseAddrA + bIdx * params.batchParams.strideA);
    bGmAddr_ = reinterpret_cast<__gm__ BType*>(baseAddrB + bIdx * params.batchParams.strideB);
    cGmAddr_ = reinterpret_cast<__gm__ CType*>(baseAddrC + bIdx * params.batchParams.strideC);
}

MATMUL_KERNEL_CLASS_TEM_PARAMS
__aicore__ inline void MatmulKernel<MATMUL_KERNEL_FUN_TEM_PARAMS>::Process(
    const Params& params, int64_t bIdx)
{
    auto layoutA = MakeLayoutA{}(params.problemShape.m, params.problemShape.k);
    auto layoutB = MakeLayoutB{}(params.problemShape.k, params.problemShape.n);
    auto layoutC = AscendC::Te::MakeFrameLayout<AscendC::Te::NDExtLayoutPtn>(
        params.problemShape.m, params.problemShape.n);

    auto gmA = AscendC::Te::MakeTensor(
        AscendC::Te::MakeMemPtr<AscendC::Te::Location::GM>(aGmAddr_), layoutA);
    auto gmB = AscendC::Te::MakeTensor(
        AscendC::Te::MakeMemPtr<AscendC::Te::Location::GM>(bGmAddr_), layoutB);
    auto gmC = AscendC::Te::MakeTensor(
        AscendC::Te::MakeMemPtr<AscendC::Te::Location::GM>(cGmAddr_), layoutC);

    BlockCoord blockIdx;
    constexpr int64_t kPos = 0L;
    BlockSchedulerOp bs(params.problemShape, params.schParams);
    while (bs.GetTileIdx(blockIdx)) {
        int64_t mPos = Get<MNK_M>(blockIdx);
        int64_t nPos = Get<MNK_N>(blockIdx);
        BlockShape singleShape = bs.GetBlockShape(blockIdx);
        if (Get<MNK_M>(singleShape) <= 0 || Get<MNK_N>(singleShape) <= 0) {
            return;
        }

        auto gmBlockA = gmA.Slice(
            AscendC::Te::MakeCoord(mPos, kPos),
            AscendC::Te::MakeShape(Get<MNK_M>(singleShape), params.problemShape.k));
        auto gmBlockB = gmB.Slice(
            AscendC::Te::MakeCoord(kPos, nPos),
            AscendC::Te::MakeShape(params.problemShape.k, Get<MNK_N>(singleShape)));
        auto gmBlockC = gmC.Slice(
            AscendC::Te::MakeCoord(mPos, nPos),
            AscendC::Te::MakeShape(Get<MNK_M>(singleShape), Get<MNK_N>(singleShape)));

        mmadOp_(gmBlockA, gmBlockB, gmBlockC, singleShape);
    }
}

} // namespace Kernel

#undef MATMUL_KERNEL_CLASS_TEM_PARAMS
#undef MATMUL_KERNEL_FUN_TEM_PARAMS

#endif // MATMUL_KERNEL_H