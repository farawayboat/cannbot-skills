/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the software repository for the full text of the License.
 */

#include <cstdint>
#include "acl/acl.h"
#include <torch/extension.h>
#include "torch_npu/csrc/core/npu/NPUStream.h"
#include "../op_kernel/abs_tiling.h"

// extern 声明 kernel 入口
extern "C" void abs_kernel(uint32_t blockDim, void *l2Ctrl, aclrtStream stream,
                           uint8_t *x, uint8_t *y, uint8_t *tiling);

// Host Tiling 计算（从 abs.asc 复制）
AbsTilingData ComputeTiling(int64_t dim0, int64_t elemBytes, int64_t availableCoreNum)
{
    AbsTilingData tiling;
    tiling.dim0 = dim0;

    int64_t minDtypeBits = elemBytes * 8;
    int64_t coreNum = (dim0 * minDtypeBits + MIN_TILING_BITS - 1) / MIN_TILING_BITS;
    coreNum = std::min(coreNum, availableCoreNum);
    tiling.coreNum = static_cast<int32_t>(coreNum);

    int64_t blockFormer = ((dim0 + coreNum - 1) / coreNum + ELEM_ALIGN_FACTOR - 1) /
                          ELEM_ALIGN_FACTOR * ELEM_ALIGN_FACTOR;
    tiling.blockFormer = blockFormer;
    tiling.blockNum = (dim0 + blockFormer - 1) / blockFormer;

    int64_t bufferNum = 2;
    int64_t bufferDivisor = bufferNum * elemBytes;
    int64_t maxElemNum = UB_SIZE / bufferDivisor;
    int64_t alignFactor = ALIGN_256 / elemBytes;
    tiling.ubFormer = (maxElemNum / alignFactor) * alignFactor;

    tiling.ubLoopOfFormerBlock = (blockFormer + tiling.ubFormer - 1) / tiling.ubFormer;
    tiling.ubTailOfFormerBlock = blockFormer - (tiling.ubLoopOfFormerBlock - 1) * tiling.ubFormer;

    int64_t blockTail = dim0 - (tiling.blockNum - 1) * blockFormer;
    tiling.ubLoopOfTailBlock = (blockTail + tiling.ubFormer - 1) / tiling.ubFormer;
    tiling.ubTailOfTailBlock = blockTail - (tiling.ubLoopOfTailBlock - 1) * tiling.ubFormer;

    int64_t align32Elem = ALIGN_32 / elemBytes;
    if (tiling.ubTailOfFormerBlock % align32Elem != 0) {
        tiling.ubTailOfFormerBlock = (tiling.ubTailOfFormerBlock / align32Elem + 1) * align32Elem;
    }
    if (tiling.ubTailOfTailBlock % align32Elem != 0) {
        tiling.ubTailOfTailBlock = (tiling.ubTailOfTailBlock / align32Elem + 1) * align32Elem;
    }

    return tiling;
}

// 算子 PyTorch 实现
namespace ascend_kernel {

at::Tensor abs_torch(const at::Tensor& x)
{
    TORCH_CHECK(x.scalar_type() == at::kHalf || x.scalar_type() == at::kFloat,
                "only FP16/FP32 supported");
    TORCH_CHECK(x.is_privateuseone(), "x must be on NPU");

    at::Tensor y = at::empty_like(x);

    int64_t totalElements = x.numel();
    TORCH_CHECK(totalElements > 0, "input tensor must not be empty");

    auto aclStream = c10_npu::getCurrentNPUStream().stream(true);

    // 查询核数
    int32_t deviceId = -1;
    aclrtGetDevice(&deviceId);
    int64_t availableCoreNum = 0;
    auto ret = aclrtGetDeviceInfo(deviceId, ACL_DEV_ATTR_VECTOR_CORE_NUM, &availableCoreNum);
    TORCH_CHECK(ret == ACL_SUCCESS && availableCoreNum > 0, "failed to get NPU core count");

    // 计算元素大小（FP16=2, FP32=4）
    int64_t elemBytes = (x.scalar_type() == at::kHalf) ? 2 : 4;

    // Tiling 计算
    AbsTilingData tiling = ComputeTiling(totalElements, elemBytes, availableCoreNum);
    uint32_t blockNum = static_cast<uint32_t>(tiling.blockNum);

    // Tiling 数据搬到 device
    at::Tensor tilingTensor = at::empty(
        {static_cast<int64_t>(sizeof(AbsTilingData))},
        x.options().dtype(at::kByte));
    aclrtMemcpy(tilingTensor.mutable_data_ptr(), sizeof(AbsTilingData),
        &tiling, sizeof(AbsTilingData), ACL_MEMCPY_HOST_TO_DEVICE);

    // 调用 kernel
    abs_kernel(blockNum, nullptr, aclStream,
        reinterpret_cast<uint8_t*>(x.mutable_data_ptr()),
        reinterpret_cast<uint8_t*>(y.mutable_data_ptr()),
        reinterpret_cast<uint8_t*>(tilingTensor.mutable_data_ptr()));

    return y;
}

} // namespace ascend_kernel