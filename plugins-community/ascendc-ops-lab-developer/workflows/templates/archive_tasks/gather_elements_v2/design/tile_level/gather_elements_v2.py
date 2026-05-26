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
from dataclasses import dataclass
from pathlib import Path

import tilelang
import tilelang.language as T

_COMMON_DIR = Path(__file__).resolve().parent.parent
if str(_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_COMMON_DIR))

from gather_elements_v2_common import (  # noqa: E402
    pass_configs,
    _kernel_setup,
)


# NOTE: The two @T.prim_func functions below (last_dim_kernel, indexed_kernel)
# share the same pipeline boilerplate (Kernel setup, UB allocation, gather
# skeleton) except for the RowMap indirection in indexed_kernel.  This is
# intentional: T.lang prim_funcs compile into separate compute graphs and
# *cannot* share DSL code via a Python helper.


@dataclass
class GatherConfig:
    m_size: int
    x_rows: int
    x_g: int
    i_g: int
    x_stride: int
    y_stride: int
    mode: str = "last_dim"
    dtype: str = "float32"


@tilelang.jit(out_idx=[2], pass_configs=pass_configs)
def gather_elements_v2(cfg):
    m_size, x_rows, x_g, i_g, x_stride, y_stride, mode, dtype = (
        cfg.m_size, cfg.x_rows, cfg.x_g, cfg.i_g, cfg.x_stride, cfg.y_stride, cfg.mode, cfg.dtype
    )
    c = _kernel_setup(m_size)
    block_m, m_num, used_core_num = c.block_m, c.m_num, c.used_core_num
    tasks_per_core, sub_block_m = c.tasks_per_core, c.sub_block_m

    @T.prim_func
    def last_dim_kernel(
        x_in: T.Tensor((m_size, x_stride), dtype),
        index_in: T.Tensor((m_size, y_stride), "int32"),
        y_out: T.Tensor((m_size, y_stride), dtype),
    ):
        with T.Kernel(used_core_num, is_npu=True) as (cid, vid):
            x_ub = T.alloc_ub((1, x_stride), dtype)
            index_ub = T.alloc_ub((1, y_stride), "int32")
            out_ub = T.alloc_ub((1, y_stride), dtype)

            def _gather_cols():
                for col in T.serial(i_g):
                    gather_idx = T.cast(index_ub[0, col], "int32")
                    out_ub[0, col] = x_ub[0, gather_idx]

            def _process_rows_for_bx(bx, vid):
                for row in T.serial(sub_block_m):
                    row_idx = bx * block_m + vid * sub_block_m + row
                    if row_idx < m_size:
                        T.copy(x_in[row_idx, :], x_ub)
                        T.copy(index_in[row_idx, :], index_ub)
                        _gather_cols()
                        T.copy(out_ub, y_out[row_idx, :])

            def _process_block(bx, vid):
                if bx < m_num:
                    _process_rows_for_bx(bx, vid)

            with T.Scope("V"):
                for local_idx in T.serial(tasks_per_core):
                    bx = cid * tasks_per_core + local_idx
                    _process_block(bx, vid)

    @T.prim_func
    def indexed_kernel(
        x_in: T.Tensor((x_rows, x_stride), dtype),
        index_in: T.Tensor((m_size, y_stride), "int32"),
        row_map: T.Tensor((m_size,), "int32"),
        y_out: T.Tensor((m_size, y_stride), dtype),
    ):
        with T.Kernel(used_core_num, is_npu=True) as (cid, vid):
            x_ub = T.alloc_ub((1, x_stride), dtype)
            index_ub = T.alloc_ub((1, y_stride), "int32")
            out_ub = T.alloc_ub((1, y_stride), dtype)

            def _gather_cols():
                for col in T.serial(i_g):
                    gather_idx = T.cast(index_ub[0, col], "int32")
                    out_ub[0, col] = x_ub[0, gather_idx]

            def _process_rows_for_bx(bx, vid):
                for row in T.serial(sub_block_m):
                    idx_row = bx * block_m + vid * sub_block_m + row
                    if idx_row < m_size:
                        x_row = T.cast(row_map[idx_row], "int32")
                        T.copy(x_in[x_row, :], x_ub)
                        T.copy(index_in[idx_row, :], index_ub)
                        _gather_cols()
                        T.copy(out_ub, y_out[idx_row, :])

            def _process_block(bx, vid):
                if bx < m_num:
                    _process_rows_for_bx(bx, vid)

            with T.Scope("V"):
                for local_idx in T.serial(tasks_per_core):
                    bx = cid * tasks_per_core + local_idx
                    _process_block(bx, vid)

    if mode == "last_dim":
        return last_dim_kernel
    # transpose mode uses the same indexed kernel logic
    return indexed_kernel
