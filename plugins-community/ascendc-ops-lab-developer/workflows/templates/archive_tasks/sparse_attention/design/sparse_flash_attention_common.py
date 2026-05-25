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

"""Shared config and helpers for sparse_flash_attention block-level and tile-level designs."""

from types import SimpleNamespace

import tilelang


pass_configs = {
    tilelang.PassConfigKey.TL_ASCEND_MEMORY_PLANNING: True,
    tilelang.PassConfigKey.TL_ASCEND_AUTO_SYNC: True,
}


def _kernel_setup(batch, q_seq_len, kv_seq_len, heads, kv_heads, dim, sparse_size):
    """Return common block/tile sizing and scheduling parameters for sparse attention."""
    cfg = SimpleNamespace()
    cfg.group_size = heads // kv_heads
    cfg.block_group = max(16, ((cfg.group_size + 15) // 16) * 16)
    cfg.block_sparse = max(16, ((sparse_size + 15) // 16) * 16)
    cfg.dtype = "float16"
    cfg.accum_dtype = "float"
    cfg.total_bkvh = batch * kv_heads
    cfg.block_num = cfg.total_bkvh * q_seq_len
    cfg.q_shape = [cfg.total_bkvh, q_seq_len, cfg.block_group, dim]
    cfg.kv_shape = [cfg.total_bkvh, kv_seq_len, dim]
    cfg.sparse_index_shape = [cfg.total_bkvh, q_seq_len, sparse_size]
    cfg.output_shape = [cfg.total_bkvh, q_seq_len, cfg.block_group, dim]
    return cfg
