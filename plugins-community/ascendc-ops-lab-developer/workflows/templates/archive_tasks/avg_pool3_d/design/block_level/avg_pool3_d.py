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

"""Block-level TileLang design for avg_pool3_d.

This file mirrors tile-level mode selection and scheduling, but keeps only
coarse-grained block partition and Vector-side pipeline skeleton.
Fine-grained compute details are intentionally left as TODO comments.
"""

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
    return None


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
    if m_num <= 0:
        raise ValueError(f"m_num must be positive, got {m_num}")

    num_physical_cores = 20
    used_core_num_m = min(num_physical_cores, m_num)
    tasks_per_core_m = (m_num + used_core_num_m - 1) // used_core_num_m

    vec_num = 2
    sub_block_M = block_M // vec_num

    pool_size = kD * kH * kW
    HW = H * W

    split_block_C = block_C if block_C > 0 else 1
    c_num = C // split_block_C
    total_blocks_mc = m_num * c_num
    used_core_num_mc = min(num_physical_cores, total_blocks_mc)
    tasks_per_core_mc = (total_blocks_mc + used_core_num_mc - 1) // used_core_num_mc

    split_w_step = split_w_tile_kw if split_w_tile_kw > 0 else kW
    multi_w_window = multi_w_window_w_num if multi_w_window_w_num > 0 else 1

    @T.prim_func
    def generic_3d(
        X: T.Tensor((N_batch * in_spatial, C), dtype),
        Y: T.Tensor((M_out, C), dtype),
    ):
        with T.Kernel(used_core_num_m, is_npu=True) as (cid, vid):
            core_idx = cid

            # Block-level persistent-kernel pipeline:
            #   1) Fixed physical cores iterate over contiguous output-row blocks.
            #   2) Each AIV sub-block handles one half block_M rows.
            #   3) generic_3d traverses full (kD, kH, kW) window per output row.
            for local_idx in T.serial(tasks_per_core_m):
                bx = core_idx * tasks_per_core_m + local_idx

                with T.Scope("V"):
                    if bx < m_num:
                        row_base = bx * block_M + vid * sub_block_M
                        for m in T.serial(sub_block_M):
                            out_row = row_base + m

                            n_idx = out_row // out_spatial
                            out_rem = out_row - n_idx * out_spatial
                            od = out_rem // (OH * OW)
                            od_rem = out_rem - od * (OH * OW)
                            oh = od_rem // OW
                            ow = od_rem - oh * OW

                            # TODO(tile-level):
                            # - allocate/load UB tiles for one output row on channel span C
                            # - traverse (kd, kh, kw), check boundaries, and accumulate X
                            # - apply avg divisor (divisor_override / pool_size / valid_pool)
                            # - store result to Y[out_row, :]
                            _ = X
                            _ = Y
                            _ = n_idx
                            _ = od
                            _ = oh
                            _ = ow

    @T.prim_func
    def reduce_d(
        X: T.Tensor((N_batch * in_spatial, C), dtype),
        Y: T.Tensor((M_out, C), dtype),
    ):
        with T.Kernel(used_core_num_m, is_npu=True) as (cid, vid):
            core_idx = cid

            # Block-level persistent-kernel pipeline:
            #   1) Task mapping is same as generic_3d.
            #   2) Special shape path where only depth dimension is reduced.
            for local_idx in T.serial(tasks_per_core_m):
                bx = core_idx * tasks_per_core_m + local_idx

                with T.Scope("V"):
                    if bx < m_num:
                        row_base = bx * block_M + vid * sub_block_M
                        for m in T.serial(sub_block_M):
                            out_row = row_base + m

                            n_idx = out_row // out_spatial
                            out_rem = out_row - n_idx * out_spatial
                            od = out_rem // (OH * OW)
                            od_rem = out_rem - od * (OH * OW)
                            oh = od_rem // OW
                            ow = od_rem - oh * OW

                            # TODO(tile-level):
                            # - load one (oh, ow) location and reduce only along kD
                            # - apply avg divisor policy and store Y[out_row, :]
                            _ = X
                            _ = Y
                            _ = n_idx
                            _ = od
                            _ = oh
                            _ = ow

    @T.prim_func
    def split_c(
        X: T.Tensor((N_batch * in_spatial, C), dtype),
        Y: T.Tensor((M_out, C), dtype),
    ):
        with T.Kernel(used_core_num_mc, is_npu=True) as (cid, vid):
            core_idx = cid

            # Block-level persistent-kernel pipeline:
            #   1) Logical task is (output-row block, channel block).
            #   2) Different cores process disjoint channel tiles of one output row.
            for local_idx in T.serial(tasks_per_core_mc):
                task_id = core_idx * tasks_per_core_mc + local_idx
                bc = task_id // m_num
                bx = task_id % m_num

                with T.Scope("V"):
                    if task_id < total_blocks_mc:
                        row_base = bx * block_M + vid * sub_block_M
                        c_base = bc * split_block_C

                        for m in T.serial(sub_block_M):
                            out_row = row_base + m

                            n_idx = out_row // out_spatial
                            out_rem = out_row - n_idx * out_spatial
                            od = out_rem // (OH * OW)
                            od_rem = out_rem - od * (OH * OW)
                            oh = od_rem // OW
                            ow = od_rem - oh * OW

                            # TODO(tile-level):
                            # - process pooling window for channel tile [c_base:c_base+split_block_C)
                            # - apply avg divisor policy and store Y[out_row, c_base:...]
                            _ = X
                            _ = Y
                            _ = c_base
                            _ = n_idx
                            _ = od
                            _ = oh
                            _ = ow

    @T.prim_func
    def split_w(
        X: T.Tensor((N_batch * in_spatial, C), dtype),
        Y: T.Tensor((M_out, C), dtype),
    ):
        with T.Kernel(used_core_num_m, is_npu=True) as (cid, vid):
            core_idx = cid

            # Block-level persistent-kernel pipeline:
            #   1) Task mapping is same as generic_3d.
            #   2) Width reduction loop is split into chunks of split_w_step.
            for local_idx in T.serial(tasks_per_core_m):
                bx = core_idx * tasks_per_core_m + local_idx

                with T.Scope("V"):
                    if bx < m_num:
                        row_base = bx * block_M + vid * sub_block_M
                        for m in T.serial(sub_block_M):
                            out_row = row_base + m

                            n_idx = out_row // out_spatial
                            out_rem = out_row - n_idx * out_spatial
                            od = out_rem // (OH * OW)
                            od_rem = out_rem - od * (OH * OW)
                            oh = od_rem // OW
                            ow = od_rem - oh * OW

                            # TODO(tile-level):
                            # - split kw traversal into kw_base/kw_local by split_w_step
                            # - accumulate pooled value for full channel span C
                            # - apply avg divisor policy and store Y[out_row, :]
                            _ = X
                            _ = Y
                            _ = split_w_step
                            _ = n_idx
                            _ = od
                            _ = oh
                            _ = ow

    @T.prim_func
    def multi_w(
        X: T.Tensor((N_batch * in_spatial, C), dtype),
        Y: T.Tensor((M_out, C), dtype),
    ):
        with T.Kernel(used_core_num_m, is_npu=True) as (cid, vid):
            core_idx = cid

            # Block-level persistent-kernel pipeline:
            #   1) Task mapping is same as generic_3d.
            #   2) For aligned ow, one task computes multi_w_window consecutive outputs.
            #   3) Prefix branch handles unaligned head of each row segment.
            for local_idx in T.serial(tasks_per_core_m):
                bx = core_idx * tasks_per_core_m + local_idx

                with T.Scope("V"):
                    if bx < m_num:
                        row_base = bx * block_M + vid * sub_block_M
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
                                                # TODO(tile-level):
                                                # - compute one output at (od, oh, cur_ow)
                                                # - apply divisor_override/count_include_pad policy
                                                # - store Y[out_row + local_w, :]
                                                _ = X
                                                _ = Y
                                                _ = n_idx
                                                _ = od
                                                _ = oh
                                                _ = cur_ow
                                elif m == 0:
                                    prefix_len = multi_w_window - (ow % multi_w_window)
                                    for local_w in T.serial(multi_w_window):
                                        if local_w < prefix_len:
                                            if local_w < sub_block_M - m:
                                                if local_w < OW - ow:
                                                    cur_ow = ow + local_w
                                                    # TODO(tile-level):
                                                    # - handle unaligned prefix outputs before steady-state multi_w
                                                    # - store Y[out_row + local_w, :]
                                                    _ = X
                                                    _ = Y
                                                    _ = n_idx
                                                    _ = od
                                                    _ = oh
                                                    _ = cur_ow

    split_c_ready = block_C > 0 and C % block_C == 0
    window = PoolSpatialWindow(kH=kH, kW=kW, sH=sH, sW=sW, pH=pH, pW=pW)
    impls = KernelImpls(generic_3d=generic_3d, reduce_d=reduce_d,
                        split_c=split_c, split_w=split_w, multi_w=multi_w)
    return _resolve_kernel_mode(split_mode, split_c_ready, multi_w_window,
                                window, impls)
