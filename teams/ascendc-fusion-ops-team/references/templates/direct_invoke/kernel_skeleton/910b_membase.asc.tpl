/**
 * {{OpName}} Kernel Direct Invoke — ascend910b membase mode
 *
 * Platform: ascend910b (membase)
 * Style: TPipe + TQue (VECIN/VECOUT) + DataCopy + EnQue/DeQue pattern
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
// Section 3: Kernel Class — membase (TPipe + TQue + DataCopy/EnQue/DeQue)
// ============================================================================

class Kernel{{OpName}} {
public:
    __aicore__ inline Kernel{{OpName}}() {}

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
        //
        //   pipe.InitBuffer(inQueue, 1, bufferSize);
        //   pipe.InitBuffer(outQueue, 1, bufferSize);
    }

    __aicore__ inline void Process()
    {
        // TODO: implementer fills computation logic
        // Pattern: CopyIn -> Compute -> CopyOut using TQue buffers.
        //
        // for (int32_t i = 0; i < loopCount; i++) {
        //     CopyIn(i);
        //     Compute(i);
        //     CopyOut(i);
        // }
    }

private:
    __aicore__ inline void CopyIn(int32_t idx)
    {
        // TODO: implementer fills CopyIn logic
        // Example:
        //   AscendC::LocalTensor<half> inLocal = inQueue.AllocTensor<half>();
        //   AscendC::DataCopy(inLocal, inputGlobal[idx * tileLength], tileLength);
        //   inQueue.EnQue(inLocal);
    }

    __aicore__ inline void Compute(int32_t idx)
    {
        // TODO: implementer fills Compute logic
        // Example:
        //   AscendC::LocalTensor<half> inLocal = inQueue.DeQue<half>();
        //   AscendC::LocalTensor<half> outLocal = outQueue.AllocTensor<half>();
        //   // ... vector operations ...
        //   outQueue.EnQue(outLocal);
        //   inQueue.FreeTensor(inLocal);
    }

    __aicore__ inline void CopyOut(int32_t idx)
    {
        // TODO: implementer fills CopyOut logic
        // Example:
        //   AscendC::LocalTensor<half> outLocal = outQueue.DeQue<half>();
        //   AscendC::DataCopy(outputGlobal[idx * tileLength], outLocal, tileLength);
        //   outQueue.FreeTensor(outLocal);
    }

private:
    AscendC::TPipe pipe;
    AscendC::TQue<AscendC::QuePosition::VECIN, 1> inQueue;
    AscendC::TQue<AscendC::QuePosition::VECOUT, 1> outQueue;
    // TODO: implementer fills GlobalTensor members and state variables
    // AscendC::GlobalTensor<half> inputGlobal, outputGlobal;
};

// ============================================================================
// Section 4: Kernel Entry — membase uses __vector__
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
