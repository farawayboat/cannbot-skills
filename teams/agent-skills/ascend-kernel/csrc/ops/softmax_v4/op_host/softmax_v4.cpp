/**
* Copyright (c) 2026 Huawei Technologies Co., Ltd.
* This program is free software, you can redistribute it and/or modify it under the terms and conditions of
* CANN Open Software License Agreement Version 2.0 (the "License").
* Please refer to the License for details. You may not use this file except in compliance with the License.
* THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
* INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
* See LICENSE in the root of the software repository for the full text of the License.
*/

#include "torch_kernel_helper.h"
#include "tiling/platform/platform_ascendc.h"
#include "aclrtlaunch_softmax_v4.h"

namespace ascend_kernel {

at::Tensor softmax_v4(const at::Tensor &self, int64_t dim)
{
    // ---- 输入校验 ----
    TORCH_CHECK(self.dim() > 0, "softmax_v4: input must have at least 1 dimension");
    TORCH_CHECK(self.scalar_type() == at::kHalf || self.scalar_type() == at::kBFloat16 || self.scalar_type() == at::kFloat,
                "softmax_v4: only float16, bfloat16 and float32 are supported, got ", self.scalar_type());

    int64_t ndim = self.dim();
    int64_t normalizedDim = dim < 0 ? dim + ndim : dim;
    TORCH_CHECK(normalizedDim >= 0 && normalizedDim < ndim,
                "softmax_v4: dim ", dim, " is out of range for tensor with ", ndim, " dimensions");

    // ---- 计算行维度 ----
    int64_t dimLength = self.size(normalizedDim);
    if (dimLength == 0) {
        return at::empty_like(self);
    }
    int64_t totalRows = self.numel() / dimLength;

    if (totalRows == 0) {
        return at::empty_like(self);
    }

    at::Tensor x = self.contiguous();
    int64_t dtypeSize = x.element_size();

    // ---- 获取硬件参数 ----
    auto ascendc_platform = platform_ascendc::PlatformAscendCManager::GetInstance();
    int64_t coreNum = static_cast<int64_t>(ascendc_platform->GetCoreNumAiv());
    TORCH_CHECK(coreNum > 0, "softmax_v4: invalid AIV core count from platform");
    uint64_t ubSize;
    ascendc_platform->GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
    int64_t ubSizeLimit = static_cast<int64_t>(ubSize);

    // ---- 对齐 ----
    TORCH_CHECK(dtypeSize > 0, "softmax_v4: invalid dtype element size");
    int64_t alignElements = 32 / dtypeSize;
    int64_t dimLengthAlign = ((dimLength + alignElements - 1) / alignElements) * alignElements;

    // ---- UB 容量检查 ----
    // bufferCoefficient = 16 (所有 dtype): inQ(2x) + outQ(2x) + fp32Buf(2x) = 16 * dimLengthAlign
    int64_t bufferCoefficient = 16;
    TORCH_CHECK(bufferCoefficient > 0, "softmax_v4: bufferCoefficient must be positive");
    int64_t maxDimLength = ubSizeLimit / (bufferCoefficient * dtypeSize);
    maxDimLength = (maxDimLength / alignElements) * alignElements;
    TORCH_CHECK(dimLengthAlign <= maxDimLength,
                "softmax_v4: dimLength ", dimLength, " exceeds UB capacity (max ", maxDimLength, ")");

    // ---- Padding ----
    at::Tensor kernelInput;
    if (dimLength != dimLengthAlign) {
        kernelInput = x.reshape({totalRows, dimLength});
        kernelInput = at::constant_pad_nd(kernelInput, {0, dimLengthAlign - dimLength}, 0.0);
        kernelInput = kernelInput.contiguous();
    } else {
        kernelInput = x.reshape({totalRows, dimLengthAlign}).contiguous();
    }
    at::Tensor kernelOutput = at::empty_like(kernelInput);

    // ---- Block 级 tiling (按行分配) ----
    int64_t usedCoreNum = std::min(totalRows, coreNum);
    TORCH_CHECK(usedCoreNum > 0, "softmax_v4: usedCoreNum must be positive (check totalRows/coreNum)");
    int64_t formerLength = (totalRows + usedCoreNum - 1) / usedCoreNum;
    int64_t tailLength = formerLength - 1;
    int64_t formerNum = totalRows - tailLength * usedCoreNum;

    uint32_t blockDim = static_cast<uint32_t>(usedCoreNum);

    EXEC_KERNEL_CMD(softmax_v4, blockDim,
                    kernelInput, kernelOutput,
                    totalRows, dimLength, dimLengthAlign,
                    formerNum, formerLength, tailLength);

    // ---- 去 padding + reshape ----
    at::Tensor output = kernelOutput;
    if (dimLength != dimLengthAlign) {
        output = output.narrow(-1, 0, dimLength).contiguous();
    }
    output = output.reshape(self.sizes());

    return output;
}

}  // namespace ascend_kernel
