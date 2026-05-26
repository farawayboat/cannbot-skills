// Copyright (c) 2026 Huawei Technologies Co., Ltd.
// SPDX-License-Identifier: Apache-2.0
//
// PyTorch 接入层：torch::Tensor 接口 + Tiling 计算 + kernel launch

#include <cstdint>
#include "acl/acl.h"
#include <torch/extension.h>
#include "torch_npu/csrc/core/npu/NPUStream.h"
#include "../op_kernel/online_softmax_tiling.h"

// ---- extern 声明 kernel 入口（不 include .asc！）----
// 从 online_softmax_kernel.asc 的核函数签名，去掉 __global__ __vector__，加 extern "C"
extern "C" void online_softmax_custom(uint32_t blockDim, void* l2Ctrl, aclrtStream stream,
                                       uint8_t* qGm, uint8_t* kGm, uint8_t* vGm,
                                       uint8_t* oGm, uint8_t* mGm, uint8_t* lGm,
                                       uint32_t D, uint32_t S2, uint32_t tileB,
                                       uint32_t s2TileNum, uint32_t lastTileB, float scale);

namespace ascend_kernel {

at::Tensor online_softmax_torch(const at::Tensor& q, const at::Tensor& k,
                                const at::Tensor& v, int64_t tile_b)
{
    // 1. 参数校验
    TORCH_CHECK(q.scalar_type() == at::kHalf, "only FP16 supported");
    TORCH_CHECK(k.scalar_type() == at::kHalf, "only FP16 supported");
    TORCH_CHECK(v.scalar_type() == at::kHalf, "only FP16 supported");
    TORCH_CHECK(q.device().type() == c10::DeviceType::PrivateUse1, "q must be on NPU");
    TORCH_CHECK(k.device().type() == c10::DeviceType::PrivateUse1, "k must be on NPU");
    TORCH_CHECK(v.device().type() == c10::DeviceType::PrivateUse1, "v must be on NPU");

    TORCH_CHECK(q.dim() == 2, "q must be [1, D]");
    TORCH_CHECK(k.dim() == 2, "k must be [S2, D]");
    TORCH_CHECK(v.dim() == 2, "v must be [S2, D]");
    TORCH_CHECK(q.size(0) == 1, "q must have batch=1 (single row)");
    TORCH_CHECK(q.size(1) == k.size(1), "q and k must have same D");
    TORCH_CHECK(k.size(0) == v.size(0), "k and v must have same S2");
    TORCH_CHECK(k.size(1) == v.size(1), "k and v must have same D");
    TORCH_CHECK(tile_b > 0, "tile_b must be positive");

    int64_t D = q.size(1);
    int64_t S2 = k.size(0);

    // 2. 分配输出
    at::Tensor o = at::empty_like(q);
    at::Tensor m = at::empty({1}, q.options().dtype(at::kFloat));
    at::Tensor l = at::empty({1}, q.options().dtype(at::kFloat));

    // 3. 获取框架 stream（必须 stream(true) 清 queue）
    auto aclStream = c10_npu::getCurrentNPUStream().stream(true);

    // 4. Tiling 计算
    OnlineSoftmaxTilingData tiling;
    tiling.D = static_cast<uint32_t>(D);
    tiling.S2 = static_cast<uint32_t>(S2);
    tiling.tileB = static_cast<uint32_t>(tile_b);
    tiling.s2TileNum = static_cast<uint32_t>((S2 + tile_b - 1) / tile_b);
    tiling.lastTileB = static_cast<uint32_t>(S2 - (tiling.s2TileNum - 1) * tile_b);
    tiling.scale = 1.0f / sqrtf((float)D);

    // 5. 调用 kernel（单 block 即可，每 kernel 处理一行 Q）
    online_softmax_custom(1, nullptr, aclStream,
                          reinterpret_cast<uint8_t*>(q.mutable_data_ptr()),
                          reinterpret_cast<uint8_t*>(k.mutable_data_ptr()),
                          reinterpret_cast<uint8_t*>(v.mutable_data_ptr()),
                          reinterpret_cast<uint8_t*>(o.mutable_data_ptr()),
                          reinterpret_cast<uint8_t*>(m.mutable_data_ptr()),
                          reinterpret_cast<uint8_t*>(l.mutable_data_ptr()),
                          tiling.D, tiling.S2, tiling.tileB,
                          tiling.s2TileNum, tiling.lastTileB, tiling.scale);

    return o;
}

} // namespace ascend_kernel