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

"""Block-level TileLang design for flash_attention_gqa.

This is the block-level decomposition reverse engineered from the existing
tile-level implementation. It keeps the same launch topology, packed-GQA data
layout, ring-buffer protocol, and stage boundaries, while intentionally leaving
the fine-grained math to the tile-level implementation.
"""

import tilelang
import tilelang.language as T


pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True,
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
}


@tilelang.jit(out_idx=[3], workspace_idx=[4, 5, 6, 7], pass_configs=pass_configs)
def flash_attention_gqa_fwd(  # noqa: huawei-too-many-arguments
    batch,
    q_seq_len,
    kv_seq_len,
    heads,
    kv_heads,
    dim,
):
    block_q_packed = 64
    block_kv_seq = 64
    block_bkvh = 2
    prelaunch = 2
    ring_slots = prelaunch + 1

    dtype = "float16"
    accum_dtype = "float"

    group_size = heads // kv_heads
    packed_q_seq_len = group_size * q_seq_len

    q_shape = [batch * kv_heads, packed_q_seq_len, dim]
    kv_shape = [batch * kv_heads, kv_seq_len, dim]
    output_shape = [batch * kv_heads, packed_q_seq_len, dim]

    total_bkvh = batch * kv_heads
    q_blocks_per_head = packed_q_seq_len // block_q_packed
    q_blocks = block_bkvh * q_blocks_per_head
    bkvh_blocks = T.ceildiv(total_bkvh, block_bkvh)
    block_num = bkvh_blocks
    kv_loops = T.ceildiv(kv_seq_len, block_kv_seq)

    @T.prim_func
    def main(  # noqa: huawei-too-many-arguments
        Q: T.Tensor(q_shape, dtype),
        K: T.Tensor(kv_shape, dtype),
        V: T.Tensor(kv_shape, dtype),
        Output: T.Tensor(output_shape, dtype),
        workspace_s: T.Tensor([block_num, ring_slots, block_q_packed, block_kv_seq], accum_dtype),
        workspace_p: T.Tensor([block_num, ring_slots, block_q_packed, block_kv_seq], dtype),
        workspace_o: T.Tensor([block_num, ring_slots, block_q_packed, dim], accum_dtype),
        workspace_meta: T.Tensor([block_num, ring_slots, block_q_packed, 2], accum_dtype),
    ):
        with T.Kernel(block_num, is_npu=True) as (cid, vid):
            bkvh_block_id = cid

            _ = (Q, K, V, Output, workspace_s, workspace_p, workspace_o, workspace_meta)
            _ = (bkvh_block_id, vid)

            # Packed GQA: global_bkvh = batch_id * kv_heads + kv_head_id.
            # Tensors: Q=[B*N2, group*S_q, D], K/V=[B*N2, S_kv, D],
            # Output=[B*N2, group*S_q, D]. Each block owns block_bkvh packed rows;
            # bx→bkvh_i=bx//q_per_head, q_block=bx%q_per_head,
            # global_bkvh=block_id*block_bkvh+bkvh_i.
            # Ring pipeline (prelaunch=2): t0: C1(0)/V1(0), t1: C1(1)/V1(1),
            # t2: C1(2)+C2(0)/V1(2)+V2(0), ... tail: C2(...)/V2(...).
            for bx in T.serial(q_blocks):
                bkvh_i = bx // q_blocks_per_head
                q_block_idx = bx % q_blocks_per_head
                global_bkvh = bkvh_block_id * block_bkvh + bkvh_i

                if global_bkvh < total_bkvh:
                    with T.Scope("C"):
                        # TODO(tile-level, C0):
                        # - preload the packed Q tile for (global_bkvh, q_block_idx)
                        # - keep it resident across the whole C1/C2 pipeline
                        pass

                    with T.Scope("V"):
                        # TODO(tile-level, V0):
                        # - initialize the running output accumulator, running max,
                        #   and running sumexp for this vid-owned half tile
                        pass

                    # Vector side works on half of the q rows per `vid`.
                    # Half-tile row range: vid*block_q//2 : vid*block_q//2+block_q//2
                    for t in T.serial(kv_loops + prelaunch):
                        if t < kv_loops:
                            slot_prod = t % ring_slots

                            with T.Scope("C"):
                                # TODO(tile-level, C1):
                                # - load K tile for kv step t, compute S=Q@K^T
                                # - store S into workspace_s[cid, slot_prod, ...]
                                # - signal C1(t) ready for V1(t)
                                T.set_cross_flag("FIX", 0)

                            with T.Scope("V"):
                                # TODO(tile-level, V1):
                                # - wait until C1(t) has produced workspace_s[cid, slot_prod, ...]
                                # - load this vid-owned half tile
                                # - apply scale + online softmax update
                                # - store probabilities into workspace_p
                                # - store alpha / local sumexp into workspace_meta
                                # - signal V1(t) ready for C2(t)
                                T.wait_cross_flag(0)
                                T.set_cross_flag("MTE3", 1)

                        if t >= prelaunch:
                            now_k = t - prelaunch
                            slot_cons = now_k % ring_slots

                            with T.Scope("C"):
                                # TODO(tile-level, C2):
                                # - wait until V1(now_k) has produced workspace_p[cid, slot_cons, ...]
                                # - load V tile for kv step now_k
                                # - (计算O_tmp = P @ V)compute O_tmp = P @ V
                                # - store O_tmp into workspace_o[cid, slot_cons, ...]
                                # - signal C2(now_k) ready for V2(now_k)
                                T.wait_cross_flag(1)
                                T.set_cross_flag("FIX", 2)

                            with T.Scope("V"):
                                # TODO(tile-level, V2):
                                # - wait until C2(now_k) has produced workspace_o[cid, slot_cons, ...]
                                # - read alpha / local sumexp from workspace_meta
                                # - rescale running accumulator and merge O_tmp
                                # - update running output/sumexp state for this half tile
                                T.wait_cross_flag(2)

                    with T.Scope("V"):
                        # TODO(tile-level, V2-epilogue):
                        # - after the final kv tile, normalize and write Output
                        #   at the packed-q location of (global_bkvh, q_block_idx)
                        _ = q_block_idx

    return main
