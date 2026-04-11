/**
 * {{OpName}} Kernel Direct Invoke — ascend950 regbase mode
 *
 * Platform: ascend950 (regbase)
 * Style: TPipe + TQue + TBuf + __VEC_SCOPE__ + MicroAPI (RegTensor)
 *
 * Buffer 分配推荐使用 TPipe + TQue(VECIN/VECOUT) 承载 GM↔UB 数据，TBuf<TPosition::VECCALC> 承载 VEC 中间量（禁止 LocalMemAllocator）
 * 计算使用 __VEC_SCOPE__ 块内的 RegTensor + MicroAPI
 */

#include <cstdint>
#include <cmath>
#include <iostream>
#include <vector>
#include "acl/acl.h"
#include "kernel_operator.h"
#include "data_utils.h"

// ============================================================================
// Section 2: Tiling Struct
// ============================================================================

struct {{OpName}}TilingData {
    // TODO: implementer fills tiling fields
};

constexpr int64_t CeilDiv(int64_t a, int64_t b) { return (a + b - 1) / b; }
constexpr int64_t CeilAlign(int64_t a, int64_t align) { return CeilDiv(a, align) * align; }

// ============================================================================
// Section 3: Kernel Class — regbase (TPipe + TQue + TBuf + __VEC_SCOPE__)
// ============================================================================

class Kernel{{OpName}} {
public:
    __aicore__ inline Kernel{{OpName}}() = default;

    __aicore__ inline void Init(
        // TODO: implementer fills GM_ADDR parameters for each input/output
        // GM_ADDR inputGm, GM_ADDR outputGm,
        const {{OpName}}TilingData& tiling)
    {
        // TODO: implementer extracts tiling fields and sets up GlobalTensors
        // Example:
        //   int32_t coreIdx = AscendC::GetBlockIdx();
        //   inputGlobal.SetGlobalBuffer((__gm__ half *)inputGm, totalLength);
        //   outputGlobal.SetGlobalBuffer((__gm__ half *)outputGm, totalLength);

        // Buffer allocation via TPipe + TQue + TBuf
        // Example:
        //   pipe.InitBuffer(inQue_, 2, TILE_LENGTH * sizeof(half));
        //   pipe.InitBuffer(outQue_, 2, TILE_LENGTH * sizeof(half));
        //   pipe.InitBuffer(tmpBuf, TILE_LENGTH * sizeof(float));
    }

    __aicore__ inline void Process()
    {
        // TODO: implementer fills main loop
        // Pattern: AllocTensor -> DataCopyPad -> EnQue -> DeQue -> __VEC_SCOPE__ -> EnQue -> DataCopy -> FreeTensor
        //
        // Example skeleton (per-tile loop):
        //   for (int32_t i = 0; i < loopCount; i++) {
        //       CopyIn(i);     // GM → UB via DataCopyPad
        //       Compute(i);    // __VEC_SCOPE__ with MicroAPI
        //       CopyOut(i);    // UB → GM via DataCopy
        //   }
    }

private:
    // TODO: implementer fills CopyIn/Compute/CopyOut

    __aicore__ inline void CopyIn(int32_t idx)
    {
        // Example:
        //   AscendC::LocalTensor<half> inLocal = inQue_.AllocTensor<half>();
        //   AscendC::DataCopyParams cpIn{1, byteLen, 0, 0};
        //   AscendC::DataCopyPadParams padIn{true, 0, 0, 0};  // isPad=true clears padding
        //   AscendC::DataCopyPad(inLocal, inputGlobal[offset], cpIn, padIn);
        //   inQue_.EnQue(inLocal);
    }

    __aicore__ inline void Compute(int32_t idx)
    {
        // Example:
        //   AscendC::LocalTensor<half> inLocal = inQue_.DeQue<half>();
        //   AscendC::LocalTensor<half> outLocal = outQue_.AllocTensor<half>();
        //
        //   __ubuf__ half *inAddr = (__ubuf__ half *)inLocal.GetPhyAddr();
        //   __ubuf__ half *outAddr = (__ubuf__ half *)outLocal.GetPhyAddr();
        //
        //   constexpr uint32_t VL = AscendC::VECTOR_REG_WIDTH / sizeof(float);
        //   uint16_t loopNum = (count + VL - 1) / VL;
        //   uint32_t sreg = count;
        //
        //   __VEC_SCOPE__ {
        //       RegTensor<float> vregIn, vregOut;
        //       RegTensor<half> vregHalf;
        //       MaskReg mask;
        //
        //       for (uint16_t i = 0; i < loopNum; i++) {
        //           mask = UpdateMask<float>(sreg);
        //           DataCopy<half, LoadDist::DIST_UNPACK_B16>(vregHalf, inAddr + i * VL);
        //           Cast<float, half, CAST_B16_TO_B32>(vregIn, vregHalf, mask);
        //
        //           // ... computation using MicroAPI ...
        //           // Mul, Add, Exp, ReduceSum, etc.
        //
        //           Cast<half, float, CAST_B32_TO_B16>(vregHalf, vregOut, mask);
        //           DataCopy<half, StoreDist::DIST_PACK_B32>(outAddr + i * VL, vregHalf, mask);
        //           sreg -= VL;
        //       }
        //   }
        //   outQue_.EnQue(outLocal);
        //   inQue_.FreeTensor(inLocal);
    }

