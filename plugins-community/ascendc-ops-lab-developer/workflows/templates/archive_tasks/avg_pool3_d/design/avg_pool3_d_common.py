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
    k_h: int
    k_w: int
    s_h: int
    s_w: int
    p_h: int
    p_w: int


class KernelImpls(NamedTuple):
    """Collection of kernel implementation functions for branching dispatch."""
    generic_3d: callable
    reduce_d: callable
    split_c: callable
    split_w: callable
    multi_w: callable


def _decompose_spatial(out_row, out_spatial, out_h, out_w):
    """Decompose a flattened output row index into (n_idx, od, oh, ow)."""
    n_idx = out_row // out_spatial
    out_rem = out_row - n_idx * out_spatial
    od = out_rem // (out_h * out_w)
    od_rem = out_rem - od * (out_h * out_w)
    oh = od_rem // out_w
    ow = od_rem - oh * out_w
    return n_idx, od, oh, ow


def _flatten_5d(n_idx, in_spatial, id_val, hw, h_val, w_dim, w_val):
    """Flatten a (batch, d, h, w) 5-D coordinate into a row offset."""
    return n_idx * in_spatial + id_val * hw + h_val * w_dim + w_val


def _compute_pool_divisor(od, oh, ow, k_d, k_h, k_w, s_d, s_h, s_w, p_d, p_h, p_w, d_dim, h_dim, w_dim,
                          count_include_pad, divisor_override, pool_size):  # noqa: huawei-too-many-arguments
    """Compute the reciprocal divisor for a pooling window at (od, oh, ow)."""
    if divisor_override > 0:
        return 1.0 / divisor_override
    if count_include_pad > 0:
        return 1.0 / pool_size
    d_begin = max(0, od * s_d - p_d)
    h_begin = max(0, oh * s_h - p_h)
    w_begin = max(0, ow * s_w - p_w)
    d_end = min(d_dim, od * s_d - p_d + k_d)
    h_end = min(h_dim, oh * s_h - p_h + k_h)
    w_end = min(w_dim, ow * s_w - p_w + k_w)
    valid = max(0, d_end - d_begin) * max(0, h_end - h_begin) * max(0, w_end - w_begin)
    return 1.0 / valid if valid > 0 else 0.0


def _is_reduce_d_fast_path(window: PoolSpatialWindow):
    """Return True if only the depth dimension participates in pooling."""
    return (window.k_h == 1 and window.k_w == 1
            and window.s_h == 1 and window.s_w == 1
            and window.p_h == 0 and window.p_w == 0)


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
