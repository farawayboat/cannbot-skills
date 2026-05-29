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
 * \file add_custom.h
 * \brief AddCustom 算子 Kernel 类实现（arch22，DAV_2201）
 *
 * 迭代三实现：
 *   - TK_ELEWISE (MODE=0): 纯逐元素加法（单缓冲）
 *   - TK_BROADCAST (MODE=1): 广播加法（OneDim / MultiDim 子分支）
 *   - 全 dtype 支持：fp16, bf16, fp32（同一计算路径，Add<T> 直接计算）
 *   - 边界处理：空 Tensor 跳过、单元素支持、溢出值原生支持
 *   - 确定性计算：逐元素加法无累加依赖，天然位级可重现
 *
 * 数据流：GM→UB → Add计算 → UB→GM
 *
 * 注意：bf16 和 fp16 在 AscendC 中均为 half 类型，走相同的 Add<T> 路径，
 * 精度差异通过 spec.yaml 中的 tolerance 区分（bf16: rtol=1e-2, atol=1e-2）。
 * DAV_2201 不支持 Cast(bf16→float) 混合精度路径，故统一使用直接计算。
 */

#ifndef ADD_CUSTOM_H
#define ADD_CUSTOM_H

#include "kernel_operator.h"
#include "add_custom_tiling_data.h"
#include "add_custom_tiling_key.h"

using namespace AscendC;

// ============================================================================
// TK_ELEWISE Kernel: 纯逐元素加法（单缓冲）
// 支持所有 dtype：fp16 (half), bf16 (bfloat16_t), fp32 (float)
// 边界处理：空 Tensor 直接跳过，单元素正常处理，NaN/Inf 按 IEEE 754 传播
// ============================================================================
template<typename T>
class KernelAddElewise {
    using Pipe = TPipe;
    using InQueue = TQue<QuePosition::VECIN, 1>;
    using OutQueue = TQue<QuePosition::VECOUT, 1>;

    Pipe pipe;
    InQueue inQueueX;
    InQueue inQueueY;
    OutQueue outQueueZ;

    GlobalTensor<T> inputGMX;
    GlobalTensor<T> inputGMY;
    GlobalTensor<T> outputGMZ;

    int64_t blockLength_;
    int64_t ubLength_;

public:
    __aicore__ inline void Init(GM_ADDR input1, GM_ADDR input2, GM_ADDR output,
                                const AddCustomTilingData& tilingData)
    {
        int64_t remainderLength = tilingData.totalLength - tilingData.blockFormer * GetBlockIdx();
        blockLength_ = (remainderLength > tilingData.blockFormer) ? tilingData.blockFormer : remainderLength;
        ubLength_ = (tilingData.ubFormer > 0) ? tilingData.ubFormer : 1;  // 防止空 Tensor 导致除零

        inputGMX.SetGlobalBuffer((__gm__ T*)input1 + tilingData.blockFormer * GetBlockIdx(), blockLength_);
        inputGMY.SetGlobalBuffer((__gm__ T*)input2 + tilingData.blockFormer * GetBlockIdx(), blockLength_);
        outputGMZ.SetGlobalBuffer((__gm__ T*)output + tilingData.blockFormer * GetBlockIdx(), blockLength_);

        // 空 Tensor 跳过 Buffer 初始化（由 Process 中 early return 处理）
        if (tilingData.totalLength > 0) {
            pipe.InitBuffer(inQueueX, 1, ubLength_ * sizeof(T));
            pipe.InitBuffer(inQueueY, 1, ubLength_ * sizeof(T));
            pipe.InitBuffer(outQueueZ, 1, ubLength_ * sizeof(T));
        }
    }

