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
from tilelang.intrinsics import make_zn_layout


pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True,
}


@tilelang.jit(out_idx=[2], workspace_idx=3, pass_configs=pass_configs)
def matmul_leakyrelu(  # noqa: huawei-too-many-arguments
    M,
    N,
    K,
    dtype="float16",
    accum_dtype="float",
    negative_slope=0.01,
):
    baseM, baseN, baseK, l1Prefetch = 128, 128, 128, 4
    num_physical_cores = 20
    if M % baseM != 0:
        raise ValueError(f"M={M} must be divisible by baseM={baseM}")
    if N % baseN != 0:
        raise ValueError(f"N={N} must be divisible by baseN={baseN}")
    if K % (l1Prefetch * baseK) != 0:
        raise ValueError(f"K={K} must be divisible by l1Prefetch*baseK={l1Prefetch * baseK}")
    m_num = M // baseM
    n_num = N // baseN
    total_blocks = m_num * n_num
    if total_blocks <= 0:
        raise ValueError(f"total_blocks must be positive, got {total_blocks}")
    used_core_num = min(num_physical_cores, total_blocks)
    tasks_per_core = (total_blocks + used_core_num - 1) // used_core_num
    vec_num = 2
    use_float_accum = accum_dtype == "float"
    negative_slope_const = T.float32(negative_slope)

    @T.prim_func
    def main(  # noqa: huawei-deep-nesting, huawei-too-large-function
        A: T.Tensor((M, K), dtype),
        B: T.Tensor((K, N), dtype),
        C: T.Tensor((M, N), "float32"),
        # Persistent-kernel workspace: one tile buffer per physical core.
        workspace: T.Tensor((used_core_num, baseM, baseN), accum_dtype),
    ):
        with T.Kernel(used_core_num, is_npu=True) as (cid, vid):
            core_idx = cid

            A_L1 = T.alloc_L1((baseM, l1Prefetch * baseK), dtype)
            B_L1 = T.alloc_L1((l1Prefetch * baseK, baseN), dtype)
            T.annotate_layout({
                A_L1: make_zn_layout(A_L1),
                B_L1: make_zn_layout(B_L1),
            })
            A_L0 = T.alloc_L0A((baseM, baseK), dtype)
            B_L0 = T.alloc_L0B((baseK, baseN), dtype)
            C_L0 = T.alloc_L0C((baseM, baseN), accum_dtype)

            c_accum_ub = T.alloc_ub((baseM // vec_num, baseN), accum_dtype)
            c_out_ub = T.alloc_ub((baseM // vec_num, baseN), "float32")

            # Fixed physical cores; each core walks a contiguous task range.
            for local_idx in T.serial(tasks_per_core):
                task_id = core_idx * tasks_per_core + local_idx
                mIdx = task_id // n_num
                nIdx = task_id % n_num

                with T.Scope("C"):
                    if task_id < total_blocks:
                        loop_k = K // (l1Prefetch * baseK)
                        for k in T.serial(loop_k):
                            outer = k * l1Prefetch
                            T.copy(A[mIdx * baseM, outer * baseK], A_L1)
                            T.copy(B[outer * baseK, nIdx * baseN], B_L1)
                            for kk in T.serial(l1Prefetch):
                                T.copy(A_L1[0, kk * baseK], A_L0)
                                T.copy(B_L1[kk * baseK, 0], B_L0)
                                T.mma(
                                    A_L0,
                                    B_L0,
                                    C_L0,
                                    init=T.And(k == 0, kk == 0),
                                )

                        T.copy(C_L0, workspace[core_idx, 0, 0])
                        T.set_cross_flag("FIX", 0)

                with T.Scope("V"):
                    if task_id < total_blocks:
                        T.wait_cross_flag(0)
                        T.copy(
                            workspace[core_idx, vid * baseM // vec_num, 0],
                            c_accum_ub,
                        )
                        if use_float_accum:
                            T.copy(c_accum_ub, c_out_ub)
                        else:
                            T.tile.cast(
                                c_out_ub,
                                c_accum_ub,
                                mode="CAST_NONE",
                                count=(baseM // vec_num) * baseN,
                            )
                        T.tile.leaky_relu(c_out_ub, c_out_ub, negative_slope_const)
                        T.copy(c_out_ub, C[mIdx * baseM + vid * baseM // vec_num, nIdx * baseN])

    return main
