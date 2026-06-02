/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 */

/*!
 * \file dual_level_quant_batch_matmul_tiling.h
 * \brief Standalone host-side tiling computation for <<<>>> direct invoke mode.
 *
 * Replaces the original gert::TilingContext-based tiling pipeline.
 * Core math is extracted verbatim from adaptive_sliding_window_tiling.cpp.
 * Platform info is obtained from platform_ascendc::PlatformAscendCManager.
 */

#ifndef DUAL_LEVEL_QUANT_BATCH_MATMUL_TILING_H
#define DUAL_LEVEL_QUANT_BATCH_MATMUL_TILING_H

#include <cstdint>
#include "dual_level_quant_batch_matmul_tilingdata.h"

namespace dual_level_quant_batch_matmul {

/**
 * Simplified operator info, replacing the original gert-dependent DualLevelQuantBatchMatmulInfo.
 * Since dtypes are fixed (fp4x2_e2m1 for x1/x2), format is fixed (ND for x1, NZ for x2),
 * only shape and optional-bias vary.
 */
struct MatmulInfo {
    uint64_t mSize = 0;
    uint64_t kSize = 0;
    uint64_t nSize = 0;
    bool transA = false;
    bool transB = true;
    bool hasBias = false;
    uint64_t level0GroupSize = 512;
    uint64_t level1GroupSize = 32;
};

/**
 * Platform compile info, replacing the original DualLevelQuantBatchMatmulCompileInfo.
 * Values are obtained from PlatformAscendCManager.
 */
struct CompileInfo {
    uint64_t ubSize = 0;
    uint64_t l1Size = 0;
    uint64_t l0cSize = 0;
    uint64_t l0aSize = 0;
    uint64_t l0bSize = 0;
    uint32_t aivNum = 0;
    uint32_t aicNum = 0;
};

/**
 * Compute tiling data for the dual_level_quant_batch_matmul kernel.
 *
 * @param info     Operator shape and attribute info
 * @param compile  Platform compile info (filled by FillCompileInfo if not provided)
 * @return         Computed tiling data ready for kernel launch
 * @throws std::runtime_error if input validation fails
 */
DualLevelQuantBatchMatmulBasicTilingData ComputeTiling(
    const MatmulInfo& info, const CompileInfo& compile);

/**
 * Fill CompileInfo from the current NPU platform.
 */
CompileInfo FillCompileInfo();

} // namespace dual_level_quant_batch_matmul

#endif // DUAL_LEVEL_QUANT_BATCH_MATMUL_TILING_H
