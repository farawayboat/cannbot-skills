/**
 * {{OpName}} / {{FragmentName}} — Fragment Direct Invoke (ascend950 DAG)
 *
 * Fragment: {{fragment_name}} (type: {{fragment_type}})
 * Parent operator: {{op_name}}
 * Platform: ascend950 (DAG)
 * Style: OpDag + Vec:: API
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
    // TODO: implementer fills minimal tiling fields
    // Example: uint32_t tileLen; uint32_t totalLen;
};

constexpr int64_t CeilDiv(int64_t a, int64_t b) { return (a + b - 1) / b; }
constexpr int64_t CeilAlign(int64_t a, int64_t align) { return CeilDiv(a, align) * align; }

// ============================================================================
// Section 3: Fragment Kernel Class — DAG style (OpDag + TPipe + TBuf<VECCALC>)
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
        // DAG style uses TPipe + TBuf<TPosition::VECCALC>
        // Only allocate buffers needed for THIS fragment
        //
        // pipe.InitBuffer(inBuf, TILE_LENGTH * sizeof(half));
        // pipe.InitBuffer(outBuf, TILE_LENGTH * sizeof(half));
    }

    __aicore__ inline void Process()
    {
        // TODO: implementer fills fragment computation
        // DAG pattern: DataCopy in -> Vec:: operations -> DataCopy out
        // No __VEC_SCOPE__ in DAG mode — use Vec:: API directly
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
        // TODO: implementer fills data movement GM -> UB
        // This fragment must self-contain its data movement for verification
    }

    __aicore__ inline void Compute(int32_t idx)
    {
        // TODO: implementer fills THIS fragment's core computation
        // Only the specific Vec:: operation defined in the fragment table
        // DAG mode: no __VEC_SCOPE__, use Vec:: API directly
    }

    __aicore__ inline void CopyOut(int32_t idx)
    {
        // TODO: implementer fills data movement UB -> GM
    }

    // TPipe + TBuf<VECCALC> (DAG style — no __VEC_SCOPE__, no LocalMemAllocator)
    AscendC::TPipe pipe;
    AscendC::TBuf<AscendC::TPosition::VECCALC> inBuf, outBuf;

    // GlobalTensors — only what this fragment needs
    // TODO: implementer fills GlobalTensor members
};

// ============================================================================
// Section 4: Kernel Entry — DAG uses __aicore__ (NOT __vector__)
// ============================================================================

__global__ __aicore__ void {{fragment_name}}_kernel(
    // TODO: implementer fills GM_ADDR parameters matching Init
    // GM_ADDR inputGm, GM_ADDR outputGm,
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
// Section 5: Host KernelCall (fixed boilerplate — derived from 950_dag.asc.tpl)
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
// Section 6: Host main (derived from 950_dag.asc.tpl)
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
