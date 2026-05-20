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
from pathlib import Path

import torch
import torch.nn as nn

_TASK_DIR = Path(__file__).resolve().parent
if str(_TASK_DIR) not in sys.path:
    sys.path.insert(0, str(_TASK_DIR))

from design.tile_level.flash_attention import (
    flash_attention_fwd as tl_flash_attention_fwd,
)


class ModelNew(nn.Module):
    def __init__(self) -> None:
        super().__init__()

    def forward(self, q: torch.Tensor, k: torch.Tensor, v: torch.Tensor):
        if q.ndim != 4 or k.ndim != 4 or v.ndim != 4:
            raise ValueError(f"Expected 4D inputs, got q:{q.ndim}D k:{k.ndim}D v:{v.ndim}D")
        if q.shape != k.shape or k.shape != v.shape:
            raise ValueError(f"Shape mismatch: q{q.shape} k{k.shape} v{v.shape}")
        if q.dtype != torch.float16 or k.dtype != torch.float16 or v.dtype != torch.float16:
            raise ValueError(f"Expected float16, got q:{q.dtype} k:{k.dtype} v:{v.dtype}")

        kernel = self._build_kernel(q)
        return kernel(q, k, v)

    def _build_kernel(self, q: torch.Tensor):
        batch, heads, seq_len, dim = q.shape
        return tl_flash_attention_fwd(
            batch,
            seq_len,
            heads,
            dim,
        )
