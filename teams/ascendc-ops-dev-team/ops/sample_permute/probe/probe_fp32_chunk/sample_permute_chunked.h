/**
 * SamplePermute Kernel - Chunked Mode (NEED_CHUNK=1) Probe Implementation
 *
 * Probe task: probe_fp32_chunk
 * TilingKey:  D_T_X=fp32, NEED_CHUNK=1
 * Test shape: [16384, 4]  (m=16384, n=4)
 *
 * This file implements the ProcessChunked() path for the SamplePermute operator.
 * When m is large (e.g. 16384), a single input column cannot fit entirely in UB,
 * so we split the m dimension into chunks of size chunkSize and process each
 * chunk independently.
 */

#ifndef SAMPLE_PERMUTE_CHUNKED_H
#define SAMPLE_PERMUTE_CHUNKED_H

#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "sample_permute_tiling_data.h"

namespace NsSamplePermute {

using namespace AscendC;

template <typename T, int NEED_CHUNK>
class KernelSamplePermute {
    static constexpr bool needCast = !std::is_same_v<T, float>;
    static constexpr int64_t T_SIZE = static_cast<int64_t>(sizeof(T));
    static constexpr int64_t T_ALIGN = 32 / T_SIZE;
    static constexpr int64_t FLOAT_ALIGN = 32 / static_cast<int64_t>(sizeof(float));
    static constexpr int64_t UINT8_ALIGN = 32;  // 32 bytes / 1 byte per uint8

public:
    __aicore__ inline KernelSamplePermute() {}

    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y,
                                const SamplePermuteTilingData& tilingData)
    {
        tiling = tilingData;

        // Multi-core: determine which output rows this core handles
        int64_t blockIdx = GetBlockIdx();
        startRow = blockIdx * tiling.rowsPerCore;
        int64_t usedCoreNum = (tiling.n + tiling.rowsPerCore - 1) / tiling.rowsPerCore;
        bool isTailCore = (blockIdx == usedCoreNum - 1);
        myRows = isTailCore ? tiling.tailRows : tiling.rowsPerCore;

        // Set GM pointers
        gmX.SetGlobalBuffer(reinterpret_cast<__gm__ T*>(x), tiling.m * tiling.n);
        gmY.SetGlobalBuffer(reinterpret_cast<__gm__ uint8_t*>(y), tiling.n * tiling.m);

        // Allocate UB buffers based on chunkSize (not full m)
        // For chunked mode, buffers are sized to hold chunkSize elements
        int64_t chunkAlignedT = CeilDiv(tiling.chunkSize, T_ALIGN) * T_ALIGN;
        int64_t chunkAlignedFloat = CeilDiv(tiling.chunkSize, FLOAT_ALIGN) * FLOAT_ALIGN;
        int64_t chunkAlignedUint8 = CeilDiv(tiling.chunkSize, UINT8_ALIGN) * UINT8_ALIGN;

        // Pipe and buffer allocation
        pipe.InitBuffer(inQueueX, 1, chunkAlignedT * T_SIZE);
        pipe.InitBuffer(outQueueY, 1, chunkAlignedUint8 * sizeof(uint8_t));
        pipe.InitBuffer(fp32Buf, chunkAlignedFloat * sizeof(float));
    }

    __aicore__ inline void Process()
    {
        if constexpr (NEED_CHUNK == 0) {
            ProcessFullLoad();
        } else {
            ProcessChunked();
        }
    }

private:
    // ========================================================================
    // ProcessChunked: split m dimension into chunks
    // ========================================================================
    __aicore__ inline void ProcessChunked()
    {
        for (int64_t row = 0; row < myRows; row++) {
            int64_t colIdx = startRow + row;  // output row = input column
            ProcessOneOutputRowChunked(colIdx);
        }
    }

