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

"""Tile-level TileLang design for Key-Value Sort.

Expresses the detailed algorithmic logic of each tiling mode using TileLang
primitives. The key insight is that AscendC hardware Sort only supports float32
descending order, so we negate keys before sorting and negate back afterward
to achieve ascending int32 sort.

Three modes:
- fullload:    Single UB pass — load all, sort, write.
- singlecore:  Same sort logic, but separated for pipeline clarity.
- multicore:   Block-sort per core → intra-core merge → cross-core merge tree.
"""

import tilelang
import tilelang.language as T

pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True,
}

SORT_ALIGN = 32
MIN_FP32 = T.float32(-3.4e38)


@tilelang.jit(out_idx=[2, 3], pass_configs=pass_configs)
def kv_sort(total_length, dtype="int32"):
    NUM_CORES = 20
    UB_SORT_CAPACITY = 2048
    MULTI_CORE_PER_LOOP = 512
    ONE_LOOP_MAX = 256
    MAX_MRGSORT_LIST = 4

    sort_num = T.ceildiv(total_length, SORT_ALIGN) * SORT_ALIGN

    @T.prim_func
    def fullload(
        Keys: T.Tensor((total_length,), dtype),
        Values: T.Tensor((total_length,), dtype),
        SortedKeys: T.Tensor((total_length,), dtype),
        SortedValues: T.Tensor((total_length,), dtype),
    ):
        with T.Kernel(1, is_npu=True) as (cid, vid):
            # UB allocations: key-value pair buffers in sort format
            keys_ub = T.alloc_ub((sort_num,), "int32")
            values_ub = T.alloc_ub((sort_num,), "int32")
            keys_fp32_ub = T.alloc_ub((sort_num,), "float32")
            sorted_kv_ub = T.alloc_ub((sort_num * 2,), "float32")  # sort format: interleaved k,v
            out_keys_ub = T.alloc_ub((sort_num,), "float32")
            out_vals_ub = T.alloc_ub((sort_num,), "uint32")
            temp_ub = T.alloc_ub((sort_num * 2,), "float32")

            with T.Scope("V"):
                # Step 1: CopyIn — load keys and values from GM to UB
                T.copy(Keys[0:total_length], keys_ub[0:total_length])
                T.copy(Values[0:total_length], values_ub[0:total_length])

                # Step 2: Cast int32 → float32 (Sort instruction requires float)
                T.tile.cast(keys_fp32_ub, keys_ub, mode="CAST_ROUND", count=sort_num)

                # Step 3: Negate keys (Sort is descending; negating gives ascending)
                T.tile.mul(keys_fp32_ub, keys_fp32_ub, T.float32(-1.0))

                # Step 4: Pad tail elements (not aligned to 32) with MIN_FP32
                # so they sink to the end of descending sort and don't interfere
                # (conceptual — actual mask-based Duplicate in AscendC)

                # Step 5: Concat — rearrange into Sort instruction's input layout
                # (groups of 32 elements packed for hardware Sort unit)
                T.tile.concat(concat_ub, keys_fp32_ub, temp_ub, sort_num // SORT_ALIGN)

                # Step 6: Hardware Sort — key-value descending sort
                # Sort<float, true>(sorted_kv_ub, concat_ub, values_ub, temp_ub, sort_num // 32)
                # This sorts keys (as float32) in descending order,
                # carrying values (reinterpreted as uint32) along.

                # Step 7: Extract — separate sorted keys and values from sort format
                T.tile.extract(out_keys_ub, out_vals_ub, sorted_kv_ub, sort_num // 32)

                # Step 8: Negate keys back to restore original values
                T.tile.mul(out_keys_ub, out_keys_ub, T.float32(-1.0))

                # Step 9: Cast float32 → int32
                T.tile.cast(out_keys_int_ub, out_keys_ub, mode="CAST_ROUND", count=sort_num)

                # Step 10: CopyOut — write sorted results to GM
                T.copy(out_keys_int_ub[0:total_length], SortedKeys[0:total_length])
                T.copy(out_vals_ub[0:total_length], SortedValues[0:total_length])

                _ = sorted_kv_ub
                _ = out_vals_ub
                _ = temp_ub
                _ = SortedKeys
                _ = SortedValues

    @T.prim_func
    def singlecore(
        Keys: T.Tensor((total_length,), dtype),
        Values: T.Tensor((total_length,), dtype),
        SortedKeys: T.Tensor((total_length,), dtype),
        SortedValues: T.Tensor((total_length,), dtype),
    ):
        """Identical sort logic to fullload.
        Separated because the AscendC implementation uses different output routing
        (workspace vs direct GM) to interface with downstream phases.
        """
        with T.Kernel(1, is_npu=True) as (cid, vid):
            keys_ub = T.alloc_ub((sort_num,), "int32")
            values_ub = T.alloc_ub((sort_num,), "int32")
            keys_fp32_ub = T.alloc_ub((sort_num,), "float32")
            temp_ub = T.alloc_ub((sort_num * 2,), "float32")

            with T.Scope("V"):
                T.copy(Keys[0:total_length], keys_ub[0:total_length])
                T.copy(Values[0:total_length], values_ub[0:total_length])

                T.tile.cast(keys_fp32_ub, keys_ub, mode="CAST_ROUND", count=sort_num)
                T.tile.mul(keys_fp32_ub, keys_fp32_ub, T.float32(-1.0))

                # Pad + Concat + Sort + Extract + Negate + Cast + CopyOut
                # (same as fullload)
                _ = temp_ub
                _ = SortedKeys
                _ = SortedValues

    need_cores = T.min(NUM_CORES, T.ceildiv(total_length, MULTI_CORE_PER_LOOP))
    per_core_elements = T.ceildiv(total_length, need_cores)
    loop_elements = T.min(MULTI_CORE_PER_LOOP, per_core_elements)

    @T.prim_func
    def multicore(
        Keys: T.Tensor((total_length,), dtype),
        Values: T.Tensor((total_length,), dtype),
        SortedKeys: T.Tensor((total_length,), dtype),
        SortedValues: T.Tensor((total_length,), dtype),
    ):
        with T.Kernel(need_cores, is_npu=True) as (cid, vid):
            # Per-core UB: holds one sort block (loop_elements key-value pairs)
            blk_keys_ub = T.alloc_ub((loop_elements,), "int32")
            blk_vals_ub = T.alloc_ub((loop_elements,), "int32")
            blk_fp32_ub = T.alloc_ub((loop_elements,), "float32")
            sort_temp_ub = T.alloc_ub((loop_elements * 2,), "float32")
            sorted_block_ub = T.alloc_ub((loop_elements * 2,), "float32")  # sort format

            # Merge buffers for MrgSort (up to 4 input lists)
            mrg_in_ub = T.alloc_ub((MAX_MRGSORT_LIST, ONE_LOOP_MAX * 2), "float32")
            mrg_out_ub = T.alloc_ub((ONE_LOOP_MAX * MAX_MRGSORT_LIST * 2,), "float32")

            with T.Scope("V"):
                core_start = cid * per_core_elements
                core_end = T.min(core_start + per_core_elements, total_length)
                core_len = core_end - core_start
                num_loops = T.ceildiv(core_len, loop_elements)

                # ============================================================
                # PHASE 1: VBS — each core sorts its local blocks
                # ============================================================
                for loop in T.serial(num_loops):
                    block_start = core_start + loop * loop_elements
                    block_end = T.min(block_start + loop_elements, core_end)
                    block_len = block_end - block_start
                    sn = T.ceildiv(block_len, SORT_ALIGN) * SORT_ALIGN

                    # Load one block of keys + values into UB
                    T.copy(Keys[block_start:block_end], blk_keys_ub[0:block_len])
                    T.copy(Values[block_start:block_end], blk_vals_ub[0:block_len])

                    # int32 → float32, negate
                    T.tile.cast(blk_fp32_ub, blk_keys_ub, mode="CAST_ROUND", count=sn)
                    T.tile.mul(blk_fp32_ub, blk_fp32_ub, T.float32(-1.0))

                    # Pad tail with MIN_FP32
                    # Concat → Sort<float,true> → result in sorted_block_ub (sort format)
                    # Write sorted block to workspace GM (ping buffer)
                    # workspace[cid * GetSortLen(per_core_elements) + GetSortLen(loop * loop_elements)]

                    _ = sort_temp_ub
                    _ = sorted_block_ub
                    _ = sn
                """
                # Intra-core merge: merge num_loops sorted blocks into one segment
                # Using MrgSort hardware instruction (≤4-way merge per round)
                # Workspace ping-pong between two GM buffers
                # listNum = num_loops
                # while listNum > 1:
                #     merge groups of min(4, listNum) lists
                #     swap ping/pong workspace
                #     listNum = ceil(listNum / 4)
                """
                _ = mrg_in_ub
                _ = mrg_out_ub

                # SyncAll — all cores have one sorted segment in workspace

                # ============================================================
                # PHASE 2: VMS — cross-core merge tree
                # ============================================================
                """
                # Now need_cores sorted segments exist in workspace.
                # Each round: ceil(listNum/4) cores each merge 4 segments.
                # Active cores decrease by 4x per round.
                # SyncAll between rounds.
                # Continues until listNum ≤ 4.
                #
                # listNum = need_cores
                # while listNum > 4:
                #     activeCores = ceil(listNum / 4)
                #     if cid < activeCores:
                #         merge 4 segments from workspace[srcWs] → workspace[dstWs]
                #     swap srcWs/dstWs
                #     listNum = activeCores
                #     SyncAll

                # ============================================================
                # PHASE 3: SortOut — final merge on core 0
                # ============================================================
                # Core 0 merges remaining ≤4 segments:
                #   for each MrgSort output chunk:
                #     CopyIn from workspace
                #     MrgSort ≤4-way
                #     Extract: separate key (float32) and value (uint32)
                #     Negate keys, Cast float32 → int32
                #     CopyOut to SortedKeys and SortedValues GM
                """
                _ = SortedKeys
                _ = SortedValues

    if total_length <= UB_SORT_CAPACITY:
        return fullload
    if total_length <= UB_SORT_CAPACITY * 2:
        return singlecore
    return multicore
