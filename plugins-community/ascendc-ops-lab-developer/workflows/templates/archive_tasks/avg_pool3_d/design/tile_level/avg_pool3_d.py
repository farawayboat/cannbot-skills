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

import sys
from pathlib import Path

import tilelang
import tilelang.language as T

# Import shared types and utilities from the common module.
_COMMON_DIR = Path(__file__).resolve().parent.parent
if str(_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_COMMON_DIR))
from avg_pool3_d_common import (  # noqa: E402
    pass_configs,
    PoolSpatialWindow,
    KernelImpls,
    _decompose_spatial,
    _flatten_5d,
    _compute_pool_divisor,
    _is_reduce_d_fast_path,
    _resolve_kernel_mode,
)


# NOTE: Each @T.prim_func below (generic_3d, reduce_d, split_c, split_w, multi_w)
# shares the same pipeline boilerplate (Kernel setup, row decomposition, UB
# allocation, fill-accumulate-store skeleton).  This is intentional: T.lang
# prim_funcs compile their body into separate compute graphs and *cannot* share
# DSL code via a Python helper.  The common structure is listed in full for
# clarity of each variant's inner logic.


@tilelang.jit(out_idx=[1], pass_configs=pass_configs)
def avg_pool3_d(  # noqa: huawei-too-many-arguments
    n_batch,
    c_dim,
    d_dim,
    h_dim,
    w_dim,
    out_d,
    out_h,
    out_w,
    k_d,
    k_h,
    k_w,
    s_d,
    s_h,
    s_w,
    p_d,
    p_h,
    p_w,
    count_include_pad,
    divisor_override,
    block_c=0,
    dtype="float32",
    split_mode=0,
    split_w_tile_kw=0,
    multi_w_window_w_num=1,
):
    in_spatial = d_dim * h_dim * w_dim
    out_spatial = out_d * out_h * out_w
    m_out = n_batch * out_spatial

    block_m = 0
    for candidate in (64, 32, 16, 8, 4, 2):
        if candidate <= m_out and m_out % candidate == 0:
            block_m = candidate
            break
    if block_m == 0:
        raise ValueError(
            f"Unsupported output spatial size: M_out={m_out} is not divisible by any block_M in [2,4,8,16,32,64]"
        )

    m_num = m_out // block_m
    vec_num = 2
    sub_block_m = block_m // vec_num

    pool_size = k_d * k_h * k_w
    hw = h_dim * w_dim

    split_block_c = block_c if block_c > 0 else 1
    c_num = c_dim // split_block_c
    split_w_step = split_w_tile_kw if split_w_tile_kw > 0 else k_w
    multi_w_window = multi_w_window_w_num if multi_w_window_w_num > 0 else 1

    @T.prim_func
    def generic_3d(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((n_batch * in_spatial, c_dim), dtype),
        y_out: T.Tensor((m_out, c_dim), dtype),
    ):
        with T.Kernel(m_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_m + vid * sub_block_m

            acc_ub = T.alloc_ub((1, c_dim), dtype)
            inp_ub = T.alloc_ub((1, c_dim), dtype)
            out_ub = T.alloc_ub((1, c_dim), dtype)

            with T.Scope("V"):
                for m in T.serial(sub_block_m):
                    out_row = row_base + m

                    n_idx, od, oh, ow = _decompose_spatial(out_row, out_spatial, out_h, out_w)

                    T.tile.fill(acc_ub, T.float32(0.0))

                    for kd in T.serial(k_d):
                        id_val = od * s_d - p_d + kd
                        if id_val >= 0:
                            if id_val < d_dim:
                                for kh in T.serial(k_h):
                                    ih_val = oh * s_h - p_h + kh
                                    if ih_val >= 0:
                                        if ih_val < h_dim:
                                            for kw in T.serial(k_w):
                                                iw_val = ow * s_w - p_w + kw
                                                if iw_val >= 0:
                                                    if iw_val < w_dim:
                                                        in_row = _flatten_5d(n_idx, in_spatial, id_val, hw, ih_val, w_dim, iw_val)
                                                        T.copy(x_in[in_row, 0], inp_ub)
                                                        T.tile.add(acc_ub, acc_ub, inp_ub)

                    if divisor_override > 0:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / divisor_override))
                    else:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / pool_size))

                    T.copy(out_ub, y_out[out_row, 0])

    @T.prim_func
    def reduce_d(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((n_batch * in_spatial, c_dim), dtype),
        y_out: T.Tensor((m_out, c_dim), dtype),
    ):
        with T.Kernel(m_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_m + vid * sub_block_m

            acc_ub = T.alloc_ub((1, c_dim), dtype)
            inp_ub = T.alloc_ub((1, c_dim), dtype)
            out_ub = T.alloc_ub((1, c_dim), dtype)

            with T.Scope("V"):
                for m in T.serial(sub_block_m):
                    out_row = row_base + m

                    n_idx, od, oh, ow = _decompose_spatial(out_row, out_spatial, out_h, out_w)

                    T.tile.fill(acc_ub, T.float32(0.0))

                    for kd in T.serial(k_d):
                        id_val = od * s_d - p_d + kd
                        if id_val >= 0:
                            if id_val < d_dim:
                                in_row = _flatten_5d(n_idx, in_spatial, id_val, hw, oh, w_dim, ow)
                                T.copy(x_in[in_row, 0], inp_ub)
                                T.tile.add(acc_ub, acc_ub, inp_ub)

                    if divisor_override > 0:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / divisor_override))
                    else:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / pool_size))

                    T.copy(out_ub, y_out[out_row, 0])

    @T.prim_func
    def split_c(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((n_batch * in_spatial, c_dim), dtype),
        y_out: T.Tensor((m_out, c_dim), dtype),
    ):
        with T.Kernel(m_num * c_num, is_npu=True) as (cid, vid):
            bx = cid % m_num
            bc = cid // m_num
            row_base = bx * block_m + vid * sub_block_m
            c_base = bc * split_block_c

            acc_ub = T.alloc_ub((1, split_block_c), dtype)
            inp_ub = T.alloc_ub((1, split_block_c), dtype)
            out_ub = T.alloc_ub((1, split_block_c), dtype)

            with T.Scope("V"):
                for m in T.serial(sub_block_m):
                    out_row = row_base + m

                    n_idx, od, oh, ow = _decompose_spatial(out_row, out_spatial, out_h, out_w)

                    T.tile.fill(acc_ub, T.float32(0.0))

                    for kd in T.serial(k_d):
                        id_val = od * s_d - p_d + kd
                        if id_val >= 0:
                            if id_val < d_dim:
                                for kh in T.serial(k_h):
                                    ih_val = oh * s_h - p_h + kh
                                    if ih_val >= 0:
                                        if ih_val < h_dim:
                                            for kw in T.serial(k_w):
                                                iw_val = ow * s_w - p_w + kw
                                                if iw_val >= 0:
                                                    if iw_val < w_dim:
                                                        in_row = _flatten_5d(n_idx, in_spatial, id_val, hw, ih_val, w_dim, iw_val)
                                                        T.copy(x_in[in_row, c_base], inp_ub)
                                                        T.tile.add(acc_ub, acc_ub, inp_ub)

                    if divisor_override > 0:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / divisor_override))
                    else:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / pool_size))

                    T.copy(out_ub, y_out[out_row, c_base])

    @T.prim_func
    def split_w(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((n_batch * in_spatial, c_dim), dtype),
        y_out: T.Tensor((m_out, c_dim), dtype),
    ):
        with T.Kernel(m_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_m + vid * sub_block_m

            acc_ub = T.alloc_ub((1, c_dim), dtype)
            inp_ub = T.alloc_ub((1, c_dim), dtype)
            out_ub = T.alloc_ub((1, c_dim), dtype)

            with T.Scope("V"):
                for m in T.serial(sub_block_m):
                    out_row = row_base + m

                    n_idx, od, oh, ow = _decompose_spatial(out_row, out_spatial, out_h, out_w)

                    T.tile.fill(acc_ub, T.float32(0.0))

                    for kd in T.serial(k_d):
                        id_val = od * s_d - p_d + kd
                        if id_val >= 0:
                            if id_val < d_dim:
                                for kh in T.serial(k_h):
                                    ih_val = oh * s_h - p_h + kh
                                    if ih_val >= 0:
                                        if ih_val < h_dim:
                                            for kw_base in T.serial((k_w + split_w_step - 1) // split_w_step):
                                                for kw_local in T.serial(split_w_step):
                                                    kw = kw_base * split_w_step + kw_local
                                                    if kw < k_w:
                                                        iw_val = ow * s_w - p_w + kw
                                                        if iw_val >= 0:
                                                            if iw_val < w_dim:
                                                                in_row = _flatten_5d(n_idx, in_spatial, id_val, hw, ih_val, w_dim, iw_val)
                                                                T.copy(x_in[in_row, 0], inp_ub)
                                                                T.tile.add(acc_ub, acc_ub, inp_ub)

                    if divisor_override > 0:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / divisor_override))
                    else:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / pool_size))

                    T.copy(out_ub, y_out[out_row, 0])

    @T.prim_func
    def multi_w(  # noqa: huawei-deep-nesting, huawei-too-large-function, huawei-too-complex
        x_in: T.Tensor((n_batch * in_spatial, c_dim), dtype),
        y_out: T.Tensor((m_out, c_dim), dtype),
    ):
        with T.Kernel(m_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_m + vid * sub_block_m

            acc_ub = T.alloc_ub((1, c_dim), dtype)
            inp_ub = T.alloc_ub((1, c_dim), dtype)
            out_ub = T.alloc_ub((1, c_dim), dtype)

            with T.Scope("V"):
                for m in T.serial(sub_block_m):
                    out_row = row_base + m

                    n_idx, od, oh, ow = _decompose_spatial(out_row, out_spatial, out_h, out_w)

                    if multi_w_window > 1:
                        if ow % multi_w_window == 0:
                            for local_w in T.serial(multi_w_window):
                                if local_w < sub_block_m - m:
                                    if local_w < out_w - ow:
                                        cur_ow = ow + local_w
                                        T.tile.fill(acc_ub, T.float32(0.0))

                                        for kd in T.serial(k_d):
                                            id_val = od * s_d - p_d + kd
                                            if id_val >= 0:
                                                if id_val < d_dim:
                                                    for kh in T.serial(k_h):
                                                        ih_val = oh * s_h - p_h + kh
                                                        if ih_val >= 0:
                                                            if ih_val < h_dim:
                                                                for kw in T.serial(k_w):
                                                                    iw_val = cur_ow * s_w - p_w + kw
                                                                    if iw_val >= 0:
                                                                        if iw_val < w_dim:
                                                                            in_row = _flatten_5d(n_idx, in_spatial, id_val, hw, ih_val, w_dim, iw_val)
                                                                            T.copy(x_in[in_row, 0], inp_ub)
                                                                            T.tile.add(acc_ub, acc_ub, inp_ub)

                                        divisor = _compute_pool_divisor(
                                            od, oh, cur_ow, k_d, k_h, k_w, s_d, s_h, s_w, p_d, p_h, p_w,
                                            d_dim, h_dim, w_dim, count_include_pad, divisor_override, pool_size)
                                        if divisor > 0:
                                            T.tile.mul(out_ub, acc_ub, T.float32(divisor))
                                        else:
                                            T.tile.fill(out_ub, T.float32(0.0))

                                        T.copy(out_ub, y_out[out_row + local_w, 0])
                        elif m == 0:
                            prefix_len = multi_w_window - (ow % multi_w_window)
                            for local_w in T.serial(multi_w_window):
                                if local_w < prefix_len:
                                    if local_w < sub_block_m - m:
                                        if local_w < out_w - ow:
                                            cur_ow = ow + local_w
                                            T.tile.fill(acc_ub, T.float32(0.0))

                                            for kd in T.serial(k_d):
                                                id_val = od * s_d - p_d + kd
                                                if id_val >= 0:
                                                    if id_val < d_dim:
                                                        for kh in T.serial(k_h):
                                                            ih_val = oh * s_h - p_h + kh
                                                            if ih_val >= 0:
                                                                if ih_val < h_dim:
                                                                    for kw in T.serial(k_w):
                                                                        iw_val = cur_ow * s_w - p_w + kw
                                                                        if iw_val >= 0:
                                                                            if iw_val < w_dim:
                                                                                in_row = _flatten_5d(n_idx, in_spatial, id_val, hw, ih_val, w_dim, iw_val)
                                                                                T.copy(x_in[in_row, 0], inp_ub)
                                                                                T.tile.add(acc_ub, acc_ub, inp_ub)

                                            divisor = _compute_pool_divisor(
                                                od, oh, cur_ow, k_d, k_h, k_w, s_d, s_h, s_w, p_d, p_h, p_w,
                                                d_dim, h_dim, w_dim, count_include_pad, divisor_override, pool_size)
                                            if divisor > 0:
                                                T.tile.mul(out_ub, acc_ub, T.float32(divisor))
                                            else:
                                                T.tile.fill(out_ub, T.float32(0.0))

                                            T.copy(out_ub, y_out[out_row + local_w, 0])

    split_c_ready = block_c > 0 and c_dim % block_c == 0
    window = PoolSpatialWindow(k_h=k_h, k_w=k_w, s_h=s_h, s_w=s_w, p_h=p_h, p_w=p_w)
    impls = KernelImpls(generic_3d=generic_3d, reduce_d=reduce_d,
                        split_c=split_c, split_w=split_w, multi_w=multi_w)
    return _resolve_kernel_mode(split_mode, split_c_ready, multi_w_window,
                                window, impls, default=impls.generic_3d)
