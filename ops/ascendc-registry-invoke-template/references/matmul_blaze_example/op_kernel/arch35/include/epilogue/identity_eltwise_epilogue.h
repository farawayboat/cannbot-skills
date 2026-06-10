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
 * \file identity_eltwise_epilogue.h
 * \brief Identity Epilogue — 最简 eltwise 后处理模板
 *
 * [MODIFY] 本文件是 Identity Epilogue 的泛化版本，作为 eltwise 后处理的基线参考。
 * 它仅做 Cast(L0C→Output) + DataCopyPad(UB→GM)，无额外 eltwise 计算。
 *
 * 所有自定义 Epilogue 必须满足三接口合约：
 *   1) using Params = ...      — 参数类型（至少包含 output GM 地址）
 *   2) void Init(Params, l1M, l1N, problemShape) — 初始化 UB 布局
 *   3) void operator()(BlockShape, gmOffset, flagId)  — 逐 tile 处理 + 写出 + SetFlag
 *
 * 本文件泛化支持：
 *   - L0CDataType: int32_t (int8×int8), float (bf16/fp16/fp32 matmul)
 *   - OutputType:  bfloat16_t, half_t, float — 可根据算子输出需求选择
 *   - ComputeType: float — 中间计算类型
 *
 * 关键 CV 同步规则：
 *   - 在 CrossCoreSetFlag(AIV→AIC) 之前必须调用 PipeBarrier<PIPE_ALL>()
 *   - 确保 AIV 对 UB 数据的 V 读取完成，避免 AIC 提前覆盖 UB
 */

#ifndef EPILOGUE_IDENTITY_ELTWISE_EPILOGUE_H
#define EPILOGUE_IDENTITY_ELTWISE_EPILOGUE_H

#if ASC_DEVKIT_MAJOR >= 9
#include "kernel_basic_intf.h"
#else
#include "kernel_operator.h"
#include "kernel_operator_intf.h"
#endif

#include "epilogue/cv_sync_constants.h"
#include "kernel_utils/common_utils.h"

using namespace AscendC;

#ifdef __CCE_AICORE__

// [MODIFY] 泛化 Epilogue 模板 — 可替换 L0CDataType/OutputType 以适配不同 matmul 输入组合
//   L0CDataType: int8×int8 → int32_t; bf16/fp16/fp32 → float
//   OutputType: 根据算子输出需求选择 bfloat16_t / half_t / float
//   ComputeType: 中间计算类型，通常为 float
template <typename L0CDataType_ = int32_t, typename OutputType_ = bfloat16_t, typename ComputeType_ = float>
class IdentityEltwiseEpilogue {
public:
    using L0CDataType = L0CDataType_;
    using OutputType = OutputType_;
    using ComputeType = ComputeType_;

    static constexpr uint16_t ZERO_FLAG = 0;
    static constexpr uint16_t AIC_SYNC_AIV_MODE_4 = CvSync::MODE;

    static constexpr uint32_t UB_SIZE = 248 * 1024;

    struct Params {
        GM_ADDR outputGmAddr{nullptr};
    };

    using BlockShape = AscendC::Shape<int64_t, int64_t, int64_t, int64_t>;
    using ProblemShape = AscendC::Shape<int64_t, int64_t, int64_t, int64_t>;

    AscendC::LocalTensor<L0CDataType> cLocal_{AscendC::TPosition::VECIN, 0, UB_SIZE};
    AscendC::LocalTensor<ComputeType> computeLocal_{AscendC::TPosition::VECIN, 0, UB_SIZE};
    AscendC::LocalTensor<OutputType> castLocal_{AscendC::TPosition::VECIN, 0, UB_SIZE};
    AscendC::GlobalTensor<OutputType> outputGlobal_;
    ProblemShape problemShape_;

    int64_t nAlign_{0};
    int64_t nAlignCast_{0};
    int64_t stageRows_{0};

    __aicore__ inline void Init(
        Params const& params, int64_t l1M, int64_t l1N, ProblemShape& problemShape)
    {
        constexpr int64_t ALIGN_L0C = 32 / sizeof(L0CDataType);
        nAlign_ = ::CeilDiv(l1N, ALIGN_L0C) * ALIGN_L0C;

        constexpr int64_t ALIGN_OUTPUT = 32 / sizeof(OutputType);
        nAlignCast_ = ::CeilDiv(l1N, ALIGN_OUTPUT) * ALIGN_OUTPUT;

        int64_t splitTaskRation = static_cast<int64_t>(AscendC::GetTaskRation());
        int64_t l1MSplit = ::CeilDiv(l1M, splitTaskRation);
        int64_t matmulAreaBytes = l1MSplit * nAlign_ * sizeof(L0CDataType);
        int64_t computeAreaBytes = l1MSplit * nAlign_ * sizeof(ComputeType);
        int64_t remainBytes = UB_SIZE - matmulAreaBytes - computeAreaBytes;
        int64_t maxCastRows = remainBytes / (nAlign_ * sizeof(OutputType));
        stageRows_ = maxCastRows;

        int64_t computeElemOffset = l1MSplit * nAlign_;
        computeLocal_ = cLocal_[computeElemOffset].template ReinterpretCast<ComputeType>();

        int64_t castByteOffset = matmulAreaBytes + computeAreaBytes;
        castLocal_ = cLocal_[castByteOffset / sizeof(L0CDataType)].template ReinterpretCast<OutputType>();

        problemShape_ = problemShape;
        outputGlobal_.SetGlobalBuffer(reinterpret_cast<__gm__ OutputType*>(params.outputGmAddr));
    }

