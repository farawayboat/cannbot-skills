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

"""Block-level TileLang design for RMSNorm.

The scheduling evolves with hidden size:
- `merge_n` for small N: UB can hold multiple full rows, so we process several
  rows together to maximize vector efficiency.
- `single_row` for medium N: a full row still fits in UB, but multiple rows no
  longer fit comfortably, so we reduce to one row at a time.
- `splitd` for very large N: even one full row no longer fits in UB, so the row
  must be split along the hidden dimension and processed in multiple passes.

NOTE: Each @T.prim_func below (merge_n, single_row, splitd) shares the same
pipeline boilerplate (Kernel setup, core_idx, task loop, Scope, row
decomposition).  This is intentional: T.lang prim_funcs compile into separate
compute graphs and *cannot* share DSL code via a Python helper.  The common
structure is listed in full for clarity of each variant's inner logic.
"""

import tilelang
import tilelang.language as T

pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True,
}


@tilelang.jit(out_idx=[2], pass_configs=pass_configs)
def rms_norm(m_size, n_size, eps=1e-5, dtype="float32"):
    block_m = 64
    block_n = 1024
    num_physical_cores = 20
    if m_size % block_m != 0:
        raise ValueError(f"M={m_size} must be divisible by block_M={block_m}")
    m_num = m_size // block_m
    if m_num <= 0:
        raise ValueError(f"m_num must be positive, got {m_num}")
    used_core_num = min(num_physical_cores, m_num)
    tasks_per_core = (m_num + used_core_num - 1) // used_core_num
    vec_num = 2
    sub_block_m = block_m // vec_num

    row_factor = 8
    row_loops = sub_block_m // row_factor
    n_num = (n_size + block_n - 1) // block_n

    @T.prim_func
    def merge_n(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((m_size, n_size), dtype),
        gamma: T.Tensor((n_size,), dtype),
        y_out: T.Tensor((m_size, n_size), dtype),
    ):
        with T.Kernel(used_core_num, is_npu=True) as (cid, vid):
            core_idx = cid

            # Block-level persistent-kernel pipeline:
            #   1) Fixed physical cores iterate over a contiguous row-block range.
            #   2) Each AIV sub-block handles one half-block of rows.
            #   3) For small hidden sizes, UB can hold multiple full rows, so
            #      merge_n processes `row_factor` rows together inside each
            #      sub-block.
            for local_idx in T.serial(tasks_per_core):
                bx = core_idx * tasks_per_core + local_idx

                with T.Scope("V"):
                    if bx < m_num:
                        for r in T.serial(row_loops):
                            row_base = bx * block_m + vid * sub_block_m + r * row_factor

                            # TODO(tile-level):
                            # - load row_factor rows from X[row_base:row_base + row_factor, :]
                            # - load/broadcast Gamma once per core or per task as needed
                            # - compute row-wise sum(x^2), divide by N, add eps, and rsqrt
                            # - broadcast rstd to width N
                            # - apply RMSNorm: out = x * rstd * gamma
                            # - store the normalized rows back to Y
                            _ = (x_in, gamma, y_out, row_base)

    @T.prim_func
    def single_row(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((m_size, n_size), dtype),
        gamma: T.Tensor((n_size,), dtype),
        y_out: T.Tensor((m_size, n_size), dtype),
    ):
        with T.Kernel(used_core_num, is_npu=True) as (cid, vid):
            core_idx = cid

            # Block-level persistent-kernel pipeline:
            #   1) Fixed physical cores iterate over a contiguous row-block range.
            #   2) Each AIV sub-block handles one half-block of rows.
            #   3) As N grows, multiple full rows no longer fit well in UB even
            #      though a single row still fits, so single_row processes one
            #      row at a time inside each sub-block.
            for local_idx in T.serial(tasks_per_core):
                bx = core_idx * tasks_per_core + local_idx

                with T.Scope("V"):
                    if bx < m_num:
                        for row in T.serial(sub_block_m):
                            row_idx = bx * block_m + vid * sub_block_m + row

                            # TODO(tile-level):
                            # - load one row from X[row_idx, :]
                            # - load Gamma
                            # - compute row-wise sum(x^2), divide by N, add eps, and rsqrt
                            # - broadcast inv_rms to width N
                            # - apply RMSNorm: out = x * inv_rms * gamma
                            # - store the normalized row back to Y
                            _ = (x_in, gamma, y_out, row_idx)

    @T.prim_func
    def splitd(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((m_size, n_size), dtype),
        gamma: T.Tensor((n_size,), dtype),
        y_out: T.Tensor((m_size, n_size), dtype),
    ):
        with T.Kernel(used_core_num, is_npu=True) as (cid, vid):
            core_idx = cid

            # Block-level persistent-kernel pipeline for very large hidden sizes:
            #   1) Fixed physical cores iterate over row blocks as usual.
            #   2) Each AIV sub-block handles exactly one row at a time.
            #   3) Here UB capacity becomes the deciding constraint: even a
            #      single full row no longer fits in UB, so the row must be
            #      split along D/hidden and streamed tile by tile.
            #   4) A first pass streams that row over N tiles and accumulates
            #      partial sum(x^2).
            #   5) After rsqrt(mean(x^2) + eps), a second pass streams X/Gamma
            #      again and normalizes.
            for local_idx in T.serial(tasks_per_core):
                bx = core_idx * tasks_per_core + local_idx

                with T.Scope("V"):
                    if bx < m_num:
                        for row in T.serial(sub_block_m):
                            row_idx = bx * block_m + vid * sub_block_m + row

                            # TODO(tile-level):
                            """
                            # - for each N tile:
                            #   - load X[row_idx, n_tile]
                            #   - accumulate sum(x^2) into a scalar for this row
                            # - divide by N, add eps, rsqrt to get inv_rms
                            # - for each N tile again:
                            #   - load X and Gamma tile
                            #   - broadcast inv_rms over the tile width
                            #   - compute y = x * inv_rms * gamma
                            #   - store back to Y
                            # - handle the last N tile by zero-filling / partial copy
                            """
                            _ = (x_in, gamma, y_out, row_idx, n_num)

    _ = eps

    if n_size <= 1024:
        return merge_n
    if n_size > 8192:
        return splitd
    return single_row