    __aicore__ inline void Process()
    {
        // 边界处理：空 Tensor 直接跳过
        if (blockLength_ <= 0) {
            return;
        }

        int64_t loopCount = (blockLength_ + ubLength_ - 1) / ubLength_;
        for (int64_t i = 0; i < loopCount; i++) {
            int64_t currentNum = (i == (loopCount - 1)) ? (blockLength_ - ubLength_ * i) : ubLength_;

            // CopyIn: GM → UB
            LocalTensor<T> xLocal = inQueueX.AllocTensor<T>();
            LocalTensor<T> yLocal = inQueueY.AllocTensor<T>();
            DataCopyParams copyParams;
            copyParams.blockCount = 1;
            copyParams.blockLen = currentNum * sizeof(T);
            copyParams.srcStride = 0;
            copyParams.dstStride = 0;
            DataCopyPad(xLocal, inputGMX[i * ubLength_], copyParams, {false, 0, 0, 0});
            DataCopyPad(yLocal, inputGMY[i * ubLength_], copyParams, {false, 0, 0, 0});
            inQueueX.EnQue(xLocal);
            inQueueY.EnQue(yLocal);

            // Compute: output = input1 + input2
            // 全 dtype（fp16/bf16/fp32）使用统一的 Add<T> 路径
            // NaN/Inf 按 IEEE 754 自动传播
            xLocal = inQueueX.DeQue<T>();
            yLocal = inQueueY.DeQue<T>();

            LocalTensor<T> zLocal = outQueueZ.AllocTensor<T>();
            Add(zLocal, xLocal, yLocal, currentNum);
            outQueueZ.EnQue<T>(zLocal);

            inQueueX.FreeTensor(xLocal);
            inQueueY.FreeTensor(yLocal);

            // CopyOut: UB → GM
            LocalTensor<T> zLocalOut = outQueueZ.DeQue<T>();
            DataCopyParams copyOutParams;
            copyOutParams.blockCount = 1;
            copyOutParams.blockLen = currentNum * sizeof(T);
            copyOutParams.srcStride = 0;
            copyOutParams.dstStride = 0;
            DataCopyPad(outputGMZ[i * ubLength_], zLocalOut, copyOutParams);
            outQueueZ.FreeTensor(zLocalOut);
        }
    }
};

// ============================================================================
// TK_BROADCAST Kernel: 广播加法
// 子分支：
//   - OneDim (shapeLen==1): 标量检测 → Adds / Add
//   - MultiDim (shapeLen>1): 基于 stride 的外层循环 + 内层连续 Add
// 边界处理：空 Tensor 跳过、单元素/标量正常处理
// ============================================================================
template<typename T>
class KernelAddBrc {
    using Pipe = TPipe;
    using InQueue = TQue<QuePosition::VECIN, 1>;
    using OutQueue = TQue<QuePosition::VECOUT, 1>;

    Pipe pipe;
    InQueue inQueueX;
    InQueue inQueueY;
    OutQueue outQueueZ;

    // GM 基地址
    __gm__ T* input1Gm;
    __gm__ T* input2Gm;
    __gm__ T* outputGm;

    AddCustomTilingData tiling;
    bool isInput1Scalar;
    bool isInput2Scalar;
    bool isOneDim;   // true: OneDim 分支, false: MultiDim 分支

public:
    __aicore__ inline KernelAddBrc() {}

    __aicore__ inline void Init(GM_ADDR input1, GM_ADDR input2, GM_ADDR output,
                                const AddCustomTilingData& tilingData)
    {
        // 拷贝 TilingData 到本地（防止空 Tensor 除零）
        tiling.totalLength = tilingData.totalLength;
        tiling.coreNum = tilingData.coreNum;
        tiling.shapeLen = tilingData.shapeLen;
        tiling.ubSplitAxis = tilingData.ubSplitAxis;
        tiling.ubFormerBrc = tilingData.ubFormerBrc > 0 ? tilingData.ubFormerBrc : 1;
        tiling.ubOuter = tilingData.ubOuter;
        tiling.ubTailBrc = tilingData.ubTailBrc > 0 ? tilingData.ubTailBrc : 1;
        tiling.dimProductBeforeUbInner = tilingData.dimProductBeforeUbInner > 0 ? tilingData.dimProductBeforeUbInner : 1;
        for (int64_t i = 0; i < BROADCAST_DIMS_MAX; i++) {
            tiling.outputDims[i] = tilingData.outputDims[i];
            tiling.input0Strides[i] = tilingData.input0Strides[i];
            tiling.input1Strides[i] = tilingData.input1Strides[i];
            tiling.outputStrides[i] = tilingData.outputStrides[i];
        }

        input1Gm = (__gm__ T*)input1;
        input2Gm = (__gm__ T*)input2;
        outputGm = (__gm__ T*)output;

        // 分支判断
        isOneDim = (tiling.shapeLen == 1);
        if (isOneDim) {
            isInput1Scalar = (tiling.input0Strides[0] == 0);
            isInput2Scalar = (tiling.input1Strides[0] == 0);
        } else {
            isInput1Scalar = false;
            isInput2Scalar = false;
        }

        // 空 Tensor 跳过 Buffer 初始化
        if (tiling.totalLength <= 0) {
            return;
        }

        // 初始化 UB Buffer
        int64_t bufSize = tiling.ubFormerBrc * sizeof(T);
        pipe.InitBuffer(inQueueX, 1, bufSize);
        pipe.InitBuffer(inQueueY, 1, bufSize);
        pipe.InitBuffer(outQueueZ, 1, bufSize);
    }

