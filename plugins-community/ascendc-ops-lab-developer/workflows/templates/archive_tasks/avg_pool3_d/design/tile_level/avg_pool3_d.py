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

import tilelang
import tilelang.language as T
from typing import NamedTuple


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


def _compute_pool_divisor(od, oh, ow, kD, kH, kW, sD, sH, sW, pD, pH, pW, D, H, W,
                          count_include_pad, divisor_override, pool_size):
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
                          window, impls):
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
    return impls.generic_3d


@tilelang.jit(out_idx=[1], pass_configs=pass_configs)
def avg_pool3_d(  # noqa
    N_batch,
    C,
    D,
    H,
    W,
    OD,
    OH,
    OW,
    kD,
    kH,
    kW,
    sD,
    sH,
    sW,
    pD,
    pH,
    pW,
    count_include_pad,
    divisor_override,
    block_C=0,
    dtype="float32",
    split_mode=0,
    split_w_tile_kw=0,
    multi_w_window_w_num=1,
):
    in_spatial = D * H * W
    out_spatial = OD * OH * OW
    M_out = N_batch * out_spatial

    block_M = 0
    for candidate in (64, 32, 16, 8, 4, 2):
        if candidate <= M_out and M_out % candidate == 0:
            block_M = candidate
            break
    if block_M == 0:
        raise ValueError(
            f"Unsupported output spatial size: M_out={M_out} is not divisible by any block_M in [2,4,8,16,32,64]"
        )

    m_num = M_out // block_M
    vec_num = 2
    sub_block_M = block_M // vec_num

    pool_size = kD * kH * kW
    HW = H * W

    split_block_C = block_C if block_C > 0 else 1
    c_num = C // split_block_C
    split_w_step = split_w_tile_kw if split_w_tile_kw > 0 else kW
    multi_w_window = multi_w_window_w_num if multi_w_window_w_num > 0 else 1

    @T.prim_func
    def generic_3d(
        X: T.Tensor((N_batch * in_spatial, C), dtype),
        Y: T.Tensor((M_out, C), dtype),
    ):
        with T.Kernel(m_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_M + vid * sub_block_M

            acc_ub = T.alloc_ub((1, C), dtype)
            inp_ub = T.alloc_ub((1, C), dtype)
            out_ub = T.alloc_ub((1, C), dtype)

            with T.Scope("V"):
                for m in T.serial(sub_block_M):
                    out_row = row_base + m

                    n_idx = out_row // out_spatial
                    out_rem = out_row - n_idx * out_spatial
                    od = out_rem // (OH * OW)
                    od_rem = out_rem - od * (OH * OW)
                    oh = od_rem // OW
                    ow = od_rem - oh * OW

                    T.tile.fill(acc_ub, T.float32(0.0))

                    for kd in T.serial(kD):
                        id_val = od * sD - pD + kd
                        if id_val >= 0:
                            if id_val < D:
                                for kh in T.serial(kH):
                                    ih_val = oh * sH - pH + kh
                                    if ih_val >= 0:
                                        if ih_val < H:
                                            for kw in T.serial(kW):
                                                iw_val = ow * sW - pW + kw
                                                if iw_val >= 0:
                                                    if iw_val < W:
                                                        in_row = n_idx * in_spatial + id_val * HW + ih_val * W + iw_val
                                                        T.copy(X[in_row, 0], inp_ub)
                                                        T.tile.add(acc_ub, acc_ub, inp_ub)

                    if divisor_override > 0:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / divisor_override))
                    else:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / pool_size))

                    T.copy(out_ub, Y[out_row, 0])

    @T.prim_func
    def reduce_d(
        X: T.Tensor((N_batch * in_spatial, C), dtype),
        Y: T.Tensor((M_out, C), dtype),
    ):
        with T.Kernel(m_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_M + vid * sub_block_M

            acc_ub = T.alloc_ub((1, C), dtype)
            inp_ub = T.alloc_ub((1, C), dtype)
            out_ub = T.alloc_ub((1, C), dtype)

            with T.Scope("V"):
                for m in T.serial(sub_block_M):
                    out_row = row_base + m

                    n_idx = out_row // out_spatial
                    out_rem = out_row - n_idx * out_spatial
                    od = out_rem // (OH * OW)
                    od_rem = out_rem - od * (OH * OW)
                    oh = od_rem // OW
                    ow = od_rem - oh * OW

                    T.tile.fill(acc_ub, T.float32(0.0))

                    for kd in T.serial(kD):
                        id_val = od * sD - pD + kd
                        if id_val >= 0:
                            if id_val < D:
                                in_row = n_idx * in_spatial + id_val * HW + oh * W + ow
                                T.copy(X[in_row, 0], inp_ub)
                                T.tile.add(acc_ub, acc_ub, inp_ub)

                    if divisor_override > 0:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / divisor_override))
                    else:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / pool_size))

                    T.copy(out_ub, Y[out_row, 0])

    @T.prim_func
    def split_c(
        X: T.Tensor((N_batch * in_spatial, C), dtype),
        Y: T.Tensor((M_out, C), dtype),
    ):
        with T.Kernel(m_num * c_num, is_npu=True) as (cid, vid):
            bx = cid % m_num
            bc = cid // m_num
            row_base = bx * block_M + vid * sub_block_M
            c_base = bc * split_block_C

            acc_ub = T.alloc_ub((1, split_block_C), dtype)
            inp_ub = T.alloc_ub((1, split_block_C), dtype)
            out_ub = T.alloc_ub((1, split_block_C), dtype)

            with T.Scope("V"):
                for m in T.serial(sub_block_M):
                    out_row = row_base + m

                    n_idx = out_row // out_spatial
                    out_rem = out_row - n_idx * out_spatial
                    od = out_rem // (OH * OW)
                    od_rem = out_rem - od * (OH * OW)
                    oh = od_rem // OW
                    ow = od_rem - oh * OW

                    T.tile.fill(acc_ub, T.float32(0.0))

                    for kd in T.serial(kD):
                        id_val = od * sD - pD + kd
                        if id_val >= 0:
                            if id_val < D:
                                for kh in T.serial(kH):
                                    ih_val = oh * sH - pH + kh
                                    if ih_val >= 0:
                                        if ih_val < H:
                                            for kw in T.serial(kW):
                                                iw_val = ow * sW - pW + kw
                                                if iw_val >= 0:
                                                    if iw_val < W:
                                                        in_row = n_idx * in_spatial + id_val * HW + ih_val * W + iw_val
                                                        T.copy(X[in_row, c_base], inp_ub)
                                                        T.tile.add(acc_ub, acc_ub, inp_ub)

                    if divisor_override > 0:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / divisor_override))
                    else:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / pool_size))

                    T.copy(out_ub, Y[out_row, c_base])

    @T.prim_func
    def split_w(
        X: T.Tensor((N_batch * in_spatial, C), dtype),
        Y: T.Tensor((M_out, C), dtype),
    ):
        with T.Kernel(m_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_M + vid * sub_block_M

            acc_ub = T.alloc_ub((1, C), dtype)
            inp_ub = T.alloc_ub((1, C), dtype)
            out_ub = T.alloc_ub((1, C), dtype)

            with T.Scope("V"):
                for m in T.serial(sub_block_M):
                    out_row = row_base + m

                    n_idx = out_row // out_spatial
                    out_rem = out_row - n_idx * out_spatial
                    od = out_rem // (OH * OW)
                    od_rem = out_rem - od * (OH * OW)
                    oh = od_rem // OW
                    ow = od_rem - oh * OW

                    T.tile.fill(acc_ub, T.float32(0.0))

                    for kd in T.serial(kD):
                        id_val = od * sD - pD + kd
                        if id_val >= 0:
                            if id_val < D:
                                for kh in T.serial(kH):
                                    ih_val = oh * sH - pH + kh
                                    if ih_val >= 0:
                                        if ih_val < H:
                                            for kw_base in T.serial((kW + split_w_step - 1) // split_w_step):
                                                for kw_local in T.serial(split_w_step):
                                                    kw = kw_base * split_w_step + kw_local
                                                    if kw < kW:
                                                        iw_val = ow * sW - pW + kw
                                                        if iw_val >= 0:
                                                            if iw_val < W:
                                                                in_row = (
                                                                    n_idx * in_spatial
                                                                    + id_val * HW
                                                                    + ih_val * W
                                                                    + iw_val
                                                                )
                                                                T.copy(X[in_row, 0], inp_ub)
                                                                T.tile.add(acc_ub, acc_ub, inp_ub)

                    if divisor_override > 0:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / divisor_override))
                    else:
                        T.tile.mul(out_ub, acc_ub, T.float32(1.0 / pool_size))

                    T.copy(out_ub, Y[out_row, 0])

    @T.prim_func
    def multi_w(
        X: T.Tensor((N_batch * in_spatial, C), dtype),
        Y: T.Tensor((M_out, C), dtype),
    ):
        with T.Kernel(m_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_M + vid * sub_block_M

            acc_ub = T.alloc_ub((1, C), dtype)
            inp_ub = T.alloc_ub((1, C), dtype)
            out_ub = T.alloc_ub((1, C), dtype)

            with T.Scope("V"):
                for m in T.serial(sub_block_M):
                    out_row = row_base + m

                    n_idx = out_row // out_spatial
                    out_rem = out_row - n_idx * out_spatial
                    od = out_rem // (OH * OW)
                    od_rem = out_rem - od * (OH * OW)
                    oh = od_rem // OW
                    ow = od_rem - oh * OW

                    if multi_w_window > 1:
                        if ow % multi_w_window == 0:
                            for local_w in T.serial(multi_w_window):
                                if local_w < sub_block_M - m:
                                    if local_w < OW - ow:
                                        cur_ow = ow + local_w
                                        T.tile.fill(acc_ub, T.float32(0.0))

                                        for kd in T.serial(kD):
                                            id_val = od * sD - pD + kd
                                            if id_val >= 0:
                                                if id_val < D:
                                                    for kh in T.serial(kH):
                                                        ih_val = oh * sH - pH + kh
                                                        if ih_val >= 0:
                                                            if ih_val < H:
                                                                for kw in T.serial(kW):
                                                                    iw_val = cur_ow * sW - pW + kw
                                                                    if iw_val >= 0:
                                                                        if iw_val < W:
                                                                            in_row = (
                                                                                n_idx * in_spatial
                                                                                + id_val * HW
                                                                                + ih_val * W
                                                                                + iw_val
                                                                            )
                                                                            T.copy(X[in_row, 0], inp_ub)
                                                                            T.tile.add(acc_ub, acc_ub, inp_ub)

                                        divisor = _compute_pool_divisor(
                                            od, oh, cur_ow, kD, kH, kW, sD, sH, sW, pD, pH, pW,
                                            D, H, W, count_include_pad, divisor_override, pool_size)
                                        if divisor > 0:
                                            T.tile.mul(out_ub, acc_ub, T.float32(divisor))
                                        else:
                                            T.tile.fill(out_ub, T.float32(0.0))

                                        T.copy(out_ub, Y[out_row + local_w, 0])
                        elif m == 0:
                            prefix_len = multi_w_window - (ow % multi_w_window)
                            for local_w in T.serial(multi_w_window):
                                if local_w < prefix_len:
                                    if local_w < sub_block_M - m:
                                        if local_w < OW - ow:
                                            cur_ow = ow + local_w
                                            T.tile.fill(acc_ub, T.float32(0.0))

                                            for kd in T.serial(kD):
                                                id_val = od * sD - pD + kd
                                                if id_val >= 0:
                                                    if id_val < D:
                                                        for kh in T.serial(kH):
                                                            ih_val = oh * sH - pH + kh
                                                            if ih_val >= 0:
                                                                if ih_val < H:
                                                                    for kw in T.serial(kW):
                                                                        iw_val = cur_ow * sW - pW + kw
                                                                        if iw_val >= 0:
                                                                            if iw_val < W:
                                                                                in_row = (
                                                                                    n_idx * in_spatial
                                                                                    + id_val * HW
                                                                                    + ih_val * W
                                                                                    + iw_val
                                                                                )
                                                                                T.copy(X[in_row, 0], inp_ub)
                                                                                T.tile.add(acc_ub, acc_ub, inp_ub)

                                            if divisor_override > 0:
                                                T.tile.mul(out_ub, acc_ub, T.float32(1.0 / divisor_override))
                                            elif count_include_pad > 0:
                                                T.tile.mul(out_ub, acc_ub, T.float32(1.0 / pool_size))
                                            else:
                                                d_start = od * sD - pD
                                                h_start = oh * sH - pH
                                                w_start = cur_ow * sW - pW

                                                d_begin = d_start
                                                h_begin = h_start
                                                w_begin = w_start
                                                if d_begin < 0:
                                                    d_begin = 0
                                                if h_begin < 0:
                                                    h_begin = 0
                                                if w_begin < 0:
                                                    w_begin = 0

                                                d_end = d_start + kD
                                                h_end = h_start + kH
                                                w_end = w_start + kW

                                                if d_end > D:
                                                    d_end = D
                                                if h_end > H:
                                                    h_end = H
                                                if w_end > W:
                                                    w_end = W

                                                valid_d = d_end - d_begin
                                                valid_h = h_end - h_begin
                                                valid_w = w_end - w_begin
                                                if valid_d < 0:
                                                    valid_d = 0
                                                if valid_h < 0:
                                                    valid_h = 0
                                                if valid_w < 0:
                                                    valid_w = 0

                                                valid_pool = valid_d * valid_h * valid_w
                                                if valid_pool <= 0:
                                                    T.tile.fill(out_ub, T.float32(0.0))
                                                else:
                                                    T.tile.mul(out_ub, acc_ub, T.float32(1.0 / valid_pool))

                                            T.copy(out_ub, Y[out_row + local_w, 0])

    split_c_ready = block_C > 0 and C % block_C == 0
    window = PoolSpatialWindow(kH=kH, kW=kW, sH=sH, sW=sW, pH=pH, pW=pW)
    impls = KernelImpls(generic_3d=generic_3d, reduce_d=reduce_d,
                        split_c=split_c, split_w=split_w, multi_w=multi_w)
    return _resolve_kernel_mode(split_mode, split_c_ready, multi_w_window,
                                window, impls)
