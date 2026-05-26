// Copyright (c) 2026 Huawei Technologies Co., Ltd.
// SPDX-License-Identifier: Apache-2.0

#ifndef OPS_H
#define OPS_H

#include <torch/extension.h>

namespace ascend_kernel {

at::Tensor online_softmax_torch(const at::Tensor& q, const at::Tensor& k,
                                const at::Tensor& v, int64_t tile_b);

} // namespace ascend_kernel

#endif // OPS_H
