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


pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True,
}


@tilelang.jit(out_idx=[2], pass_configs=pass_configs)
def gather_elements_v2(m_size, x_g, i_g, dtype="float32"):
    block_m = 32
    if m_size < 32:
        block_m = 16
    if m_size < 16:
        block_m = 8
    if m_size < 8:
        block_m = 4
    if m_size < 4:
        block_m = 2
    if m_size < 2:
        block_m = 1

    m_num = T.ceildiv(m_size, block_m)
    num_physical_cores = 20
    used_core_num = min(num_physical_cores, m_num)
    tasks_per_core = T.ceildiv(m_num, used_core_num)
    vec_num = 2
    sub_block_m = max(block_m // vec_num, 1)

    @T.prim_func
    def single_row(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((m_size * x_g,), dtype),
        index_in: T.Tensor((m_size * i_g,), "int32"),
        y_out: T.Tensor((m_size * i_g,), dtype),
    ):
        with T.Kernel(used_core_num, is_npu=True) as (cid, vid):
            with T.Scope("V"):
                for local_idx in T.serial(tasks_per_core):
                    bx = cid * tasks_per_core + local_idx
                    if bx < m_num:
                        row_base = bx * block_m + vid * sub_block_m
                        for row in T.serial(sub_block_m):
                            row_idx = row_base + row
                            if row_idx < m_size:
                                x_base = row_idx * x_g
                                y_base = row_idx * i_g
                                # TODO(tile-level):
                                # - use linearized 1D addresses for X/Index/Y
                                # - normalize negative indices in-kernel
                                # - read X[x_base + gather_idx] and write Y[y_base + col]
                                _ = x_in
                                _ = index_in
                                _ = y_out
                                _ = x_base
                                _ = y_base

    return single_row
