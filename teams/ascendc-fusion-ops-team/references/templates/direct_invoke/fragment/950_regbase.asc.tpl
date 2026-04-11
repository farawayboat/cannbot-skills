/**
 * {{OpName}} / {{FragmentName}} — Fragment Direct Invoke (ascend950 regbase)
 *
 * Fragment: {{fragment_name}} (type: {{fragment_type}})
 * Parent operator: {{op_name}}
 * Platform: ascend950 (regbase)
 * Style: TPipe + TQue + TBuf + __VEC_SCOPE__ + MicroAPI (RegTensor)
 *
 * This is an isolated fragment for independent verification.
 * After verification, the core logic will be extracted and assembled
 * into the parent operator's kernel file.
 */

#include <cstdint>
#include <cmath>
#include <iostream>
#include <vector>
#include "acl/acl.h"
#include "kernel_operator.h"
#include "data_utils.h"

// ============================================================================
// Section 2: Fragment TilingData (minimal — only fields needed for this fragment)
// ============================================================================

struct {{FragmentName}}TilingData {
    // TODO: implementer fills only the tiling fields this fragment needs
    // Example: uint32_t tileLen; uint32_t totalLen;
};

constexpr int64_t CeilDiv(int64_t a, int64_t b) { return (a + b - 1) / b; }
constexpr int64_t CeilAlign(int64_t a, int64_t align) { return CeilDiv(a, align) * align; }

// ============================================================================
// Section 3: Fragment Kernel Class — single-purpose computation
// ============================================================================

class Kernel{{FragmentName}} {
public:
    __aicore__ inline Kernel{{FragmentName}}() = default;

    __aicore__ inline void Init(
        // TODO: implementer fills GM_ADDR parameters for this fragment's inputs/outputs
        // GM_ADDR inputGm, GM_ADDR outputGm,
        const {{FragmentName}}TilingData& tiling)
    {
        // TODO: implementer sets up GlobalTensors and allocates buffers
        // Only allocate buffers needed for THIS fragment.
        // Prefer TQue for GM↔UB fragment inputs/outputs, TBuf for VEC scratch only.
        //
        // pipe.InitBuffer(inQue_, 2, TILE_LENGTH * sizeof(half));
        // pipe.InitBuffer(outQue_, 2, TILE_LENGTH * sizeof(half));
        // pipe.InitBuffer(tmpBuf_, TILE_LENGTH * sizeof(float));
    }

    __aicore__ inline void Process()
    {
        // TODO: implementer fills the fragment's computation loop
        // Pattern: AllocTensor -> DataCopy -> EnQue -> DeQue -> __VEC_SCOPE__ -> EnQue -> DataCopy -> FreeTensor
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
        // TODO: implementer fills data movement GM -> UB.
        // Example: auto inLocal = inQue_.AllocTensor<T>(); DataCopy(...); inQue_.EnQue(inLocal);
    }

    __aicore__ inline void Compute(int32_t idx)
    {
        // TODO: implementer fills THIS fragment's core computation
        // Only the specific VF/operation defined in the fragment table
        //
        // auto inLocal = inQue_.DeQue<T>();
        // auto outLocal = outQue_.AllocTensor<T>();
        // __VEC_SCOPE__ {
        //     RegTensor<float> vregIn, vregOut;
        //     MaskReg mask;
        //     // ... fragment-specific MicroAPI calls ...
        // }
        // outQue_.EnQue(outLocal);
        // inQue_.FreeTensor(inLocal);
    }

    __aicore__ inline void CopyOut(int32_t idx)
    {
        // TODO: implementer fills data movement UB -> GM.
        // Example: auto outLocal = outQue_.DeQue<T>(); DataCopy(...); outQue_.FreeTensor(outLocal);
    }

    // TPipe + TQue + TBuf (NOT LocalMemAllocator)
    AscendC::TPipe pipe;
    AscendC::TQue<AscendC::QuePosition::VECIN, 2> inQue_;
    AscendC::TQue<AscendC::QuePosition::VECOUT, 2> outQue_;
    AscendC::TBuf<AscendC::TPosition::VECCALC> tmpBuf_;

    // GlobalTensors — only what this fragment needs
    // TODO: implementer fills GlobalTensor members
};

// ============================================================================
// Section 4: Kernel Entry
// ============================================================================

__global__ __vector__ void {{fragment_name}}_kernel(
    // TODO: implementer fills GM_ADDR parameters matching Init
    GM_ADDR tiling)
{
    __gm__ {{FragmentName}}TilingData *td = (__gm__ {{FragmentName}}TilingData *)tiling;
    {{FragmentName}}TilingData t;
    // TODO: implementer copies each tiling field
    // t.fieldName = td->fieldName;

    Kernel{{FragmentName}} op;
    op.Init(/* inputGm, outputGm, */ t);
    op.Process();
}

// ============================================================================
// Section 5: Host KernelCall (fixed boilerplate — identical to full template)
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

    {{fragment_name}}_kernel<<<blockDim, nullptr, stream>>>(
        /* inputDevice[0], ..., */
        /* outputDevice[0], ..., */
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
// Section 6: Host main
// ============================================================================

int32_t main(int32_t argc, char *argv[])
{
    // TODO: implementer fills shape constants, tiling computation, blockDim, ArgInfo vectors
    // Use SINGLE CORE (blockDim=1) for fragment verification unless fragment tests multi-core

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
