/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the CANN Open Software License Agreement Version 2.0.
 *
 * probe_iter2_batch_matmul —— BMM (Batch MatMul) BF16 穿刺
 * Shape: [B, M, K] x [B, K, N] -> [B, M, N]  (B=8, M=32, K=64, N=32)
 * transB=true (DNExt), NO_FULL_LOAD_MODE (SWAT)
 *
 * 改造要点：
 *   - Kernel 侧 MatmulKernel 增加 batch 维循环（Process 内按 bIdx 遍历，
 *     每个 batch 独立做 2D GEMM，GM 地址按 batch stride 偏移）
 *   - Host 侧：分配 B*M*K, B*K*N, B*M*N 内存；problemShape.b = batch
 *   - Tiling 仍用 2D GEMM 的 M, K, N 计算（所有 batch 共享同一 tiling 策略）
 */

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
// transB=true → DNExtLayoutPtn (列主序 B)
template <class LayoutB>
__global__ __aicore__ __cube__ void matmul_custom(
    GM_ADDR dA, GM_ADDR dB, GM_ADDR dC,
    const MatmulTilingData tilingData)
{
    using AType = bfloat16_t;
    using BType = bfloat16_t;
    using CType = bfloat16_t;

    using layoutA = AscendC::Te::NDExtLayoutPtn;   // transA=false
    using layoutC = AscendC::Te::NDExtLayoutPtn;

    using BlockScheduler = MatmulSwatScheduler<NO_FULL_LOAD_MODE>;
    using DispatchPolicy = MatmulMultiBlockPolicy<NO_FULL_LOAD_MODE>;
    using ProblemShape = MatmulShape;

    using BlockMmad = Block::BlockMmad<DispatchPolicy, AType, layoutA, BType, LayoutB, CType, layoutC>;
    using MatmulKernelImpl = Kernel::MatmulKernel<ProblemShape, BlockMmad, BlockScheduler>;

    // problemShape.b = batch 维度（BMM 关键：从 tilingData.batch 读取）
    ProblemShape problemShape{tilingData.m, tilingData.n, tilingData.k, tilingData.batch};
    // batch stride（每个 batch 在 GM 中的字节偏移）
    // A stride = M * K * sizeof(bfloat16_t), B stride = K * N * sizeof(bfloat16_t),
    // C stride = M * N * sizeof(bfloat16_t)
    // 但 BlockMmadParams 只存 GM 原始指针，batch 偏移需要在 MatmulKernel 内处理
    typename BlockMmad::Params mmadParams{dA, dB, dC};
    typename MatmulKernelImpl::L1Params l1Params{static_cast<uint64_t>(tilingData.kL1)};
    typename MatmulKernelImpl::BlockSchedulerParams schedulerParams{
        tilingData.baseM,
        tilingData.baseN,
        tilingData.mTailCnt,
        tilingData.nTailCnt,
        tilingData.mBaseTailSplitCnt,
        tilingData.nBaseTailSplitCnt,
        tilingData.mTailMain,
        tilingData.nTailMain};
    typename MatmulKernelImpl::MatmulTiling qbmmParams{
        tilingData.baseM,
        tilingData.baseN,
        tilingData.baseK,
        tilingData.l0cDB};

    // [BMM] 新增 BatchParams：batch stride 用于 GM 地址偏移
    typename MatmulKernelImpl::BatchParams batchParams{
        static_cast<uint64_t>(tilingData.m * tilingData.k * sizeof(bfloat16_t)),  // strideA
        static_cast<uint64_t>(tilingData.k * tilingData.n * sizeof(bfloat16_t)),  // strideB
        static_cast<uint64_t>(tilingData.m * tilingData.n * sizeof(bfloat16_t))   // strideC
    };

    typename MatmulKernelImpl::Params params{
        problemShape, mmadParams, l1Params, schedulerParams, qbmmParams, batchParams};
    MatmulKernelImpl kernel;
    kernel(params);
}

