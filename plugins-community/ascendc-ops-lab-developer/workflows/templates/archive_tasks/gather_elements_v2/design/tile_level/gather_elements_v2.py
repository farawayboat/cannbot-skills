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


# NOTE: The two @T.prim_func functions below (last_dim_kernel, indexed_kernel)
# share the same pipeline boilerplate (Kernel setup, UB allocation, gather
# skeleton) except for the RowMap indirection in indexed_kernel.  This is
# intentional: T.lang prim_funcs compile into separate compute graphs and
# *cannot* share DSL code via a Python helper.


pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True,
}


@tilelang.jit(out_idx=[2], pass_configs=pass_configs)
def gather_elements_v2(  # noqa: huawei-too-many-arguments
    m_size,
    x_rows,
    x_g,
    i_g,
    x_stride,
    y_stride,
    mode="last_dim",
    dtype="float32",
):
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
    def last_dim_kernel(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((m_size, x_stride), dtype),
        index_in: T.Tensor((m_size, y_stride), "int32"),
        y_out: T.Tensor((m_size, y_stride), dtype),
    ):
        with T.Kernel(used_core_num, is_npu=True) as (cid, vid):
            x_ub = T.alloc_ub((1, x_stride), dtype)
            index_ub = T.alloc_ub((1, y_stride), "int32")
            out_ub = T.alloc_ub((1, y_stride), dtype)

            with T.Scope("V"):
                for local_idx in T.serial(tasks_per_core):
                    bx = cid * tasks_per_core + local_idx
                    if bx < m_num:
                        row_base = bx * block_m + vid * sub_block_m
                        for row in T.serial(sub_block_m):
                            row_idx = row_base + row
                            if row_idx < m_size:
                                T.copy(x_in[row_idx, :], x_ub)
                                T.copy(index_in[row_idx, :], index_ub)
                                for col in T.serial(i_g):
                                    gather_idx = T.cast(index_ub[0, col], "int32")
                                    out_ub[0, col] = x_ub[0, gather_idx]
                                T.copy(out_ub, y_out[row_idx, :])

    @T.prim_func
    def indexed_kernel(  # noqa: huawei-deep-nesting
        x_in: T.Tensor((x_rows, x_stride), dtype),
        index_in: T.Tensor((m_size, y_stride), "int32"),
        row_map: T.Tensor((m_size,), "int32"),
        y_out: T.Tensor((m_size, y_stride), dtype),
    ):
        with T.Kernel(used_core_num, is_npu=True) as (cid, vid):
            x_ub = T.alloc_ub((1, x_stride), dtype)
            index_ub = T.alloc_ub((1, y_stride), "int32")
            out_ub = T.alloc_ub((1, y_stride), dtype)

            with T.Scope("V"):
                for local_idx in T.serial(tasks_per_core):
                    bx = cid * tasks_per_core + local_idx
                    if bx < m_num:
                        row_base = bx * block_m + vid * sub_block_m
                        for row in T.serial(sub_block_m):
                            idx_row = row_base + row
                            if idx_row < m_size:
                                x_row = T.cast(row_map[idx_row], "int32")
                                T.copy(x_in[x_row, :], x_ub)
                                T.copy(index_in[idx_row, :], index_ub)
                                for col in T.serial(i_g):
                                    gather_idx = T.cast(index_ub[0, col], "int32")
                                    out_ub[0, col] = x_ub[0, gather_idx]
                                T.copy(out_ub, y_out[idx_row, :])

    if mode == "last_dim":
        return last_dim_kernel
    # transpose mode uses the same indexed kernel logic
    return indexed_kernel
