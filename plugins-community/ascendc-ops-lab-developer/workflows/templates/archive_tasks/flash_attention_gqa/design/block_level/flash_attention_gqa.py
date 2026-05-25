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

import sys
from pathlib import Path

import tilelang
import tilelang.language as T

_COMMON_DIR = Path(__file__).resolve().parent.parent
if str(_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_COMMON_DIR))
from flash_attention_gqa_common import (  # noqa: E402
    pass_configs,
    _kernel_setup,
)


@tilelang.jit(out_idx=[3], workspace_idx=[4, 5, 6, 7], pass_configs=pass_configs)
def flash_attention_gqa_fwd(  # noqa: huawei-too-many-arguments
    batch,
    q_seq_len,
    kv_seq_len,
    heads,
    kv_heads,
    dim,
):
    c = _kernel_setup(batch, q_seq_len, kv_seq_len, heads, kv_heads, dim)
    block_q_packed, block_kv_seq, block_bkvh = c.block_q_packed, c.block_kv_seq, c.block_bkvh
    prelaunch, ring_slots, dtype, accum_dtype = c.prelaunch, c.ring_slots, c.dtype, c.accum_dtype
    group_size, packed_q_seq_len = c.group_size, c.packed_q_seq_len
    q_shape, kv_shape, output_shape = c.q_shape, c.kv_shape, c.output_shape
    total_bkvh, q_blocks_per_head = c.total_bkvh, c.q_blocks_per_head
    q_blocks, bkvh_blocks = c.q_blocks, c.bkvh_blocks
    block_num, kv_loops = c.block_num, c.kv_loops

    @T.prim_func
    def main(  # noqa: huawei-too-many-arguments, huawei-deep-nesting
        q: T.Tensor(q_shape, dtype),
        k: T.Tensor(kv_shape, dtype),
        v: T.Tensor(kv_shape, dtype),
        output: T.Tensor(output_shape, dtype),
        workspace_s: T.Tensor([block_num, ring_slots, block_q_packed, block_kv_seq], accum_dtype),
        workspace_p: T.Tensor([block_num, ring_slots, block_q_packed, block_kv_seq], dtype),
        workspace_o: T.Tensor([block_num, ring_slots, block_q_packed, dim], accum_dtype),
        workspace_meta: T.Tensor([block_num, ring_slots, block_q_packed, 2], accum_dtype),
    ):
        with T.Kernel(block_num, is_npu=True) as (cid, vid):
            bkvh_block_id = cid

            _ = (q, k, v, output, workspace_s, workspace_p, workspace_o,
                 workspace_meta, bkvh_block_id, vid)  # noqa: TileLang IR tracing

            # Packed GQA: global_bkvh = batch_id * kv_heads + kv_head_id.
            # Q=[B*N2, group*S_q, D], K/V=[B*N2, S_kv, D], Output=[B*N2, group*S_q, D].
            # Ring pipeline (prelaunch=2): t0: C1(0)/V1(0), t1: C1(1)/V1(1),
            # t2: C1(2)+C2(0)/V1(2)+V2(0), ... tail: C2(...)/V2(...).

            def _process_q_block(bx):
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
                    for t in T.serial(kv_loops + prelaunch):
                        if t < kv_loops:
                            slot_prod = t % ring_slots
                            with T.Scope("C"):
                                T.set_cross_flag("FIX", 0)
                            with T.Scope("V"):
                                T.wait_cross_flag(0)
                                T.set_cross_flag("MTE3", 1)
                        if t >= prelaunch:
                            now_k = t - prelaunch
                            slot_cons = now_k % ring_slots
                            with T.Scope("C"):
                                T.wait_cross_flag(1)
                                T.set_cross_flag("FIX", 2)
                            with T.Scope("V"):
                                T.wait_cross_flag(2)
                    with T.Scope("V"):
                        # TODO(tile-level, V2-epilogue):
                        # - after the final kv tile, normalize and write Output
                        #   at the packed-q location of (global_bkvh, q_block_idx)
                        _ = q_block_idx

            for bx in T.serial(q_blocks):
                _process_q_block(bx)

    return main
