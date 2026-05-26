// Copyright (c) 2026 Huawei Technologies Co., Ltd.
// SPDX-License-Identifier: Apache-2.0

#include <torch/extension.h>
#include <torch/library.h>
#include "ops.h"

namespace {

TORCH_LIBRARY_FRAGMENT(npu, m)
{
    m.def("online_softmax(Tensor q, Tensor k, Tensor v, int tile_b) -> Tensor");
}

TORCH_LIBRARY_IMPL(npu, PrivateUse1, m)
{
    m.impl("online_softmax", TORCH_FN(ascend_kernel::online_softmax_torch));
}

at::Tensor online_softmax_meta(const at::Tensor& q, const at::Tensor& k,
                               const at::Tensor& v, int64_t tile_b)
{
    (void)k; (void)v; (void)tile_b;
    return at::empty_like(q);
}

TORCH_LIBRARY_IMPL(npu, Meta, m)
{
    m.impl("online_softmax", &online_softmax_meta);
}

} // namespace
