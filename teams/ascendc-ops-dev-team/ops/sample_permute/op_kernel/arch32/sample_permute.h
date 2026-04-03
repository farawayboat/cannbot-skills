/*!
 * \file sample_permute.h
 * \brief SamplePermute kernel implementation (arch32 / Ascend910B)
 *
 * Template parameters:
 *   - T: input data type (float / bfloat16_t)
 *   - NEED_CHUNK: 0 = full-load mode, 1 = chunked mode
 *
 * Computation per output row (= input column j):
 *   1. Stride read input column x[:, j]
 *   2. [bf16] Cast to fp32
 *   3. clamp(-1, 1) -> scale(*0.5+0.5) -> quantize(*255) -> round -> cast to uint8
 *   4. Contiguous write to y[j, :]
 */
#ifndef SAMPLE_PERMUTE_H
#define SAMPLE_PERMUTE_H

#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "sample_permute_tiling_data.h"
#include "sample_permute_tiling_key.h"

namespace NsSamplePermute {

using namespace AscendC;

template <typename T, int NEED_CHUNK>
class KernelSamplePermute {
    static constexpr bool needCast = !std::is_same_v<T, float>;
    static constexpr int64_t T_ALIGN = 32 / static_cast<int64_t>(sizeof(T));
    static constexpr int64_t FLOAT_ALIGN = 32 / static_cast<int64_t>(sizeof(float));

public:
    __aicore__ inline KernelSamplePermute() {}
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y,
                                const SamplePermuteTilingData& tilingData);
    __aicore__ inline void Process();

private:
    __aicore__ inline void ProcessFullLoad();
    __aicore__ inline void ProcessChunked();

private:
    GlobalTensor<T> gmX;         // input [m, n]
    GlobalTensor<uint8_t> gmY;   // output [n, m]

    SamplePermuteTilingData tiling;
    int64_t startRow;      // this core's starting output row
    int64_t myRows;        // number of output rows for this core
    int64_t mAligned;      // m aligned to T boundary
    int64_t floatAligned;  // m aligned to float boundary
};

template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelSamplePermute<T, NEED_CHUNK>::Init(
    GM_ADDR x, GM_ADDR y,
    const SamplePermuteTilingData& tilingData)
{
    tiling = tilingData;

    // Multi-core: determine which output rows this core handles
    int64_t blockIdx = GetBlockIdx();
    startRow = blockIdx * tiling.rowsPerCore;
    int64_t usedCoreNum = (tiling.n + tiling.rowsPerCore - 1) / tiling.rowsPerCore;
    bool isTailCore = (blockIdx == usedCoreNum - 1);
    myRows = isTailCore ? tiling.tailRows : tiling.rowsPerCore;

    // Alignment
    mAligned = ((tiling.m + T_ALIGN - 1) / T_ALIGN) * T_ALIGN;
    floatAligned = ((tiling.m + FLOAT_ALIGN - 1) / FLOAT_ALIGN) * FLOAT_ALIGN;

    // Set GM pointers
    gmX.SetGlobalBuffer(reinterpret_cast<__gm__ T*>(x), tiling.m * tiling.n);
    gmY.SetGlobalBuffer(reinterpret_cast<__gm__ uint8_t*>(y), tiling.n * tiling.m);
}

template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelSamplePermute<T, NEED_CHUNK>::Process()
{
    if constexpr (NEED_CHUNK == 0) {
        ProcessFullLoad();
    } else {
        ProcessChunked();
    }
}