    __aicore__ inline auto GetTensor() { return cLocal_; }

    __aicore__ inline void operator()(
        BlockShape const& blockShape, int64_t dstOffset, int64_t flagId = CvSync::AIV_TO_AIC_FLAG)
    {
        int64_t blockShapeM = Get<0>(blockShape);
        int64_t blockShapeN = Get<1>(blockShape);

        int64_t halfM = ::CeilDiv(blockShapeM, AscendC::GetTaskRation());
        blockShapeM = ((static_cast<uint64_t>(blockShapeM) & 1UL) > 0UL)
                          ? (halfM - AscendC::GetSubBlockIdx()) : halfM;

        if (blockShapeM <= 0) {
            AscendC::CrossCoreSetFlag<AIC_SYNC_AIV_MODE_4, PIPE_MTE3>(flagId);
            return;
        }

        int64_t N = Get<MNK_N>(problemShape_);

        int64_t curStageRows = AscendC::Std::min(stageRows_, halfM);
        if (curStageRows <= 0) {
            AscendC::CrossCoreSetFlag<AIC_SYNC_AIV_MODE_4, PIPE_MTE3>(flagId);
            return;
        }

        int64_t stageOffset = 0;
        int64_t totalRows = halfM;

        while (stageOffset < totalRows) {
            int64_t rowsThisStage = AscendC::Std::min(curStageRows, totalRows - stageOffset);

            // [MODIFY] 这里是 eltwise 后处理的核心位置
            //   Identity: 仅做 L0CDataType → ComputeType → OutputType 的 Cast
            //   自定义 Epilogue: 在 Cast 之后插入 eltwise 计算（ReLU/Sigmoid/Gelu 等）
            for (int64_t row = 0; row < rowsThisStage; row++) {
                // Step 1: Cast L0C → ComputeType (float)
                AscendC::Cast(computeLocal_[row * nAlign_],
                              cLocal_[(stageOffset + row) * nAlign_],
                              AscendC::RoundMode::CAST_RINT,
                              static_cast<uint32_t>(blockShapeN));
                // Step 2: Cast ComputeType → OutputType
                AscendC::Cast(castLocal_[row * nAlignCast_],
                              computeLocal_[row * nAlign_],
                              AscendC::RoundMode::CAST_RINT,
                              static_cast<uint32_t>(blockShapeN));
            }

            AscendC::SetFlag<AscendC::HardEvent::V_MTE3>(ZERO_FLAG);
            AscendC::WaitFlag<AscendC::HardEvent::V_MTE3>(ZERO_FLAG);

            {
                int64_t gmRowOffset = dstOffset + stageOffset * N;
                gmRowOffset += AscendC::GetSubBlockIdx() * halfM * N;
                uint16_t nRows = static_cast<uint16_t>(rowsThisStage);
                uint32_t rowBytes = static_cast<uint32_t>(blockShapeN * sizeof(OutputType));
                uint32_t gmRowGap = static_cast<uint32_t>((N - blockShapeN) * sizeof(OutputType));
                int64_t ubRowGapBytes = (nAlignCast_ - blockShapeN) * static_cast<int64_t>(sizeof(OutputType));
                AscendC::DataCopyExtParams outParams{nRows, rowBytes, static_cast<uint32_t>(ubRowGapBytes), gmRowGap, 0};
                AscendC::DataCopyPad<OutputType>(outputGlobal_[gmRowOffset], castLocal_, outParams);
            }

            stageOffset += rowsThisStage;
        }

        AscendC::PipeBarrier<PIPE_ALL>();
        AscendC::CrossCoreSetFlag<AIC_SYNC_AIV_MODE_4, PIPE_MTE3>(flagId);
    }

    __host_aicore__ static Params InitParams(Params const& args) { return args; }
};

#endif // __CCE_AICORE__

#endif // EPILOGUE_IDENTITY_ELTWISE_EPILOGUE_H