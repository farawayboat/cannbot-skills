/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 */

/*!
 * \file dual_level_quant_batch_matmul_entry.h
 * \brief <<<>>> direct invoke entry points for dual_level_quant_batch_matmul.
 *
 * Replaces the original extern "C" __global__ + DTYPE_* + GET_TILING_DATA + TILING_KEY_IS registry entry.
 * Split by the two variable template dimensions: yType (bf16/fp16) x hasBias (true/false).
 *
 * Host launch example:
 *   DualLevelQuantBatchMatmulBasicTilingData td = ComputeTiling(m, n, k, ...);
 *   dual_level_quant_batch_matmul_bf16<<<td.usedCoreNum, nullptr, stream>>>(
 *       x1Dev, x2Dev, x1L0SDev, x1L1SDev, x2L0SDev, x2L1SDev, nullptr, yDev, wsDev, td);
 */

#pragma once

#include "dual_level_quant_batch_matmul_local_deps.h"
#include "dual_level_quant_batch_matmul_tilingdata.h"
#include "dual_level_quant_batch_matmul_basic_block_controller.h"

// ── Entry 1: bfloat16, no bias ──
__global__ __aicore__ void dual_level_quant_batch_matmul_bf16(
    GM_ADDR x1, GM_ADDR x2, GM_ADDR x1Level0Scale, GM_ADDR x1Level1Scale,
    GM_ADDR x2Level0Scale, GM_ADDR x2Level1Scale, GM_ADDR bias, GM_ADDR y,
    GM_ADDR workspace, const DualLevelQuantBatchMatmulBasicTilingData tilingData)
{
#if !defined(__NPU_HOST__)
    if (workspace == nullptr) {
        return;
    }
    AscendC::InitSocState();
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
    AscendC::TPipe pipe;
    DualLevelQuantBatchMatmul::Arch35::DualLevelQuantBatchMatmulBasicBlockController<
        fp4x2_e2m1_t, fp4x2_e2m1_t, fp8_e8m0_t, float, fp8_e8m0_t, float, float, bfloat16_t, false, true, false>
        op;
    op.Init(x1, x2, x1Level0Scale, x1Level1Scale, x2Level0Scale, x2Level1Scale, bias, y, &tilingData);
    op.Process();
#endif
}

// ── Entry 2: bfloat16, with bias ──
__global__ __aicore__ void dual_level_quant_batch_matmul_bf16_bias(
    GM_ADDR x1, GM_ADDR x2, GM_ADDR x1Level0Scale, GM_ADDR x1Level1Scale,
    GM_ADDR x2Level0Scale, GM_ADDR x2Level1Scale, GM_ADDR bias, GM_ADDR y,
    GM_ADDR workspace, const DualLevelQuantBatchMatmulBasicTilingData tilingData)
{
#if !defined(__NPU_HOST__)
    if (workspace == nullptr) {
        return;
    }
    AscendC::InitSocState();
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
    AscendC::TPipe pipe;
    DualLevelQuantBatchMatmul::Arch35::DualLevelQuantBatchMatmulBasicBlockController<
        fp4x2_e2m1_t, fp4x2_e2m1_t, fp8_e8m0_t, float, fp8_e8m0_t, float, float, bfloat16_t, false, true, true>
        op;
    op.Init(x1, x2, x1Level0Scale, x1Level1Scale, x2Level0Scale, x2Level1Scale, bias, y, &tilingData);
    op.Process();
#endif
}

// ── Entry 3: float16, no bias ──
__global__ __aicore__ void dual_level_quant_batch_matmul_fp16(
    GM_ADDR x1, GM_ADDR x2, GM_ADDR x1Level0Scale, GM_ADDR x1Level1Scale,
    GM_ADDR x2Level0Scale, GM_ADDR x2Level1Scale, GM_ADDR bias, GM_ADDR y,
    GM_ADDR workspace, const DualLevelQuantBatchMatmulBasicTilingData tilingData)
{
#if !defined(__NPU_HOST__)
    if (workspace == nullptr) {
        return;
    }
    AscendC::InitSocState();
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
    AscendC::TPipe pipe;
    DualLevelQuantBatchMatmul::Arch35::DualLevelQuantBatchMatmulBasicBlockController<
        fp4x2_e2m1_t, fp4x2_e2m1_t, fp8_e8m0_t, float, fp8_e8m0_t, float, float, half, false, true, false>
        op;
    op.Init(x1, x2, x1Level0Scale, x1Level1Scale, x2Level0Scale, x2Level1Scale, bias, y, &tilingData);
    op.Process();
#endif
}

// ── Entry 4: float16, with bias ──
__global__ __aicore__ void dual_level_quant_batch_matmul_fp16_bias(
    GM_ADDR x1, GM_ADDR x2, GM_ADDR x1Level0Scale, GM_ADDR x1Level1Scale,
    GM_ADDR x2Level0Scale, GM_ADDR x2Level1Scale, GM_ADDR bias, GM_ADDR y,
    GM_ADDR workspace, const DualLevelQuantBatchMatmulBasicTilingData tilingData)
{
#if !defined(__NPU_HOST__)
    if (workspace == nullptr) {
        return;
    }
    AscendC::InitSocState();
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
    AscendC::TPipe pipe;
    DualLevelQuantBatchMatmul::Arch35::DualLevelQuantBatchMatmulBasicBlockController<
        fp4x2_e2m1_t, fp4x2_e2m1_t, fp8_e8m0_t, float, fp8_e8m0_t, float, float, half, false, true, true>
        op;
    op.Init(x1, x2, x1Level0Scale, x1Level1Scale, x2Level0Scale, x2Level1Scale, bias, y, &tilingData);
    op.Process();
#endif
}