    __aicore__ inline void CopyOut(int32_t idx)
    {
        // Example:
        //   AscendC::LocalTensor<half> outLocal = outQue_.DeQue<half>();
        //   AscendC::DataCopyParams cpOut{1, byteLen, 0, 0};
        //   AscendC::DataCopyPad(outputGlobal[offset], outLocal, cpOut);
        //   outQue_.FreeTensor(outLocal);
    }

    // TPipe + TQue + TBuf (NOT LocalMemAllocator)
    AscendC::TPipe pipe;
    AscendC::TQue<AscendC::QuePosition::VECIN, 2> inQue_;
    AscendC::TQue<AscendC::QuePosition::VECOUT, 2> outQue_;
    AscendC::TBuf<AscendC::TPosition::VECCALC> tmpBuf;

    // GlobalTensors
    // TODO: implementer fills GlobalTensor members
    // AscendC::GlobalTensor<half> inputGlobal, outputGlobal;
};

// ============================================================================
// Section 4: Kernel Entry — regbase uses __vector__
// ============================================================================

__global__ __vector__ void {{op_name}}_kernel(
    // TODO: implementer fills GM_ADDR parameters matching Kernel class Init
    // GM_ADDR inputGm, GM_ADDR outputGm,
    GM_ADDR tiling)
{
    __gm__ {{OpName}}TilingData *td = (__gm__ {{OpName}}TilingData *)tiling;
    {{OpName}}TilingData t;
    // TODO: implementer copies each tiling field
    // t.fieldName = td->fieldName;

    Kernel{{OpName}} op;
    op.Init(/* inputGm, outputGm, */ t);
    op.Process();
}

// ============================================================================
// Section 5: Host KernelCall (fixed boilerplate)
// ============================================================================

struct ArgInfo {
    std::string fileName;
    size_t length;
};

void KernelCall(uint32_t blockDim, aclrtStream stream,
    std::vector<ArgInfo> &inputsInfo, std::vector<ArgInfo> &outputsInfo,
    uint8_t *tilingData, size_t tilingSize)
{
    std::vector<uint8_t *> inputHost(inputsInfo.size());
    std::vector<uint8_t *> inputDevice(inputsInfo.size());
    std::vector<uint8_t *> outputHost(outputsInfo.size());
    std::vector<uint8_t *> outputDevice(outputsInfo.size());
    uint8_t *tilingDevice;

    aclrtMalloc((void **)&tilingDevice, tilingSize, ACL_MEM_MALLOC_HUGE_FIRST);
    aclrtMemcpy(tilingDevice, tilingSize, tilingData, tilingSize, ACL_MEMCPY_HOST_TO_DEVICE);

    for (size_t i = 0; i < inputsInfo.size(); i++) {
        aclrtMallocHost((void **)&inputHost[i], inputsInfo[i].length);
        aclrtMalloc((void **)&inputDevice[i], inputsInfo[i].length, ACL_MEM_MALLOC_HUGE_FIRST);
        ReadFile(inputsInfo[i].fileName, inputsInfo[i].length, inputHost[i], inputsInfo[i].length);
        aclrtMemcpy(inputDevice[i], inputsInfo[i].length, inputHost[i],
            inputsInfo[i].length, ACL_MEMCPY_HOST_TO_DEVICE);
    }

    for (size_t i = 0; i < outputsInfo.size(); i++) {
        aclrtMallocHost((void **)&outputHost[i], outputsInfo[i].length);
        aclrtMalloc((void **)&outputDevice[i], outputsInfo[i].length, ACL_MEM_MALLOC_HUGE_FIRST);
    }

    {{op_name}}_kernel<<<blockDim, nullptr, stream>>>(
        /* inputDevice[0], inputDevice[1], ..., */
        /* outputDevice[0], outputDevice[1], ..., */
        tilingDevice);
    aclrtSynchronizeStream(stream);

    for (size_t i = 0; i < outputsInfo.size(); i++) {
        aclrtMemcpy(outputHost[i], outputsInfo[i].length, outputDevice[i],
            outputsInfo[i].length, ACL_MEMCPY_DEVICE_TO_HOST);
        WriteFile(outputsInfo[i].fileName, outputHost[i], outputsInfo[i].length);
        aclrtFree(outputDevice[i]);
        aclrtFreeHost(outputHost[i]);
    }

    for (size_t i = 0; i < inputsInfo.size(); i++) {
        aclrtFree(inputDevice[i]);
        aclrtFreeHost(inputHost[i]);
    }
    aclrtFree(tilingDevice);
}

// ============================================================================
// Section 6: Host main (partially TODO)
// ============================================================================

int32_t main(int32_t argc, char *argv[])
{
    // TODO: implementer fills shape constants, tiling computation, blockDim, ArgInfo vectors

    aclInit(nullptr);
    aclrtSetDevice(0);
    aclrtStream stream;
    aclrtCreateStream(&stream);

    KernelCall(blockDim, stream, inputsInfo, outputsInfo,
        (uint8_t *)&tiling, sizeof(tiling));

    aclrtDestroyStream(stream);
    aclrtResetDevice(0);
    aclFinalize();

    return 0;
}
