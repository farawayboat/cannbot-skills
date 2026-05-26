#include "kernel_operator.h"

using namespace AscendC;

struct ConversionTiling {
    uint32_t rows;
    uint32_t cols;
    uint32_t tileRows;
    uint32_t batchSize;  // 批量合并的 tile 数量
};

/**
 * Conversion 核函数 —— 批量 DataCopy 合并输出优化版本
 *
 * 优化点：循环内累积多个 tile 的计算结果到 UB，
 * 循环结束后一次性 DataCopy 写回 GM，减少 MTE3 启动次数。
 */
class ConversionKernel {
public:
    __aicore__ inline ConversionKernel() {}

    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, ConversionTiling* tiling)
    {
        rows = tiling->rows;
        cols = tiling->cols;
        tileRows = tiling->tileRows;
        batchSize = tiling->batchSize;

        xGm.SetGlobalBuffer((__gm__ float*)x, rows * cols);
        yGm.SetGlobalBuffer((__gm__ float*)y, rows * cols);

        uint32_t singleTileSize = tileRows * cols * sizeof(float);
        // 输入队列：单缓冲即可
        pipe.InitBuffer(inQueue, 1, singleTileSize);
        // 输出队列：batchSize 份 buffer，用于累积多个 tile
        pipe.InitBuffer(outQueue, batchSize, singleTileSize);
    }

    __aicore__ inline void Process()
    {
        uint32_t loopCount = (rows + tileRows - 1) / tileRows;
        uint32_t numBatches = (loopCount + batchSize - 1) / batchSize;

        for (uint32_t b = 0; b < numBatches; b++) {
            uint32_t batchStart = b * batchSize;
            uint32_t curBatchSize = (b == numBatches - 1)
                                        ? (loopCount - batchStart)
                                        : batchSize;

            // 阶段 1：批量计算，结果累积到 outQueue
            for (uint32_t i = 0; i < curBatchSize; i++) {
                uint32_t loopIdx = batchStart + i;
                uint32_t curRows = (loopIdx == loopCount - 1)
                                       ? (rows - loopIdx * tileRows)
                                       : tileRows;
                uint32_t curLen = curRows * cols;

                LocalTensor<float> xLocal = inQueue.AllocTensor<float>();
                DataCopy(xLocal, xGm[loopIdx * tileRows * cols], curLen);
                inQueue.EnQue(xLocal);

                xLocal = inQueue.DeQue<float>();
                LocalTensor<float> yLocal = outQueue.AllocTensor<float>();

                // Vector 计算：y = x + 1.0f
                Adds(yLocal, xLocal, 1.0f, curLen);

                outQueue.EnQue<float>(yLocal);
                inQueue.FreeTensor(xLocal);
            }

            // 阶段 2：批量写回 —— 一次性 DataCopy 多个 tile
            for (uint32_t i = 0; i < curBatchSize; i++) {
                uint32_t loopIdx = batchStart + i;
                uint32_t curRows = (loopIdx == loopCount - 1)
                                       ? (rows - loopIdx * tileRows)
                                       : tileRows;
                uint32_t curLen = curRows * cols;

                LocalTensor<float> yLocal = outQueue.DeQue<float>();
                DataCopy(yGm[loopIdx * tileRows * cols], yLocal, curLen);
                outQueue.FreeTensor(yLocal);
            }
        }
    }

private:
    TPipe pipe;
    GlobalTensor<float> xGm;
    GlobalTensor<float> yGm;

    TQue<QuePosition::VECIN, 1> inQueue;
    TQue<QuePosition::VECOUT, 8> outQueue;  // 最大 batchSize=8

    uint32_t rows;
    uint32_t cols;
    uint32_t tileRows;
    uint32_t batchSize;
};

extern "C" __global__ __aicore__ void conversion_kernel(GM_ADDR x, GM_ADDR y, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
    if (g_coreType == AIC) {
        return;
    }

    auto* gmTiling = reinterpret_cast<__gm__ ConversionTiling*>(tiling);
    ConversionTiling localTiling;
    localTiling.rows = gmTiling->rows;
    localTiling.cols = gmTiling->cols;
    localTiling.tileRows = gmTiling->tileRows;
    localTiling.batchSize = gmTiling->batchSize;

    ConversionKernel op;
    op.Init(x, y, &localTiling);
    op.Process();
}

extern "C" void conversion_do(uint32_t blockDim,
                                void* stream,
                                uint8_t* x,
                                uint8_t* y,
                                uint8_t* tiling)
{
    conversion_kernel<<<blockDim, nullptr, stream>>>(x, y, tiling);
}
