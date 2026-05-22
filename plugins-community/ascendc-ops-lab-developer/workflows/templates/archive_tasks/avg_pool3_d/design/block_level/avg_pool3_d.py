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
    _is_reduce_d_fast_path,
    _resolve_kernel_mode,
)


# NOTE: Each @T.prim_func below (generic_3d, reduce_d, split_c, split_w, multi_w)
# shares the same pipeline boilerplate (Kernel setup, row/block decomposition,
# spatial-dimension flattening).  This is intentional: T.lang prim_funcs compile
# their body into separate compute graphs and *cannot* share DSL code via a
# Python helper.  The common structure is listed in full for clarity of each
# variant's inner logic.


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
    if m_num <= 0:
        raise ValueError(f"m_num must be positive, got {m_num}")

    num_physical_cores = 20
    used_core_num_m = min(num_physical_cores, m_num)
    tasks_per_core_m = (m_num + used_core_num_m - 1) // used_core_num_m

    vec_num = 2
    sub_block_m = block_m // vec_num

    pool_size = k_d * k_h * k_w
    hw = h_dim * w_dim

    split_block_c = block_c if block_c > 0 else 1
    c_num = c_dim // split_block_c
    total_blocks_mc = m_num * c_num
    used_core_num_mc = min(num_physical_cores, total_blocks_mc)
    tasks_per_core_mc = (total_blocks_mc + used_core_num_mc - 1) // used_core_num_mc

    split_w_step = split_w_tile_kw if split_w_tile_kw > 0 else k_w
    multi_w_window = multi_w_window_w_num if multi_w_window_w_num > 0 else 1

    @T.prim_func
    def generic_3d(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((n_batch * in_spatial, c_dim), dtype),
        y_out: T.Tensor((m_out, c_dim), dtype),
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
                        row_base = bx * block_m + vid * sub_block_m
                        for m in T.serial(sub_block_m):
                            out_row = row_base + m

                            n_idx, od, oh, ow = _decompose_spatial(out_row, out_spatial, out_h, out_w)

                            # TODO(tile-level):
                            # - allocate/load UB tiles for one output row on channel span C
                            # - traverse (kd, kh, kw), check boundaries, and accumulate X
                            # - apply avg divisor (divisor_override / pool_size / valid_pool)
                            # - store result to Y[out_row, :]
                            _ = (x_in, y_out, n_idx, od, oh, ow)

    @T.prim_func
    def reduce_d(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((n_batch * in_spatial, c_dim), dtype),
        y_out: T.Tensor((m_out, c_dim), dtype),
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
                        row_base = bx * block_m + vid * sub_block_m
                        for m in T.serial(sub_block_m):
                            out_row = row_base + m

                            n_idx, od, oh, ow = _decompose_spatial(out_row, out_spatial, out_h, out_w)

                            # TODO(tile-level):
                            # - load one (oh, ow) location and reduce only along kD
                            # - apply avg divisor policy and store Y[out_row, :]
                            _ = (x_in, y_out, n_idx, od, oh, ow)

    @T.prim_func
    def split_c(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((n_batch * in_spatial, c_dim), dtype),
        y_out: T.Tensor((m_out, c_dim), dtype),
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
                        row_base = bx * block_m + vid * sub_block_m
                        c_base = bc * split_block_c

                        for m in T.serial(sub_block_m):
                            out_row = row_base + m

                            n_idx, od, oh, ow = _decompose_spatial(out_row, out_spatial, out_h, out_w)

                            # TODO(tile-level):
                            # - process pooling window for channel tile [c_base:c_base+split_block_C)
                            # - apply avg divisor policy and store Y[out_row, c_base:...]
                            _ = (x_in, y_out, c_base, n_idx, od, oh, ow)

    @T.prim_func
    def split_w(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((n_batch * in_spatial, c_dim), dtype),
        y_out: T.Tensor((m_out, c_dim), dtype),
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
                        row_base = bx * block_m + vid * sub_block_m
                        for m in T.serial(sub_block_m):
                            out_row = row_base + m

                            n_idx, od, oh, ow = _decompose_spatial(out_row, out_spatial, out_h, out_w)

                            # TODO(tile-level):
                            # - split kw traversal into kw_base/kw_local by split_w_step
                            # - accumulate pooled value for full channel span C
                            # - apply avg divisor policy and store Y[out_row, :]
                            _ = (x_in, y_out, split_w_step, n_idx, od, oh, ow)

    @T.prim_func
    def multi_w(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((n_batch * in_spatial, c_dim), dtype),
        y_out: T.Tensor((m_out, c_dim), dtype),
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
                        row_base = bx * block_m + vid * sub_block_m
                        for m in T.serial(sub_block_m):
                            out_row = row_base + m

                            n_idx, od, oh, ow = _decompose_spatial(out_row, out_spatial, out_h, out_w)

                            if multi_w_window > 1:
                                if ow % multi_w_window == 0:
                                    for local_w in T.serial(multi_w_window):
                                        if local_w < sub_block_m - m:
                                            if local_w < out_w - ow:
                                                cur_ow = ow + local_w
                                                # TODO(tile-level):
                                                # - compute one output at (od, oh, cur_ow)
                                                # - apply divisor_override/count_include_pad policy
                                                # - store Y[out_row + local_w, :]
                                                _ = (x_in, y_out, n_idx, od, oh, cur_ow)
                                elif m == 0:
                                    prefix_len = multi_w_window - (ow % multi_w_window)
                                    for local_w in T.serial(multi_w_window):
                                        if local_w < prefix_len:
                                            if local_w < sub_block_m - m:
                                                if local_w < out_w - ow:
                                                    cur_ow = ow + local_w
                                                    # TODO(tile-level):
                                                    # - handle unaligned prefix outputs before steady-state multi_w
                                                    # - store Y[out_row + local_w, :]
                                                    _ = (x_in, y_out, n_idx, od, oh, cur_ow)

    split_c_ready = block_c > 0 and c_dim % block_c == 0
    window = PoolSpatialWindow(k_h=k_h, k_w=k_w, s_h=s_h, s_w=s_w, p_h=p_h, p_w=p_w)
    impls = KernelImpls(generic_3d=generic_3d, reduce_d=reduce_d,
                        split_c=split_c, split_w=split_w, multi_w=multi_w)
    return _resolve_kernel_mode(split_mode, split_c_ready, multi_w_window,
                                window, impls)
