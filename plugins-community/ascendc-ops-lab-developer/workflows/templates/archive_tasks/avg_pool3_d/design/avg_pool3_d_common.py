#!/usr/bin/env python3
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

"""Shared types and utilities for avg_pool3_d block-level and tile-level designs."""

from typing import NamedTuple

import tilelang


pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True,
}


class PoolSpatialWindow(NamedTuple):
    """Spatial dimension parameters for a pooling kernel window."""
    kH: int
    kW: int
    sH: int
    sW: int
    pH: int
    pW: int


class KernelImpls(NamedTuple):
    """Collection of kernel implementation functions for branching dispatch."""
    generic_3d: callable
    reduce_d: callable
    split_c: callable
    split_w: callable
    multi_w: callable


def _decompose_spatial(out_row, out_spatial, OH, OW):
    """Decompose a flattened output row index into (n_idx, od, oh, ow)."""
    n_idx = out_row // out_spatial
    out_rem = out_row - n_idx * out_spatial
    od = out_rem // (OH * OW)
    od_rem = out_rem - od * (OH * OW)
    oh = od_rem // OW
    ow = od_rem - oh * OW
    return n_idx, od, oh, ow


def _flatten_5d(n_idx, in_spatial, id_val, HW, h_val, W, w_val):
    """Flatten a (batch, d, h, w) 5-D coordinate into a row offset."""
    return n_idx * in_spatial + id_val * HW + h_val * W + w_val


def _compute_pool_divisor(od, oh, ow, kD, kH, kW, sD, sH, sW, pD, pH, pW, D, H, W,
                          count_include_pad, divisor_override, pool_size):  # noqa: huawei-too-many-arguments
    """Compute the reciprocal divisor for a pooling window at (od, oh, ow)."""
    if divisor_override > 0:
        return 1.0 / divisor_override
    if count_include_pad > 0:
        return 1.0 / pool_size
    d_begin = max(0, od * sD - pD)
    h_begin = max(0, oh * sH - pH)
    w_begin = max(0, ow * sW - pW)
    d_end = min(D, od * sD - pD + kD)
    h_end = min(H, oh * sH - pH + kH)
    w_end = min(W, ow * sW - pW + kW)
    valid = max(0, d_end - d_begin) * max(0, h_end - h_begin) * max(0, w_end - w_begin)
    return 1.0 / valid if valid > 0 else 0.0


def _is_reduce_d_fast_path(window: PoolSpatialWindow):
    """Return True if only the depth dimension participates in pooling."""
    return (window.kH == 1 and window.kW == 1
            and window.sH == 1 and window.sW == 1
            and window.pH == 0 and window.pW == 0)


def _resolve_kernel_mode(split_mode, split_c_ready, multi_w_window,
                          window, impls, default=None):
    """Resolve which kernel implementation to use based on input parameters."""
    if _is_reduce_d_fast_path(window):
        return impls.reduce_d
    if split_mode == 1:
        if split_c_ready:
            return impls.split_c
        raise ValueError("split_c requires divisible channel tiles")
    if split_mode == 2:
        return impls.split_w
    if split_mode == 3:
        return impls.multi_w if multi_w_window > 1 else impls.generic_3d
    if split_c_ready:
        return impls.split_c
    return default
