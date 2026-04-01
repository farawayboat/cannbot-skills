/*!
 * \file add_rms_norm.h
 * \brief AddRmsNorm kernel implementation (arch32 / Ascend910B)
 *
 * Template parameters:
 *   - T: input data type (half / bfloat16_t / float)
 *   - NEED_CHUNK: 0 = full-load mode, 1 = chunked mode
 *
 * Computation:
 *   x = x1 + x2                             (residual add)
 *   rms = sqrt(mean(x^2) + epsilon)         (RMS)
 *   y = (x / rms) * gamma                   (normalize + scale)
 *   outputs: y (normalized), x (residual sum)
 */
#ifndef ADD_RMS_NORM_H
#define ADD_RMS_NORM_H

#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "add_rms_norm_tiling_data.h"
#include "add_rms_norm_tiling_key.h"

namespace NsAddRmsNorm {

using namespace AscendC;

template <typename T, int NEED_CHUNK>
class KernelAddRmsNorm {
    static constexpr bool needCast = !std::is_same_v<T, float>;
    static constexpr int64_t ALIGN_ELEMENTS = 32 / static_cast<int64_t>(sizeof(T));
    static constexpr int64_t FLOAT_ALIGN = 32 / static_cast<int64_t>(sizeof(float));

public:
    __aicore__ inline KernelAddRmsNorm() {}
    __aicore__ inline void Init(GM_ADDR x1, GM_ADDR x2, GM_ADDR gamma,
                                GM_ADDR y, GM_ADDR rstd, GM_ADDR x_out,
                                const AddRmsNormTilingData& tilingData);
    __aicore__ inline void Process();

private:
    __aicore__ inline void ProcessFullLoad();
    __aicore__ inline void ProcessChunked();

private:
    GlobalTensor<T> gmX1;
    GlobalTensor<T> gmX2;
    GlobalTensor<T> gmGamma;
    GlobalTensor<T> gmY;
    GlobalTensor<float> gmRstd;
    GlobalTensor<T> gmXOut;

