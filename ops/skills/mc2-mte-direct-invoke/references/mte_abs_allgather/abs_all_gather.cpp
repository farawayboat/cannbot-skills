#include "kernel_operator.h"
#include "kernel/abs_all_gather.h"

using namespace AscendC;
using namespace AbsAllGatherImpl;

__attribute__((always_inline)) __aicore__ __inline__ void abs_all_gather_fp16(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspaceGM, GM_ADDR mc2Context, GM_ADDR tilingGM)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    TPipe pipe;
    AbsAllGatherOp<half> op;
    op.Init(x, y, mc2Context, tilingGM, &pipe);
    op.Process();
}

extern "C" __global__ __aicore__ void AbsAllGather_Generic(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspaceGM, GM_ADDR mc2Context, GM_ADDR tilingGM)
{
    abs_all_gather_fp16(x, y, workspaceGM, mc2Context, tilingGM);
}

extern "C" void abs_all_gather_demo(uint32_t blockDim, void* stream,
    uint8_t* x, uint8_t* y, uint8_t* workspaceGM, uint8_t* mc2Context, uint8_t* tilingGM)
{
    AbsAllGather_Generic<<<blockDim, nullptr, stream>>>(
        x, y, workspaceGM, mc2Context, tilingGM);
}
