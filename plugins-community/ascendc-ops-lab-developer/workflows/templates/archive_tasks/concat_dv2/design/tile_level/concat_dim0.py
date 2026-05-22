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

"""Tile-level TileLang implementation for concat_dv2 limited to concat_dim == 0.

The original Ascend C kernel partitions the flattened output into contiguous
segments and gathers the matching fragments from multiple inputs. In TileLang,
this implementation keeps the same effective dim0 semantics but uses a simpler
row-tiled vector schedule: each input is reshaped to [dim0_i, sameDimSize], and
blocks copy output rows from the matching source tensor with UB staging.
"""

import tilelang
import tilelang.language as T


pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True,
}


def _select_block_m(total_m: int) -> int:
    for candidate in (64, 32, 16, 8, 4, 2):
        if total_m >= candidate:
            return candidate
    return 2


def _kernel_config(total_m):
    """Return (block_m, sub_block_m, block_num) for a given total row count."""
    block_m = _select_block_m(total_m)
    vec_num = 2
    sub_block_m = block_m // vec_num
    block_num = (total_m + block_m - 1) // block_m
    return block_m, sub_block_m, block_num


@tilelang.jit(out_idx=[1], pass_configs=pass_configs)
def concat_dim0_1(m0, n_dim, dtype="float32"):
    total_m = m0
    block_m, sub_block_m, block_num = _kernel_config(total_m)

    @T.prim_func
    def main(  # noqa: huawei-deep-nesting
        x0: T.Tensor((m0, n_dim), dtype),
        y_out: T.Tensor((total_m, n_dim), dtype),
    ):
        with T.Kernel(block_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_m + vid * sub_block_m
            row_ub = T.alloc_ub((1, n_dim), dtype)

            with T.Scope("V"):
                for r in T.serial(sub_block_m):
                    row_idx = row_base + r
                    if row_idx < total_m:
                        T.copy(x0[row_idx, :], row_ub)
                        T.copy(row_ub, y_out[row_idx, :])

    return main


@tilelang.jit(out_idx=[2], pass_configs=pass_configs)
def concat_dim0_2(m0, m1, n_dim, dtype="float32"):
    total_m = m0 + m1
    block_m, sub_block_m, block_num = _kernel_config(total_m)

    @T.prim_func
    def main(  # noqa: huawei-deep-nesting
        x0: T.Tensor((m0, n_dim), dtype),
        x1: T.Tensor((m1, n_dim), dtype),
        y_out: T.Tensor((total_m, n_dim), dtype),
    ):
        with T.Kernel(block_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_m + vid * sub_block_m
            row_ub = T.alloc_ub((1, n_dim), dtype)

            with T.Scope("V"):
                for r in T.serial(sub_block_m):
                    row_idx = row_base + r
                    if row_idx < total_m:
                        if row_idx < m0:
                            T.copy(x0[row_idx, :], row_ub)
                        else:
                            T.copy(x1[row_idx - m0, :], row_ub)
                        T.copy(row_ub, y_out[row_idx, :])

    return main


@tilelang.jit(out_idx=[3], pass_configs=pass_configs)
def concat_dim0_3(m0, m1, m2, n_dim, dtype="float32"):
    total_m = m0 + m1 + m2
    block_m, sub_block_m, block_num = _kernel_config(total_m)
    prefix01 = m0 + m1

    @T.prim_func
    def main(  # noqa: huawei-deep-nesting
        x0: T.Tensor((m0, n_dim), dtype),
        x1: T.Tensor((m1, n_dim), dtype),
        x2: T.Tensor((m2, n_dim), dtype),
        y_out: T.Tensor((total_m, n_dim), dtype),
    ):
        with T.Kernel(block_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_m + vid * sub_block_m
            row_ub = T.alloc_ub((1, n_dim), dtype)

            with T.Scope("V"):
                for r in T.serial(sub_block_m):
                    row_idx = row_base + r
                    if row_idx < total_m:
                        if row_idx < m0:
                            T.copy(x0[row_idx, :], row_ub)
                        elif row_idx < prefix01:
                            T.copy(x1[row_idx - m0, :], row_ub)
                        else:
                            T.copy(x2[row_idx - prefix01, :], row_ub)
                        T.copy(row_ub, y_out[row_idx, :])

    return main


@tilelang.jit(out_idx=[4], pass_configs=pass_configs)
def concat_dim0_4(m0, m1, m2, m3, n_dim, dtype="float32"):  # noqa: huawei-too-many-arguments
    total_m = m0 + m1 + m2 + m3
    block_m, sub_block_m, block_num = _kernel_config(total_m)
    prefix01 = m0 + m1
    prefix012 = m0 + m1 + m2

    @T.prim_func
    def main(  # noqa: huawei-deep-nesting
        x0: T.Tensor((m0, n_dim), dtype),
        x1: T.Tensor((m1, n_dim), dtype),
        x2: T.Tensor((m2, n_dim), dtype),
        x3: T.Tensor((m3, n_dim), dtype),
        y_out: T.Tensor((total_m, n_dim), dtype),
    ):
        with T.Kernel(block_num, is_npu=True) as (cid, vid):
            bx = cid
            row_base = bx * block_m + vid * sub_block_m
            row_ub = T.alloc_ub((1, n_dim), dtype)

            with T.Scope("V"):
                for r in T.serial(sub_block_m):
                    row_idx = row_base + r
                    if row_idx < total_m:
                        if row_idx < m0:
                            T.copy(x0[row_idx, :], row_ub)
                        elif row_idx < prefix01:
                            T.copy(x1[row_idx - m0, :], row_ub)
                        elif row_idx < prefix012:
                            T.copy(x2[row_idx - prefix01, :], row_ub)
                        else:
                            T.copy(x3[row_idx - prefix012, :], row_ub)
                        T.copy(row_ub, y_out[row_idx, :])

    return main