    __aicore__ inline void ProcessOneOutputRowChunked(int64_t colIdx)
    {
        for (int64_t c = 0; c < tiling.chunkNum; c++) {
            // Determine current chunk size (last chunk may be smaller)
            int64_t curChunkSize = (c == tiling.chunkNum - 1)
                                   ? tiling.tailChunkSize
                                   : tiling.chunkSize;
            int64_t mOffset = c * tiling.chunkSize;

            // --- Step 1: Stride copy from GM to UB ---
            // Read curChunkSize elements from input column colIdx,
            // starting at row mOffset.
            // Source address: x[(mOffset)*n + colIdx]
            // Source stride between elements: n (in units of T elements)
            LocalTensor<T> inputLocal = inQueueX.AllocTensor<T>();

            DataCopyParams copyInParams;
            copyInParams.blockCount = static_cast<uint16_t>(curChunkSize);
            copyInParams.blockLen = 1;       // 1 block = 32 bytes per element transfer
            copyInParams.srcStride = static_cast<uint16_t>(tiling.n - 1);  // skip n-1 blocks between elements
            copyInParams.dstStride = 0;      // destination is contiguous

            DataCopy(inputLocal, gmX[mOffset * tiling.n + colIdx], copyInParams);
            inQueueX.EnQue(inputLocal);

            // --- Step 2: Get input from queue ---
            LocalTensor<T> inputData = inQueueX.DeQue<T>();
            LocalTensor<float> fp32Local = fp32Buf.Get<float>();

            int64_t chunkAlignedFloat = CeilDiv(curChunkSize, FLOAT_ALIGN) * FLOAT_ALIGN;

            // --- Step 3: Cast to fp32 if needed (bf16 path) ---
            if constexpr (needCast) {
                Cast(fp32Local, inputData, RoundMode::CAST_NONE,
                     static_cast<int32_t>(chunkAlignedFloat));
            } else {
                // fp32 input: direct copy to fp32Buf
                DataCopy(fp32Local, inputData, static_cast<int32_t>(chunkAlignedFloat));
            }
            inQueueX.FreeTensor(inputData);

            // --- Step 4: Elementwise operations (all in-place on fp32Buf) ---
            ComputeElementwise(fp32Local, chunkAlignedFloat);

            // --- Step 5: Cast fp32 -> uint8 ---
            LocalTensor<uint8_t> outputLocal = outQueueY.AllocTensor<uint8_t>();
            Cast(outputLocal, fp32Local, RoundMode::CAST_NONE,
                 static_cast<int32_t>(chunkAlignedFloat));
            outQueueY.EnQue(outputLocal);

            // --- Step 6: Write uint8 result to GM ---
            // Output row colIdx, starting at position mOffset
            // y[colIdx * m + mOffset]
            LocalTensor<uint8_t> outputData = outQueueY.DeQue<uint8_t>();

            int64_t chunkAlignedUint8 = CeilDiv(curChunkSize, UINT8_ALIGN) * UINT8_ALIGN;
            DataCopy(gmY[colIdx * tiling.m + mOffset], outputData,
                     static_cast<int32_t>(chunkAlignedUint8));

            outQueueY.FreeTensor(outputData);
        }
    }

    // ========================================================================
    // ComputeElementwise: clamp + scale + round on fp32 buffer
    // ========================================================================
    __aicore__ inline void ComputeElementwise(LocalTensor<float>& fp32Local,
                                               int64_t count)
    {
        int32_t len = static_cast<int32_t>(count);

        // Step 2 - clamp lower: max(x, -1.0)
        Maxs(fp32Local, fp32Local, static_cast<float>(-1.0f), len);

        // Step 3 - clamp upper: min(x, 1.0)
        Mins(fp32Local, fp32Local, static_cast<float>(1.0f), len);

        // Step 4 - linear scale: x * 0.5
        Muls(fp32Local, fp32Local, static_cast<float>(0.5f), len);

        // Step 5 - offset: x + 0.5
        Adds(fp32Local, fp32Local, static_cast<float>(0.5f), len);

        // Step 6 - quantize scale: x * 255
        Muls(fp32Local, fp32Local, static_cast<float>(255.0f), len);

        // Step 7 - round to nearest (half to even)
        Round(fp32Local, fp32Local, len);
    }

    // ========================================================================
    // ProcessFullLoad: placeholder - not the focus of this probe
    // ========================================================================
    __aicore__ inline void ProcessFullLoad()
    {
        // Full-load mode processes the entire column at once (chunkNum == 1).
        // Functionally identical to ProcessChunked with a single iteration.
        ProcessChunked();
    }

private:
    GlobalTensor<T> gmX;         // input [m, n]
    GlobalTensor<uint8_t> gmY;   // output [n, m]

    SamplePermuteTilingData tiling;
    int64_t startRow;      // first output row for this core
    int64_t myRows;        // number of output rows for this core

    TPipe pipe;
    TQue<QuePosition::VECIN, 1> inQueueX;
    TQue<QuePosition::VECOUT, 1> outQueueY;
    TBuf<QuePosition::VECCALC> fp32Buf;
};

} // namespace NsSamplePermute

#endif // SAMPLE_PERMUTE_CHUNKED_H