    AddRmsNormTilingData tiling;
    int64_t startRow;
    int64_t myRows;
    int64_t hiddenAligned;
    int64_t floatAligned;
};

template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelAddRmsNorm<T, NEED_CHUNK>::Init(
    GM_ADDR x1, GM_ADDR x2, GM_ADDR gamma,
    GM_ADDR y, GM_ADDR rstd, GM_ADDR x_out,
    const AddRmsNormTilingData& tilingData)
{
    tiling = tilingData;

    // Multi-core: determine which rows this core handles
    int64_t blockIdx = GetBlockIdx();
    startRow = blockIdx * tiling.rowsPerCore;
    int64_t usedCoreNum = (tiling.totalRows + tiling.rowsPerCore - 1) / tiling.rowsPerCore;
    bool isTailCore = (blockIdx == usedCoreNum - 1);
    myRows = isTailCore ? tiling.tailRows : tiling.rowsPerCore;

    // Alignment
    int64_t typeAlign = 32 / static_cast<int64_t>(sizeof(T));
    hiddenAligned = ((tiling.hiddenSize + typeAlign - 1) / typeAlign) * typeAlign;
    floatAligned = ((tiling.hiddenSize + FLOAT_ALIGN - 1) / FLOAT_ALIGN) * FLOAT_ALIGN;

    // Set GM pointers
    int64_t totalElements = tiling.totalRows * tiling.hiddenSize;
    gmX1.SetGlobalBuffer((__gm__ T*)x1, totalElements);
    gmX2.SetGlobalBuffer((__gm__ T*)x2, totalElements);
    gmGamma.SetGlobalBuffer((__gm__ T*)gamma, tiling.hiddenSize);
    gmY.SetGlobalBuffer((__gm__ T*)y, totalElements);
    gmRstd.SetGlobalBuffer((__gm__ float*)rstd, tiling.totalRows);
    gmXOut.SetGlobalBuffer((__gm__ T*)x_out, totalElements);
}

template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelAddRmsNorm<T, NEED_CHUNK>::Process()
{
    if constexpr (NEED_CHUNK == 0) {
        ProcessFullLoad();
    } else {
        ProcessChunked();
    }
}

// ============================================================
// Full-load mode: entire hiddenSize fits in UB
// TPipe and TBuf are allocated once outside the row loop to avoid
// repeated construction/destruction (which causes opc compiler issues).
// ============================================================
template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelAddRmsNorm<T, NEED_CHUNK>::ProcessFullLoad()
{
    int64_t H = tiling.hiddenSize;
    int64_t hAligned = hiddenAligned;
    int64_t fAligned = floatAligned;

    // Allocate TPipe and all TBuf once for the entire row loop
    TPipe pipe;

    int64_t typeBufBytes = hAligned * sizeof(T);
    int64_t fp32BufBytes = fAligned * sizeof(float);
    int64_t reduceTmpBytes = 8192;

    TBuf<TPosition::VECCALC> x1TBuf, x2TBuf, xFp32TBuf, squareTBuf;
    TBuf<TPosition::VECCALC> gammaTBuf, reduceTmpTBuf, yTBuf, xOutTBuf;

    pipe.InitBuffer(x1TBuf, typeBufBytes);
    pipe.InitBuffer(x2TBuf, typeBufBytes);
    pipe.InitBuffer(xFp32TBuf, fp32BufBytes);
    pipe.InitBuffer(squareTBuf, fp32BufBytes);
    pipe.InitBuffer(gammaTBuf, typeBufBytes);
    pipe.InitBuffer(reduceTmpTBuf, reduceTmpBytes);
    pipe.InitBuffer(yTBuf, typeBufBytes);
    pipe.InitBuffer(xOutTBuf, typeBufBytes);

    TBuf<TPosition::VECCALC> gammaFp32TBuf;
    if constexpr (needCast) {
        pipe.InitBuffer(gammaFp32TBuf, fp32BufBytes);
    }

    LocalTensor<T> x1Buf = x1TBuf.Get<T>();
    LocalTensor<T> x2Buf = x2TBuf.Get<T>();
    LocalTensor<float> xFp32Buf = xFp32TBuf.Get<float>();
    LocalTensor<float> squareBuf = squareTBuf.Get<float>();
    LocalTensor<T> gammaBuf = gammaTBuf.Get<T>();
    LocalTensor<float> reduceTmpBuf = reduceTmpTBuf.Get<float>();
    LocalTensor<T> yBuf = yTBuf.Get<T>();
    LocalTensor<T> xOutBuf = xOutTBuf.Get<T>();
    LocalTensor<float> gammaFp32Buf;
    if constexpr (needCast) {
        gammaFp32Buf = gammaFp32TBuf.Get<float>();
    }

    for (int64_t r = 0; r < myRows; r++) {
        int64_t rowIdx = startRow + r;
        int64_t rowOffset = rowIdx * H;

        // --- CopyIn: GM -> UB ---
        DataCopyParams copyParams;
        copyParams.blockCount = 1;
        copyParams.blockLen = H * sizeof(T);
        copyParams.srcStride = 0;
        copyParams.dstStride = 0;
        // isPad=true with paddingValue=0 ensures padding elements are zero,
        // preventing ReduceSum from accumulating non-zero padding values.
        DataCopyPad(x1Buf, gmX1[rowOffset], copyParams, {true, 0, 0, 0});
        DataCopyPad(x2Buf, gmX2[rowOffset], copyParams, {true, 0, 0, 0});
        DataCopyPad(gammaBuf, gmGamma[0], copyParams, {true, 0, 0, 0});
        PipeBarrier<PIPE_ALL>();

        // --- Compute ---

        // Step 1: Residual Add: x = x1 + x2 (in original dtype)
        Add(x1Buf, x1Buf, x2Buf, hAligned);
        // x1Buf now holds x (residual sum) in original dtype

        if constexpr (needCast) {
            Cast(xFp32Buf, x1Buf, RoundMode::CAST_NONE, fAligned);
        } else {
            DataCopy(xFp32Buf, x1Buf.template ReinterpretCast<float>(), fAligned);
        }

        // Step 2: Square: x^2
        Mul(squareBuf, xFp32Buf, xFp32Buf, fAligned);

        // Step 3: ReduceSum: sum(x^2)
        // Use actual hiddenSize (not aligned count) so padding zeros are excluded.
        ReduceSum(squareBuf, squareBuf, reduceTmpBuf, static_cast<int32_t>(H));
        PipeBarrier<PIPE_V>();

        // Step 4: variance = sum/H + epsilon, rms = sqrt(variance), invRms = 1/rms
        Muls(squareBuf, squareBuf, 1.0f / static_cast<float>(H), FLOAT_ALIGN);
        Adds(squareBuf, squareBuf, tiling.epsilon, FLOAT_ALIGN);
        Sqrt(squareBuf, squareBuf, FLOAT_ALIGN);
        PipeBarrier<PIPE_V>();
        float invRms = 1.0f / squareBuf.GetValue(0);

        // Write rstd (1/rms) to GM
        gmRstd.SetValue(rowIdx, invRms);

        // Step 5: Normalize: norm = x * invRms
        Muls(xFp32Buf, xFp32Buf, invRms, fAligned);

        // Step 6: Scale: y = norm * gamma
        if constexpr (needCast) {
            Cast(gammaFp32Buf, gammaBuf, RoundMode::CAST_NONE, fAligned);
            Mul(xFp32Buf, xFp32Buf, gammaFp32Buf, fAligned);
        } else {
            Mul(xFp32Buf, xFp32Buf, gammaBuf.template ReinterpretCast<float>(), fAligned);
        }

        // Step 7: Cast results back to original dtype
        if constexpr (needCast) {
            Cast(yBuf, xFp32Buf, RoundMode::CAST_ROUND, hAligned);
            DataCopy(xOutBuf, x1Buf, hAligned);
        } else {
            DataCopy(yBuf.template ReinterpretCast<float>(), xFp32Buf, fAligned);
            DataCopy(xOutBuf, x1Buf, hAligned);
        }
        PipeBarrier<PIPE_V>();

        // --- CopyOut: UB -> GM ---
        DataCopyParams outParams;
        outParams.blockCount = 1;
        outParams.blockLen = H * sizeof(T);
        outParams.srcStride = 0;
        outParams.dstStride = 0;
        DataCopyPad(gmY[rowOffset], yBuf, outParams);
        DataCopyPad(gmXOut[rowOffset], xOutBuf, outParams);
        PipeBarrier<PIPE_ALL>();
    }
}

// ============================================================
// Chunked mode: hidden_size too large, process in chunks
// Per-row TPipe allocation for proven stability.
// ============================================================
template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelAddRmsNorm<T, NEED_CHUNK>::ProcessChunked()
{
    for (int64_t r = 0; r < myRows; r++) {
        int64_t rowIdx = startRow + r;
        int64_t rowOffset = rowIdx * tiling.hiddenSize;

        int64_t H = tiling.hiddenSize;
        int64_t chunkSz = tiling.chunkSize;
        int64_t numChunks = tiling.chunkNum;
        int64_t tailChunkSz = tiling.tailChunkSize;

        int64_t typeAlign = 32 / static_cast<int64_t>(sizeof(T));
        int64_t chunkAligned = ((chunkSz + typeAlign - 1) / typeAlign) * typeAlign;
        int64_t chunkFloatAligned = ((chunkSz + FLOAT_ALIGN - 1) / FLOAT_ALIGN) * FLOAT_ALIGN;

        TPipe pipe;
        int64_t chunkBufBytes = chunkAligned * sizeof(T);
        int64_t chunkFp32Bytes = chunkFloatAligned * sizeof(float);
        int64_t reduceTmpBytes = 8192;

        TBuf<TPosition::VECCALC> x1TBuf, x2TBuf, xFp32TBuf, squareTBuf;
        TBuf<TPosition::VECCALC> gammaTBuf, reduceTmpTBuf;

        pipe.InitBuffer(x1TBuf, chunkBufBytes);
        pipe.InitBuffer(x2TBuf, chunkBufBytes);
        pipe.InitBuffer(xFp32TBuf, chunkFp32Bytes);
        pipe.InitBuffer(squareTBuf, chunkFp32Bytes);
        pipe.InitBuffer(gammaTBuf, chunkBufBytes);
        pipe.InitBuffer(reduceTmpTBuf, reduceTmpBytes);

        TBuf<TPosition::VECCALC> gammaFp32TBuf;
        if constexpr (needCast) {
            pipe.InitBuffer(gammaFp32TBuf, chunkFp32Bytes);
        }

        LocalTensor<T> x1Buf = x1TBuf.Get<T>();
        LocalTensor<T> x2Buf = x2TBuf.Get<T>();
        LocalTensor<float> xFp32Buf = xFp32TBuf.Get<float>();
        LocalTensor<float> squareBuf = squareTBuf.Get<float>();
        LocalTensor<T> gammaBuf = gammaTBuf.Get<T>();
        LocalTensor<float> reduceTmpBuf = reduceTmpTBuf.Get<float>();
        LocalTensor<float> gammaFp32Buf;
        if constexpr (needCast) {
            gammaFp32Buf = gammaFp32TBuf.Get<float>();
        }

        float sumSquare = 0.0f;

        // === Pass 1: Add + write back x + accumulate sum(x^2) ===
        for (int64_t c = 0; c < numChunks; c++) {
            int64_t curChunkSz = (c == numChunks - 1) ? tailChunkSz : chunkSz;
            int64_t curAligned = ((curChunkSz + typeAlign - 1) / typeAlign) * typeAlign;
            int64_t curFloatAligned = ((curChunkSz + FLOAT_ALIGN - 1) / FLOAT_ALIGN) * FLOAT_ALIGN;
            int64_t chunkOffset = c * chunkSz;

            DataCopyParams copyParams;
            copyParams.blockCount = 1;
            copyParams.blockLen = curChunkSz * sizeof(T);
            copyParams.srcStride = 0;
            copyParams.dstStride = 0;
            DataCopyPad(x1Buf, gmX1[rowOffset + chunkOffset], copyParams, {true, 0, 0, 0});
            DataCopyPad(x2Buf, gmX2[rowOffset + chunkOffset], copyParams, {true, 0, 0, 0});
            PipeBarrier<PIPE_ALL>();

            Add(x1Buf, x1Buf, x2Buf, curAligned);
            PipeBarrier<PIPE_V>();

            DataCopyParams outParams;
            outParams.blockCount = 1;
            outParams.blockLen = curChunkSz * sizeof(T);
            outParams.srcStride = 0;
            outParams.dstStride = 0;
            DataCopyPad(gmXOut[rowOffset + chunkOffset], x1Buf, outParams);

            if constexpr (needCast) {
                Cast(xFp32Buf, x1Buf, RoundMode::CAST_NONE, curFloatAligned);
            } else {
                DataCopy(xFp32Buf, x1Buf.template ReinterpretCast<float>(), curFloatAligned);
            }

            Mul(squareBuf, xFp32Buf, xFp32Buf, curFloatAligned);
            ReduceSum(squareBuf, squareBuf, reduceTmpBuf, static_cast<int32_t>(curChunkSz));
            PipeBarrier<PIPE_V>();

            sumSquare += squareBuf.GetValue(0);
        }

        // Compute invRms
        squareBuf.SetValue(0, sumSquare / static_cast<float>(H) + tiling.epsilon);
        PipeBarrier<PIPE_V>();
        Sqrt(squareBuf, squareBuf, FLOAT_ALIGN);
        PipeBarrier<PIPE_V>();
        float rmsVal = squareBuf.GetValue(0);
        float invRms = 1.0f / rmsVal;

        // Write rstd (1/rms) to GM
        gmRstd.SetValue(rowIdx, invRms);

        // Ensure all Pass 1 GM writes (xOut via MTE3) complete before Pass 2 reads them
        PipeBarrier<PIPE_ALL>();

        // === Pass 2: Normalize + scale -> write back y ===
        for (int64_t c = 0; c < numChunks; c++) {
            int64_t curChunkSz = (c == numChunks - 1) ? tailChunkSz : chunkSz;
            int64_t curAligned = ((curChunkSz + typeAlign - 1) / typeAlign) * typeAlign;
            int64_t curFloatAligned = ((curChunkSz + FLOAT_ALIGN - 1) / FLOAT_ALIGN) * FLOAT_ALIGN;
            int64_t chunkOffset = c * chunkSz;

            DataCopyParams copyParams;
            copyParams.blockCount = 1;
            copyParams.blockLen = curChunkSz * sizeof(T);
            copyParams.srcStride = 0;
            copyParams.dstStride = 0;
            DataCopyPad(x1Buf, gmXOut[rowOffset + chunkOffset], copyParams, {true, 0, 0, 0});
            DataCopyPad(gammaBuf, gmGamma[chunkOffset], copyParams, {true, 0, 0, 0});
            PipeBarrier<PIPE_ALL>();

            if constexpr (needCast) {
                Cast(xFp32Buf, x1Buf, RoundMode::CAST_NONE, curFloatAligned);
                Cast(gammaFp32Buf, gammaBuf, RoundMode::CAST_NONE, curFloatAligned);
            } else {
                DataCopy(xFp32Buf, x1Buf.template ReinterpretCast<float>(), curFloatAligned);
            }

            Muls(xFp32Buf, xFp32Buf, invRms, curFloatAligned);

            if constexpr (needCast) {
                Mul(xFp32Buf, xFp32Buf, gammaFp32Buf, curFloatAligned);
                Cast(x1Buf, xFp32Buf, RoundMode::CAST_ROUND, curAligned);
            } else {
                Mul(xFp32Buf, xFp32Buf, gammaBuf.template ReinterpretCast<float>(), curFloatAligned);
                DataCopy(x1Buf.template ReinterpretCast<float>(), xFp32Buf, curFloatAligned);
            }
            PipeBarrier<PIPE_V>();

            DataCopyParams outParams;
            outParams.blockCount = 1;
            outParams.blockLen = curChunkSz * sizeof(T);
            outParams.srcStride = 0;
            outParams.dstStride = 0;
            DataCopyPad(gmY[rowOffset + chunkOffset], x1Buf, outParams);
            PipeBarrier<PIPE_ALL>();
        }
    }
}

} // namespace NsAddRmsNorm
#endif // ADD_RMS_NORM_H
