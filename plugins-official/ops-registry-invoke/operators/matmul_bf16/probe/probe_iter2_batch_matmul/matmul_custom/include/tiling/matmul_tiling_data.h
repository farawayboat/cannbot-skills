/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the CANN Open Software License Agreement Version 2.0.
 *
 * \file matmul_tiling_data.h
 * \brief Serialized tiling data passed from host launcher to kernel.
 *
 * [BMM] 增加 batch 字段：problemShape.b = batch 维度
 */

#ifndef MATMUL_TILING_DATA_H
#define MATMUL_TILING_DATA_H

#ifndef __CCE_AICORE__
#include <cstdint>
#endif

#include "kernel_tiling/kernel_tiling.h"

#pragma pack(push, 8)
struct alignas(8) MatmulTilingData {
    uint32_t m{0};
    uint32_t n{0};
    uint32_t k{0};
    uint32_t mL1{0};
    uint32_t nL1{0};
    uint32_t kL1{0};
    uint32_t baseM{0};
    uint32_t baseN{0};
    uint32_t baseK{0};
    uint32_t mTailCnt{0};
    uint32_t nTailCnt{0};
    uint32_t mBaseTailSplitCnt{1};
    uint32_t nBaseTailSplitCnt{1};
    uint32_t mTailMain{0};
    uint32_t nTailMain{0};
    uint32_t usedCoreNum{0};
    uint8_t l1BufferNum{0};
    uint8_t l0cDB{1};
    // [BMM] 新增 batch 字段：batch 维度（2D GEMM 时=1，3D BMM 时≥2）
    uint32_t batch{1};
};
#pragma pack(pop)

#endif // MATMUL_TILING_DATA_H