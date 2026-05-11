/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

// ============================================================================
// Matmul Kernel 直调样例 —— A 全载（A_FULL_LOAD_MODE），BF16 in / BF16 out（dav-3510）
// ----------------------------------------------------------------------------
// 关键约束：transA=false, transB=false（A、B 均行主序）
// 多核策略：仅切 N，每核常驻完整 A
// 适用 shape：Align(m,16) * Align(k,16) * sizeof(A) ≤ ~L1−2·B_buf（dav-3510 上 ≤ ~256KB）
//
// 创建新算子时按下面 [MODIFY] 标记修改。搜索 `[MODIFY]` 即可定位每个改点：
//
// === 必改 ===
//   [MODIFY] N1  函数名 / CMake 目标名 / run.sh OP_NAME 三处保持一致
//   [MODIFY] N2  AType / BType / CType（搭配 sizeA/sizeB/sizeC 字节数）+ DATA_SIZE_FP16
//   [MODIFY] N3  scripts/gen_data.py + verify_result.py 的 dtype / golden / 容差
//
// === 常改 ===
//   [MODIFY] C1  TilingData 增删字段（bias/scale 等额外输入）—— 详见 matmul_basic.md §2.2
//
// === 选改 ===
//   [MODIFY] A1  改回通用模板：DispatchPolicy / Scheduler 换 NO_FULL_LOAD_MODE，
//                tiling 换 MatmulTilingSwat（见 matmul_basic.md）
//   [MODIFY] A2  L1_BUFFER_NUM = 4 等更深 B 端流水（A 仍单缓冲）
//
// 进阶细节（含排错、SFINAE、Tiling 算法）：matmul_pattern.md（共享）+
// matmul_a_full_load.md（A 全载专属）。
// ============================================================================

#include <cstdint>
#include <cstdlib>
#include <exception>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>

#include "acl/acl.h"
#include "kernel_operator.h"

#include "block/block_scheduler_policy.h"
#include "host_utils/acl_utils.h"
#include "host_utils/common_utils.h"
#include "host_utils/io_utils.h"
#include "kernel_utils/layout_utils.h"
#include "kernel/matmul_kernel.h"
#include "tiling/matmul_tiling.h"
#include "tiling/matmul_tiling_data.h"

