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

"""Shared config and helpers for flash_attention_gqa block-level and tile-level designs."""

from types import SimpleNamespace

import tilelang
import tilelang.language as T


pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True,
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
}


def _kernel_setup(batch, q_seq_len, kv_seq_len, heads, kv_heads, dim):
    """Return common block/tile sizing and scheduling parameters for GQA."""
    cfg = SimpleNamespace()
    cfg.block_q_packed = 64
    cfg.block_kv_seq = 64
    cfg.block_bkvh = 2
    cfg.prelaunch = 2
    cfg.ring_slots = cfg.prelaunch + 1
    cfg.dtype = "float16"
    cfg.accum_dtype = "float"
    cfg.group_size = heads // kv_heads
    cfg.packed_q_seq_len = cfg.group_size * q_seq_len
    cfg.q_shape = [batch * kv_heads, cfg.packed_q_seq_len, dim]
    cfg.kv_shape = [batch * kv_heads, kv_seq_len, dim]
    cfg.output_shape = [batch * kv_heads, cfg.packed_q_seq_len, dim]
    cfg.total_bkvh = batch * kv_heads
    cfg.q_blocks_per_head = cfg.packed_q_seq_len // cfg.block_q_packed
    cfg.q_blocks = cfg.block_bkvh * cfg.q_blocks_per_head
    cfg.bkvh_blocks = T.ceildiv(cfg.total_bkvh, cfg.block_bkvh)
    cfg.block_num = cfg.bkvh_blocks
    cfg.kv_loops = T.ceildiv(kv_seq_len, cfg.block_kv_seq)
    return cfg