    __aicore__ inline void Process()
    {
        // 边界处理：空 Tensor 直接跳过
        if (tiling.totalLength <= 0) {
            return;
        }

        if (isOneDim) {
            ProcessOneDim();
        } else {
            ProcessMultiDim();
        }
    }

private:
    // ------------------------------------------------------------------
    // OneDim 分支（shapeLen == 1）
    // 支持标量检测（stride==0），使用 Adds/Add 统一路径
    // ------------------------------------------------------------------
    __aicore__ inline void ProcessOneDim()
    {
        int64_t curLen = tiling.ubFormerBrc;

        if (isInput2Scalar && !isInput1Scalar) {
            // 路径 A: input2 是标量 → Adds(output, input1, scalar)
            ProcessOneDimAdds(input1Gm, input2Gm[0], curLen);
        } else if (isInput1Scalar && !isInput2Scalar) {
            // 路径 B: input1 是标量 → Adds(output, input2, scalar)
            ProcessOneDimAdds(input2Gm, input1Gm[0], curLen);
        } else {
            // 路径 C: 两者均为向量或两者均为标量 → Add
            ProcessOneDimAdd(input1Gm, input2Gm, curLen);
        }
    }

    __aicore__ inline void ProcessOneDimAdds(__gm__ T* vecGm, T scalar, int64_t count)
    {
        LocalTensor<T> vecLocal = inQueueX.AllocTensor<T>();
        GlobalTensor<T> vecGmSlice;
        vecGmSlice.SetGlobalBuffer(vecGm, count);
        DataCopyPad(vecLocal, vecGmSlice,
            DataCopyParams{1, static_cast<uint16_t>(count * sizeof(T)), 0, 0},
            DataCopyPadParams{false, 0, 0, 0});
        inQueueX.EnQue(vecLocal);

        vecLocal = inQueueX.DeQue<T>();
        LocalTensor<T> outLocal = outQueueZ.AllocTensor<T>();
        Adds(outLocal, vecLocal, scalar, static_cast<uint16_t>(count));
        outQueueZ.EnQue(outLocal);
        inQueueX.FreeTensor(vecLocal);

        outLocal = outQueueZ.DeQue<T>();
        GlobalTensor<T> dstGmSlice;
        dstGmSlice.SetGlobalBuffer(outputGm, count);
        DataCopyPad(dstGmSlice, outLocal,
            DataCopyParams{1, static_cast<uint16_t>(count * sizeof(T)), 0, 0});
        outQueueZ.FreeTensor(outLocal);
    }

    __aicore__ inline void ProcessOneDimAdd(__gm__ T* xGm, __gm__ T* yGm, int64_t count)
    {
        LocalTensor<T> xLocal = inQueueX.AllocTensor<T>();
        LocalTensor<T> yLocal = inQueueY.AllocTensor<T>();
        GlobalTensor<T> xGmSlice;
        xGmSlice.SetGlobalBuffer(xGm, count);
        GlobalTensor<T> yGmSlice;
        yGmSlice.SetGlobalBuffer(yGm, count);
        DataCopyPad(xLocal, xGmSlice,
            DataCopyParams{1, static_cast<uint16_t>(count * sizeof(T)), 0, 0},
            DataCopyPadParams{false, 0, 0, 0});
        DataCopyPad(yLocal, yGmSlice,
            DataCopyParams{1, static_cast<uint16_t>(count * sizeof(T)), 0, 0},
            DataCopyPadParams{false, 0, 0, 0});
        inQueueX.EnQue(xLocal);
        inQueueY.EnQue(yLocal);

        xLocal = inQueueX.DeQue<T>();
        yLocal = inQueueY.DeQue<T>();
        LocalTensor<T> outLocal = outQueueZ.AllocTensor<T>();
        Add(outLocal, xLocal, yLocal, static_cast<uint16_t>(count));
        outQueueZ.EnQue(outLocal);
        inQueueX.FreeTensor(xLocal);
        inQueueY.FreeTensor(yLocal);

        outLocal = outQueueZ.DeQue<T>();
        GlobalTensor<T> dstGmSlice;
        dstGmSlice.SetGlobalBuffer(outputGm, count);
        DataCopyPad(dstGmSlice, outLocal,
            DataCopyParams{1, static_cast<uint16_t>(count * sizeof(T)), 0, 0});
        outQueueZ.FreeTensor(outLocal);
    }

