/**
 * {{OpName}} Kernel Direct Invoke — ascend950 DAG mode
 *
 * Platform: ascend950 (DAG framework)
 * Style: OpDag base class + ElewiseBaseTiling + declarative compute graph
 * The DAG framework handles scheduling automatically — simplest skeleton.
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
    // DAG mode typically uses ElewiseBaseTiling for simple elementwise ops.
    // For custom tiling, define fields here instead.
};

constexpr int64_t CeilDiv(int64_t a, int64_t b) { return (a + b - 1) / b; }
constexpr int64_t CeilAlign(int64_t a, int64_t align) { return CeilDiv(a, align) * align; }

// ============================================================================
// Section 3: Kernel Class — DAG (OpDag base + declarative compute graph)
// ============================================================================

// TODO: implementer fills DAG kernel class
// DAG mode extends OpDag and declares compute graph declaratively.
// The framework handles pipeline scheduling automatically.
//
// Example:
//   class Kernel{{OpName}} : public AscendC::OpDag {
//   public:
//       __aicore__ inline Kernel{{OpName}}() {}
//
//       __aicore__ inline void Init(GM_ADDR inputGm, GM_ADDR outputGm,
//                                   const {{OpName}}TilingData& tiling)
//       {
//           // Set up GlobalTensors and declare graph nodes
//           inputGlobal.SetGlobalBuffer((__gm__ half *)inputGm, totalLength);
//           outputGlobal.SetGlobalBuffer((__gm__ half *)outputGm, totalLength);
//       }
//
//       __aicore__ inline void Process()
//       {
//           // Declare compute graph — DAG framework schedules execution
//           // ... declarative operations ...
//       }
//
//   private:
//       AscendC::GlobalTensor<half> inputGlobal, outputGlobal;
//   };

// ============================================================================
// Section 4: Kernel Entry — DAG uses __aicore__ (NOT __vector__)
// ============================================================================

__global__ __aicore__ void {{op_name}}_kernel(
    // TODO: implementer fills GM_ADDR parameters matching Kernel class Init
    // GM_ADDR inputGm, GM_ADDR outputGm,
    GM_ADDR tiling)
{
    __gm__ {{OpName}}TilingData *td = (__gm__ {{OpName}}TilingData *)tiling;
    {{OpName}}TilingData t;
    // TODO: implementer copies each tiling field
    // t.fieldName = td->fieldName;

    // TODO: implementer instantiates DAG kernel and runs
    // Kernel{{OpName}} op;
    // op.Init(/* inputGm, outputGm, */ t);
    // op.Process();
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
