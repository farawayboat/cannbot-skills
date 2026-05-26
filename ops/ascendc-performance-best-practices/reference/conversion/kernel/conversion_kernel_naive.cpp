#include "kernel_operator.h"

using namespace AscendC;

struct ConversionTilingNaive {
    uint32_t rows;
    uint32_t cols;
    uint32_t tileRows;
    uint32_t batchSize;  // 与 opt 版本保持相同参数，但不使用
};

/**
 * Conversion 核函数 —— Naive 版本
 *
 * 每轮 loop 计算后立即 DataCopy 写回 GM，
 * 不累积、不批量合并。
 */
class ConversionKernelNaive {
public:
    __aicore__ inline ConversionKernelNaive() {}

    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, ConversionTilingNaive* tiling)
    {
        rows = tiling->rows;
        cols = tiling->cols;
        tileRows = tiling->tileRows;

        xGm.SetGlobalBuffer((__gm__ float*)x, rows * cols);
        yGm.SetGlobalBuffer((__gm__ float*)y, rows * cols);

        uint32_t singleTileSize = tileRows * cols * sizeof(float);
        pipe.InitBuffer(inQueue, 1, singleTileSize);
        pipe.InitBuffer(outQueue, 1, singleTileSize);
    }

    __aicore__ inline void Process()
    {
        uint32_t loopCount = (rows + tileRows - 1) / tileRows;

        for (uint32_t loop = 0; loop < loopCount; loop++) {
            uint32_t curRows = (loop == loopCount - 1)
                                   ? (rows - loop * tileRows)
                                   : tileRows;
            uint32_t curLen = curRows * cols;

            LocalTensor<float> xLocal = inQueue.AllocTensor<float>();
            DataCopy(xLocal, xGm[loop * tileRows * cols], curLen);
            inQueue.EnQue(xLocal);

            xLocal = inQueue.DeQue<float>();
            LocalTensor<float> yLocal = outQueue.AllocTensor<float>();

            // Vector 计算：y = x + 1.0f
            Adds(yLocal, xLocal, 1.0f, curLen);

            outQueue.EnQue<float>(yLocal);
            inQueue.FreeTensor(xLocal);

            yLocal = outQueue.DeQue<float>();
            // Naive：每轮循环都立即写回 GM
            DataCopy(yGm[loop * tileRows * cols], yLocal, curLen);
            outQueue.FreeTensor(yLocal);
        }
    }

private:
    TPipe pipe;
    GlobalTensor<float> xGm;
    GlobalTensor<float> yGm;

    TQue<QuePosition::VECIN, 1> inQueue;
    TQue<QuePosition::VECOUT, 1> outQueue;

    uint32_t rows;
    uint32_t cols;
    uint32_t tileRows;
};

extern "C" __global__ __aicore__ void conversion_kernel_naive(GM_ADDR x, GM_ADDR y, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
    if (g_coreType == AIC) {
        return;
    }

    auto* gmTiling = reinterpret_cast<__gm__ ConversionTilingNaive*>(tiling);
    ConversionTilingNaive localTiling;
    localTiling.rows = gmTiling->rows;
    localTiling.cols = gmTiling->cols;
    localTiling.tileRows = gmTiling->tileRows;
    localTiling.batchSize = gmTiling->batchSize;

    ConversionKernelNaive op;
    op.Init(x, y, &localTiling);
    op.Process();
}

extern "C" void conversion_naive_do(uint32_t blockDim,
                                      void* stream,
                                      uint8_t* x,
                                      uint8_t* y,
                                      uint8_t* tiling)
{
    conversion_kernel_naive<<<blockDim, nullptr, stream>>>(x, y, tiling);
}
