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

"""Block-level TileLang design for matmul_leakyrelu.

This file keeps only block scheduling, pipeline skeleton, and cross-scope sync.
Fine-grained compute details are intentionally marked as TODO comments and should
be implemented in tile-level design.
"""

import tilelang
import tilelang.language as T

pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True
}


@tilelang.jit(out_idx=[2], workspace_idx=3, pass_configs=pass_configs)
def matmul_leakyrelu(M,  # noqa: huawei-too-many-arguments
                     N,
                     K,
                     dtype="float16",
                     accum_dtype="float",
                     negative_slope=0.01):
    block_M, block_N, block_K, K_L1 = 128, 256, 64, 256
    num_physical_cores = 20
    if M % block_M != 0:
        raise ValueError(f"M={M} must be divisible by block_M={block_M}")
    if N % block_N != 0:
        raise ValueError(f"N={N} must be divisible by block_N={block_N}")
    m_num = M // block_M
    n_num = N // block_N
    total_blocks = m_num * n_num
    if total_blocks <= 0:
        raise ValueError(f"total_blocks must be positive, got {total_blocks}")
    used_core_num = min(num_physical_cores, total_blocks)
    tasks_per_core = (total_blocks + used_core_num - 1) // used_core_num

    @T.prim_func
    def main(  # noqa: huawei-deep-nesting
        A: T.Tensor((M, K), dtype),
        B: T.Tensor((K, N), dtype),
        C: T.Tensor((M, N), dtype),
        workspace: T.Tensor((M, N), dtype),
    ):
        with T.Kernel(used_core_num, is_npu=True) as (cid, vid):
            core_idx = cid

            # Block-level persistent-kernel pipeline:
            #   1) Fixed physical cores iterate over a contiguous task range.
            #   2) For each task, Cube scope produces one tile and Vector scope consumes it.
            for local_idx in T.serial(tasks_per_core):
                task_id = core_idx * tasks_per_core + local_idx
                bx = task_id // n_num
                by = task_id % n_num

                with T.Scope("C"):
                    if task_id < total_blocks:
                        # TODO(tile-level):
                        # - implement block matmul (A @ B) for tile (bx, by)
                        # - hand off matmul tile to vector stage (via workspace/cross-scope sync)
                        # - ensure Cube-side pipeline/synchronization is correct
                        T.set_cross_flag("FIX", 0)

                with T.Scope("V"):
                    if task_id < total_blocks:
                        T.wait_cross_flag(0)

                        # TODO(tile-level):
                        # - wait for Cube-side matmul tile readiness
                        # - implement vector epilogue: leaky_relu(A @ B, negative_slope)
                        # - write final tile result to C
                        _ = negative_slope
                        _ = workspace
                        _ = A
                        _ = B
                        _ = C
                        _ = bx
                        _ = by
                        _ = vid
                        pass

    return main