// ============================================================
// Full-load mode: entire m elements fit in UB at once
// TPipe and TBuf are allocated once outside the row loop.
// ============================================================
template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelSamplePermute<T, NEED_CHUNK>::ProcessFullLoad()
{
    int64_t M = tiling.m;
    int64_t N = tiling.n;
    int64_t fAligned = floatAligned;

    // Allocate TPipe and all TBuf once for the entire row loop
    TPipe pipe;

    int64_t typeBufBytes = mAligned * sizeof(T);
    int64_t fp32BufBytes = fAligned * sizeof(float);
    int64_t uint8BufBytes = ((mAligned + 31) / 32) * 32;  // uint8 aligned to 32 bytes

    // half buffer for fp32->half->uint8 cast chain (Ascend910B requires half as intermediate)
    int64_t halfAligned = ((tiling.m + 15) / 16) * 16;  // half: 2 bytes, align to 16 elements = 32 bytes
    int64_t halfBufBytes = halfAligned * sizeof(half);

    TBuf<TPosition::VECCALC> inputTBuf, fp32TBuf, halfTBuf, uint8TBuf;
    pipe.InitBuffer(inputTBuf, typeBufBytes);
    pipe.InitBuffer(fp32TBuf, fp32BufBytes);
    pipe.InitBuffer(halfTBuf, halfBufBytes);
    pipe.InitBuffer(uint8TBuf, uint8BufBytes);

    LocalTensor<T> inputBuf = inputTBuf.Get<T>();
    LocalTensor<float> fp32Buf = fp32TBuf.Get<float>();
    LocalTensor<half> halfBuf = halfTBuf.Get<half>();
    LocalTensor<uint8_t> uint8Buf = uint8TBuf.Get<uint8_t>();

    for (int64_t r = 0; r < myRows; r++) {
        int64_t colIdx = startRow + r;  // output row = input column

        // --- CopyIn: stride read input column x[:, colIdx] ---
        DataCopyParams readParams;
        readParams.blockCount = static_cast<uint16_t>(M);
        readParams.blockLen = static_cast<uint16_t>(sizeof(T));
        readParams.srcStride = static_cast<uint16_t>((N - 1) * sizeof(T));
        readParams.dstStride = 0;
        DataCopyPad(inputBuf, gmX[colIdx], readParams, {true, 0, 0, 0});
        PipeBarrier<PIPE_ALL>();

        // --- Compute ---

        // Cast to fp32 if needed
        if constexpr (needCast) {
            Cast(fp32Buf, inputBuf, RoundMode::CAST_NONE, fAligned);
        } else {
            DataCopy(fp32Buf, inputBuf.template ReinterpretCast<float>(), fAligned);
        }

        // Elementwise: clamp(-1, 1) -> scale -> quantize
        Maxs(fp32Buf, fp32Buf, static_cast<float>(-1.0f), fAligned);
        Mins(fp32Buf, fp32Buf, static_cast<float>(1.0f), fAligned);
        Muls(fp32Buf, fp32Buf, 0.5f, fAligned);
        Adds(fp32Buf, fp32Buf, 0.5f, fAligned);
        Muls(fp32Buf, fp32Buf, 255.0f, fAligned);

        // Cast fp32 -> half -> uint8 (Ascend910B requires half as intermediate for uint8)
        Cast(halfBuf, fp32Buf, RoundMode::CAST_ROUND, fAligned);
        Cast(uint8Buf, halfBuf, RoundMode::CAST_ROUND, halfAligned);
        PipeBarrier<PIPE_V>();

        // --- CopyOut: contiguous write to y[colIdx, :] ---
        DataCopyParams writeParams;
        writeParams.blockCount = 1;
        writeParams.blockLen = static_cast<uint16_t>(M);
        writeParams.srcStride = 0;
        writeParams.dstStride = 0;
        DataCopyPad(gmY[colIdx * M], uint8Buf, writeParams);
        PipeBarrier<PIPE_ALL>();
    }
}

// ============================================================
// Chunked mode: m too large for UB, process in chunks
// Stub for iteration 2 implementation.
// ============================================================
template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelSamplePermute<T, NEED_CHUNK>::ProcessChunked()
{
    // TODO: Iteration 2 - implement chunked processing for large m
}

} // namespace NsSamplePermute
#endif // SAMPLE_PERMUTE_H
