#include "kernel_operator.h"

using namespace AscendC;

struct TailBlockTilingNaive {
    uint32_t paddedRows;
    uint32_t cols;
    uint32_t tileRows;
};

class TailBlockKernelNaive {
public:
    __aicore__ inline TailBlockKernelNaive() {}

    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR tiling)
    {
        __gm__ TailBlockTilingNaive* t = (__gm__ TailBlockTilingNaive*)tiling;
        paddedRows = t->paddedRows;
        cols = t->cols;
        tileRows = t->tileRows;

        xGm.SetGlobalBuffer((__gm__ float*)x, paddedRows * cols);
        yGm.SetGlobalBuffer((__gm__ float*)y, paddedRows * cols);

        uint32_t singleTileSize = tileRows * cols * sizeof(float);
        pipe.InitBuffer(inQueue, 1, singleTileSize);
        pipe.InitBuffer(outQueue, 1, singleTileSize);
    }

    __aicore__ inline void Process()
    {
        uint32_t loopCount = paddedRows / tileRows;

        for (uint32_t loop = 0; loop < loopCount; loop++) {
            uint32_t curLen = tileRows * cols;

            LocalTensor<float> xLocal = inQueue.AllocTensor<float>();
            DataCopy(xLocal, xGm[loop * tileRows * cols], curLen);
            inQueue.EnQue(xLocal);

            xLocal = inQueue.DeQue<float>();
            LocalTensor<float> yLocal = outQueue.AllocTensor<float>();

            Adds(yLocal, xLocal, 1.0f, curLen);

            outQueue.EnQue<float>(yLocal);
            inQueue.FreeTensor(xLocal);

            yLocal = outQueue.DeQue<float>();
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

    uint32_t paddedRows;
    uint32_t cols;
    uint32_t tileRows;
};

extern "C" __global__ __aicore__ void tail_kernel_naive(GM_ADDR x, GM_ADDR y, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
    if (g_coreType == AIC) {
        return;
    }

    TailBlockKernelNaive op;
    op.Init(x, y, tiling);
    op.Process();
}
