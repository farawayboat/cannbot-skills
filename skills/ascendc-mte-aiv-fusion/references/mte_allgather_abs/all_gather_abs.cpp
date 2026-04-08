#include "kernel_operator.h"
#include "kernel/all_gather_abs.h"

using namespace AscendC;
using namespace AllGatherAbsImpl;

__attribute__((always_inline)) __aicore__ __inline__ void all_gather_abs_fp16(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspaceGM, GM_ADDR mc2Context, GM_ADDR tilingGM)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    TPipe pipe;
    AllGatherAbsOp<half> op;
    op.Init(x, y, mc2Context, tilingGM, &pipe);
    op.Process();
}

extern "C" __global__ __aicore__ void AllGatherAbs_Generic(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspaceGM, GM_ADDR mc2Context, GM_ADDR tilingGM)
{
    all_gather_abs_fp16(x, y, workspaceGM, mc2Context, tilingGM);
}

extern "C" void all_gather_abs_demo(uint32_t blockDim, void* stream,
    uint8_t* x, uint8_t* y, uint8_t* workspaceGM, uint8_t* mc2Context, uint8_t* tilingGM)
{
    AllGatherAbs_Generic<<<blockDim, nullptr, stream>>>(
        x, y, workspaceGM, mc2Context, tilingGM);
}