    // ------------------------------------------------------------------
    // MultiDim 分支（shapeLen > 1）
    // 基于 ubSplitAxis 的外层循环 + 内层连续 Add
    // ------------------------------------------------------------------
    __aicore__ inline void ProcessMultiDim()
    {
        int64_t innerSize = tiling.dimProductBeforeUbInner;
        int64_t outerTotal = tiling.ubOuter;

        for (int64_t outerIdx = 0; outerIdx < outerTotal; outerIdx++) {
            int64_t curInner = (outerIdx == outerTotal - 1) ? tiling.ubTailBrc : innerSize;

            // 基于外层索引计算两个输入的 GM 偏移量
            int64_t gmOffset0 = 0;
            int64_t gmOffset1 = 0;
            int64_t tmp = outerIdx;
            for (int64_t d = tiling.ubSplitAxis - 1; d >= 0; d--) {
                int64_t coord = tmp % tiling.outputDims[d];
                tmp /= tiling.outputDims[d];
                gmOffset0 += coord * tiling.input0Strides[d];
                gmOffset1 += coord * tiling.input1Strides[d];
            }

            // 输出偏移（线性行优先）
            int64_t gmOffsetOut = outerIdx * innerSize;

            // 处理内层连续块
            ProcessMultiDimChunk(gmOffset0, gmOffset1, gmOffsetOut, curInner);
        }
    }

    __aicore__ inline void ProcessMultiDimChunk(int64_t off0, int64_t off1, int64_t offOut, int64_t count)
    {
        // CopyIn with pipeline sync
        LocalTensor<T> xLocal = inQueueX.AllocTensor<T>();
        LocalTensor<T> yLocal = inQueueY.AllocTensor<T>();
        GlobalTensor<T> xGmSlice;
        xGmSlice.SetGlobalBuffer(input1Gm + off0, count);
        GlobalTensor<T> yGmSlice;
        yGmSlice.SetGlobalBuffer(input2Gm + off1, count);
        DataCopyPad(xLocal, xGmSlice,
            DataCopyParams{1, static_cast<uint16_t>(count * sizeof(T)), 0, 0},
            DataCopyPadParams{false, 0, 0, 0});
        DataCopyPad(yLocal, yGmSlice,
            DataCopyParams{1, static_cast<uint16_t>(count * sizeof(T)), 0, 0},
            DataCopyPadParams{false, 0, 0, 0});
        inQueueX.EnQue(xLocal);
        inQueueY.EnQue(yLocal);

        // Compute with pipeline sync
        xLocal = inQueueX.DeQue<T>();
        yLocal = inQueueY.DeQue<T>();
        LocalTensor<T> zLocal = outQueueZ.AllocTensor<T>();
        Add(zLocal, xLocal, yLocal, static_cast<uint16_t>(count));
        outQueueZ.EnQue(zLocal);
        inQueueX.FreeTensor(xLocal);
        inQueueY.FreeTensor(yLocal);

        // CopyOut with pipeline sync
        zLocal = outQueueZ.DeQue<T>();
        GlobalTensor<T> zGmSlice;
        zGmSlice.SetGlobalBuffer(outputGm + offOut, count);
        DataCopyPad(zGmSlice, zLocal,
            DataCopyParams{1, static_cast<uint16_t>(count * sizeof(T)), 0, 0});
        outQueueZ.FreeTensor(zLocal);
    }
};

#endif // ADD_CUSTOM_H