// ---------------- Kernel 入口 ----------------
// [MODIFY N1] 函数名 `matmul_a_full_load` 需与 CMake 目标名、run.sh OP_NAME 三者保持一致。
// A 全载模板默认锁死 transA=false, transB=false，因此 launcher 是单一模板实例化，无 layout dispatch。
__global__ __aicore__ __cube__ void matmul_a_full_load(
    GM_ADDR dA, GM_ADDR dB, GM_ADDR dC,
    const MatmulTilingData tilingData)
{
    // [MODIFY N2] 输入/输出 dtype。替换原则：
    //   - bf16/fp16/fp8 → BlockMmad 内部自动用 fp32 累加；
    //   - int8         → BlockMmad 内部自动用 int32 累加；
    //   - 不合法组合（如 int8→fp32 L0C）会被硬件 static_assert 拒绝。
    using AType = bfloat16_t;
    using BType = bfloat16_t;
    using CType = bfloat16_t;

    // [PITFALL] A 全载特化锁定 layoutA = layoutB = NDExtLayoutPtn（行主序输入）。
    // 切换到列主序 B（DNExtLayoutPtn）需要在特化内同步改 MakeLayoutBL1 = NZ→ZN 分支，
    // 简单起见模板默认禁用 transB。
    using LayoutA = AscendC::Te::NDExtLayoutPtn;
    using LayoutB = AscendC::Te::NDExtLayoutPtn;
    using LayoutC = AscendC::Te::NDExtLayoutPtn;

    // A 全载特化：DispatchPolicy / Scheduler 都切到 A_FULL_LOAD_MODE。
    using BlockScheduler = MatmulSwatScheduler<A_FULL_LOAD_MODE>;
    using DispatchPolicy = MatmulMultiBlockPolicy<A_FULL_LOAD_MODE>;
    using ProblemShape = MatmulShape;

    using BlockMmad = Block::BlockMmad<DispatchPolicy, AType, LayoutA, BType, LayoutB, CType, LayoutC>;
    using MatmulKernelImpl = Kernel::MatmulKernel<ProblemShape, BlockMmad, BlockScheduler>;
    using Params = typename MatmulKernelImpl::Params;
    using BlockMmadParams = typename BlockMmad::Params;
    using L1Params = typename MatmulKernelImpl::L1Params;
    using BlockSchedulerParams = typename MatmulKernelImpl::BlockSchedulerParams;
    using MatmulTiling = typename MatmulKernelImpl::MatmulTiling;

    // [PITFALL] Params 是聚合初始化，字段顺序、个数必须与 matmul_kernel.h 中声明一致，
    // 否则触发 `excess elements in scalar initializer`。8 字段的 schedulerParams 不能省。
    // [MODIFY C1] 新增 bias / scale 等额外输入：① TilingData 加字段 ② BlockMmadParams 加地址
    // ③ 这里把新地址塞进 mmadParams（详见 matmul_basic.md §2.2）。
    ProblemShape problemShape{tilingData.m, tilingData.n, tilingData.k, 1L};
    BlockMmadParams mmadParams{dA, dB, dC};
    L1Params l1Params{static_cast<uint64_t>(tilingData.kL1)};
    BlockSchedulerParams schedulerParams{
        tilingData.baseM,
        tilingData.baseN,
        tilingData.mTailCnt,
        tilingData.nTailCnt,
        tilingData.mBaseTailSplitCnt,
        tilingData.nBaseTailSplitCnt,
        tilingData.mTailMain,
        tilingData.nTailMain};
    MatmulTiling qbmmParams{
        tilingData.baseM,
        tilingData.baseN,
        tilingData.baseK,
        tilingData.l0cDB};
    Params params{problemShape, mmadParams, l1Params, schedulerParams, qbmmParams};
    MatmulKernelImpl kernel;
    kernel(params);
}

