#ifndef __SOFTMAX_V4__KERNEL_FUN_H__
#define __SOFTMAX_V4__KERNEL_FUN_H__

#undef __global__
#define __global__ inline
#define softmax_v4 softmax_v4_origin
#include "/mnt/workspace/gitCode/cann/tmp/cann-skills/teams/agent-skills/ascend-kernel/csrc/ops/softmax_v4/op_kernel/softmax_v4.cpp"

#undef softmax_v4
#undef __global__
#if ASCENDC_CPU_DEBUG
#define __global__
#else
#define __global__ __attribute__((cce_kernel))
#endif

#ifndef ONE_CORE_DUMP_SIZE
#define ONE_CORE_DUMP_SIZE 1048576 * 1
#endif

extern "C" __global__ [aicore] void auto_gen_softmax_v4_kernel(
__attribute__((cce_global)) uint8_t* x, __attribute__((cce_global)) uint8_t* y, int64_t totalRows, int64_t dimLength, int64_t dimLengthAlign, int64_t formerNum, int64_t formerLength, int64_t tailLength, GM_ADDR overflow_status) {
#if defined(HAVE_WORKSPACE)
    GM_ADDR workspace_param;
    GM_ADDR workspace_usr;
#if defined(HAVE_TILING)
    workspace_param = formerLength;
#else
    workspace_param = tailLength;
#endif
    AscendC::SetSysWorkspaceForce(workspace_param);
    workspace_usr = AscendC::GetUserWorkspace(workspace_param);
#if defined(HAVE_TILING)
    formerLength = workspace_usr;
#else
    tailLength = workspace_usr;
#endif
#endif
    softmax_v4_origin(x, y, totalRows, dimLength, dimLengthAlign, formerNum, formerLength, tailLength);
#if defined(ASCENDC_DUMP) && defined(ASCENDC_DEBUG)
    AscendC::WriteBackOverflow(overflow_status);
#endif
#if defined(__DAV_C310__)
    pipe_barrier(PIPE_ALL);
    dsb(mem_dsb_t::DSB_ALL);
    dci();
#endif
}

#endif