// ---------------- Host 入口 ----------------
int main(int argc, char* argv[])
{
    uint64_t m = 0;
    uint64_t k = 0;
    uint64_t n = 0;
    uint64_t batch = 1;  // 默认 batch=1 (2D GEMM)
    bool transA = false;
    bool transB = true;
    try {
        // BMM 参数格式: M K N batch transA transB
        if (argc < 4) {
            throw std::invalid_argument("Usage: matmul_custom M K N [batch] [transA] [transB]");
        }
        m = std::stoul(argv[1]);
        k = std::stoul(argv[2]);
        n = std::stoul(argv[3]);
        batch = (argc >= 5) ? std::stoul(argv[4]) : 1;
        transA = (argc >= 6) ? (std::string(argv[5]) == "true") : false;
        transB = (argc >= 7) ? (std::string(argv[6]) == "true") : true;

        if (transA) {
            throw std::invalid_argument("ERROR: transA=true is not supported yet");
        }
        if (m < 16 || n < 16 || k < 16) {
            throw std::invalid_argument("ERROR: M, N, K must be >= 16 (Blaze BLOCK_CUBE alignment)");
        }
    } catch (const std::exception& e) {
        std::cerr << e.what() << std::endl;
        return 1;
    }

    constexpr int32_t deviceId = 0;

    try {
        // Tiling 使用 2D GEMM 的 M, K, N 计算（所有 batch 共享同一 tiling）
        MatmulTilingData tilingData;
        MatmulTilingSwat tilingEngine;
        tilingEngine.GetTilingData(m, n, k, tilingData);
        // 写入 batch 维度
        tilingData.batch = static_cast<uint32_t>(batch);

        AclRtSession aclSession(deviceId);
        aclSession.Init();
        aclrtStream stream = aclSession.GetStream();

        // [BMM] 内存分配：B*M*K, B*K*N, B*M*N
        uint64_t strideA = m * k * sizeof(uint16_t);
        uint64_t strideB = k * n * sizeof(uint16_t);
        uint64_t strideC = m * n * sizeof(uint16_t);
        uint64_t sizeA = batch * strideA;
        uint64_t sizeB = batch * strideB;
        uint64_t sizeC = batch * strideC;

        ExampleIoPaths paths = GetExampleIoPaths();

        uint16_t* hA = nullptr;
        uint16_t* hB = nullptr;
        uint16_t* hC = nullptr;

        GM_ADDR dA = nullptr;
        GM_ADDR dB = nullptr;
        GM_ADDR dC = nullptr;

        CHECK_COND(
            aclrtMallocHost((void**)&hA, sizeA) == ACL_SUCCESS, "Failed to allocate host buffer for input A.");
        std::unique_ptr<void, aclError (*)(void*)> hostA(hA, aclrtFreeHost);
        CHECK_COND(
            aclrtMallocHost((void**)&hB, sizeB) == ACL_SUCCESS, "Failed to allocate host buffer for input B.");
        std::unique_ptr<void, aclError (*)(void*)> hostB(hB, aclrtFreeHost);
        CHECK_COND(
            aclrtMallocHost((void**)&hC, sizeC) == ACL_SUCCESS, "Failed to allocate host buffer for output C.");
        std::unique_ptr<void, aclError (*)(void*)> hostC(hC, aclrtFreeHost);

        CHECK_COND(ReadExactFile(paths.inputDir + "/input_a.bin", hA, sizeA), "Failed to read input_a.bin.");
        CHECK_COND(ReadExactFile(paths.inputDir + "/input_b.bin", hB, sizeB), "Failed to read input_b.bin.");

        CHECK_COND(
            aclrtMalloc((void**)&dA, sizeA, ACL_MEM_MALLOC_HUGE_ONLY) == ACL_SUCCESS,
            "Failed to allocate device buffer for input A.");
        std::unique_ptr<void, aclError (*)(void*)> deviceA(dA, aclrtFree);
        CHECK_COND(
            aclrtMalloc((void**)&dB, sizeB, ACL_MEM_MALLOC_HUGE_ONLY) == ACL_SUCCESS,
            "Failed to allocate device buffer for input B.");
        std::unique_ptr<void, aclError (*)(void*)> deviceB(dB, aclrtFree);
        CHECK_COND(
            aclrtMalloc((void**)&dC, sizeC, ACL_MEM_MALLOC_HUGE_ONLY) == ACL_SUCCESS,
            "Failed to allocate device buffer for output C.");
        std::unique_ptr<void, aclError (*)(void*)> deviceC(dC, aclrtFree);

        CHECK_COND(
            aclrtMemcpyAsync(dA, sizeA, hA, sizeA, ACL_MEMCPY_HOST_TO_DEVICE, stream) == ACL_SUCCESS,
            "Failed to copy input A from host to device.");
        CHECK_COND(
            aclrtMemcpyAsync(dB, sizeB, hB, sizeB, ACL_MEMCPY_HOST_TO_DEVICE, stream) == ACL_SUCCESS,
            "Failed to copy input B from host to device.");

        // Kernel launch: batch 维度通过 tilingData.batch 传入
        if (transB) {
            matmul_custom<AscendC::Te::DNExtLayoutPtn>
                <<<tilingData.usedCoreNum, nullptr, stream>>>(dA, dB, dC, tilingData);
        } else {
            matmul_custom<AscendC::Te::NDExtLayoutPtn>
                <<<tilingData.usedCoreNum, nullptr, stream>>>(dA, dB, dC, tilingData);
        }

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