// ---------------- Host 入口 ----------------
int main(int argc, char* argv[])
{
    uint64_t m = 0;
    uint64_t k = 0;
    uint64_t n = 0;
    bool transA = false;
    bool transB = false;  // A 全载锁定行主序 A、B
    try {
        ParseArguments(argc, argv, m, k, n, transA, transB);
        // A 全载特化 static_assert 已经在编译期拦住 transA/transB=true 的 layout，
        // 但 host 这里再加 runtime guard，便于命令行调用直接给出明确错误。
        if (transA) {
            throw std::invalid_argument(
                "ERROR: transA=true is not supported by matmul_a_full_load (locked transA=false)");
        }
        if (transB) {
            throw std::invalid_argument(
                "ERROR: transB=true is not supported by matmul_a_full_load (locked transB=false)");
        }
    } catch (const std::exception& e) {
        std::cerr << e.what() << std::endl;
        PrintUsage(argv[0]);
        return 1;
    }

    constexpr int32_t deviceId = 0;

    try {
        // Host 侧 tiling：A 全载策略；若 m*k 超出 L1 容量，引擎直接 throw。
        // [MODIFY N2] 切 dtype 时同步改 matmul_tiling_constant.h::DATA_SIZE_FP16，
        // 否则 L1 预算按错误字节数估算，要么 OOM 要么吃不满 buffer。
        MatmulTilingData tilingData;
        MatmulTilingAFullLoad tilingEngine;
        tilingEngine.GetTilingData(m, n, k, tilingData);

        // Sanity 打印（排错时直接看出 tiling 参数）：跟 matmul_a_full_load.md §1.5 检查清单对应。
        std::cout << "[A-Full-Load Sanity] usedCoreNum=" << tilingData.usedCoreNum
                  << " baseM=" << tilingData.baseM
                  << " baseN=" << tilingData.baseN
                  << " baseK=" << tilingData.baseK
                  << " kL1=" << tilingData.kL1
                  << std::endl;

        AclRtSession aclSession(deviceId);
        aclSession.Init();
        aclrtStream stream = aclSession.GetStream();

        // [MODIFY N2] dtype byte size：bf16/fp16=2, fp32=4, fp8/int8=1, fp4×2=0.5（按 packed 元素数）。
        uint64_t sizeA = m * k * sizeof(uint16_t);
        uint64_t sizeB = k * n * sizeof(uint16_t);
        uint64_t sizeC = m * n * sizeof(uint16_t);

        ExampleIoPaths paths = GetExampleIoPaths();

        uint16_t* hA = nullptr;
        uint16_t* hB = nullptr;
        uint16_t* hC = nullptr;

        GM_ADDR dA = nullptr;
        GM_ADDR dB = nullptr;
        GM_ADDR dC = nullptr;

        CHECK_COND(
            aclrtMallocHost((void**)&hA, sizeA) == ACL_SUCCESS, "Failed to allocate the host buffer for input A.");
        std::unique_ptr<void, aclError (*)(void*)> hostA(hA, aclrtFreeHost);
        CHECK_COND(
            aclrtMallocHost((void**)&hB, sizeB) == ACL_SUCCESS, "Failed to allocate the host buffer for input B.");
        std::unique_ptr<void, aclError (*)(void*)> hostB(hB, aclrtFreeHost);
        CHECK_COND(
            aclrtMallocHost((void**)&hC, sizeC) == ACL_SUCCESS, "Failed to allocate the host buffer for output C.");
        std::unique_ptr<void, aclError (*)(void*)> hostC(hC, aclrtFreeHost);

        CHECK_COND(ReadExactFile(paths.inputDir + "/input_a.bin", hA, sizeA), "Failed to read input_a.bin.");
        CHECK_COND(ReadExactFile(paths.inputDir + "/input_b.bin", hB, sizeB), "Failed to read input_b.bin.");

        CHECK_COND(
            aclrtMalloc((void**)&dA, sizeA, ACL_MEM_MALLOC_HUGE_ONLY) == ACL_SUCCESS,
            "Failed to allocate the device buffer for input A.");
        std::unique_ptr<void, aclError (*)(void*)> deviceA(dA, aclrtFree);
        CHECK_COND(
            aclrtMalloc((void**)&dB, sizeB, ACL_MEM_MALLOC_HUGE_ONLY) == ACL_SUCCESS,
            "Failed to allocate the device buffer for input B.");
        std::unique_ptr<void, aclError (*)(void*)> deviceB(dB, aclrtFree);
        CHECK_COND(
            aclrtMalloc((void**)&dC, sizeC, ACL_MEM_MALLOC_HUGE_ONLY) == ACL_SUCCESS,
            "Failed to allocate the device buffer for output C.");
        std::unique_ptr<void, aclError (*)(void*)> deviceC(dC, aclrtFree);

        CHECK_COND(
            aclrtMemcpyAsync(dA, sizeA, hA, sizeA, ACL_MEMCPY_HOST_TO_DEVICE, stream) == ACL_SUCCESS,
            "Failed to copy input A from host to device.");
        CHECK_COND(
            aclrtMemcpyAsync(dB, sizeB, hB, sizeB, ACL_MEMCPY_HOST_TO_DEVICE, stream) == ACL_SUCCESS,
            "Failed to copy input B from host to device.");

        // Kernel 直调 <<<usedCoreNum, nullptr, stream>>>。单实例化（transA=transB=false 已锁），
        // 无 layout dispatch（A 全载特化静态绑定行主序 layout）。
        matmul_a_full_load
            <<<tilingData.usedCoreNum, nullptr, stream>>>(dA, dB, dC, tilingData);

        CHECK_COND(
            aclrtMemcpyAsync(hC, sizeC, dC, sizeC, ACL_MEMCPY_DEVICE_TO_HOST, stream) == ACL_SUCCESS,
            "Failed to copy output C from device to host.");
        CHECK_COND(
            aclrtSynchronizeStream(stream) == ACL_SUCCESS,
            "Failed to synchronize the ACL stream after kernel execution.");

        CHECK_COND(WriteFile(paths.outputDir + "/output.bin", hC, sizeC), "Failed to write output.bin.");
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << std::endl;
        return 1;
    }
}
