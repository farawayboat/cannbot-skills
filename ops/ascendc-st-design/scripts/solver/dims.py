#!/usr/bin/env python3
#
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
#
import random


def unique_dims_in_range(ndim, length, seed=None):
    if seed is not None:
        random.seed(seed)
    actual = min(length, ndim)
    if actual <= 0:
        return []
    return sorted(random.sample(range(0, ndim), actual))


def normalize_dim(d, ndim):
    return d + ndim if d < 0 else d


def normalize_dims(dims, ndim):
    return [normalize_dim(d, ndim) for d in dims]
