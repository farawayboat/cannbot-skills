<<<<<<< HEAD
=======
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

>>>>>>> 9fba4bf (重构并合并 yangxiaojun0126 的 14 个提交)
import sys
from pathlib import Path

import torch
import torch.nn as nn

_TASK_DIR = Path(__file__).resolve().parent
if str(_TASK_DIR) not in sys.path:
    sys.path.insert(0, str(_TASK_DIR))

from design.tile_level.reshape_matmul_rowwise_quant_int8 import (
    reshape_matmul_rowwise_quant_int8 as tl_reshape_matmul_rowwise_quant_int8,
)


class ModelNew(nn.Module):
    def __init__(self) -> None:
        super().__init__()

<<<<<<< HEAD
    def _build_kernel(self, x: torch.Tensor, h: torch.Tensor):
        m, n = x.shape
        k = h.shape[0]
        assert h.shape == (k, k)
        dtype = str(x.dtype).split(".")[-1]
        return tl_reshape_matmul_rowwise_quant_int8(
            m,
            n,
            k,
            dtype=dtype,
            accum_dtype="float",
        )

=======
>>>>>>> 9fba4bf (重构并合并 yangxiaojun0126 的 14 个提交)
    def forward(self, x: torch.Tensor, h: torch.Tensor):
        assert x.ndim == 2 and h.ndim == 2
        assert x.dtype == h.dtype == torch.bfloat16
        k = h.shape[0]
        assert x.shape[1] % k == 0
        assert h.shape[0] == h.shape[1] == k
        assert x.shape[0] % 128 == 0
        assert x.shape[1] % 256 == 0
        assert k % 256 == 0

        kernel = self._build_kernel(x, h)
        return kernel(x, h)
<<<<<<< HEAD
=======

    def _build_kernel(self, x: torch.Tensor, h: torch.Tensor):
        m, n = x.shape
        k = h.shape[0]
        assert h.shape == (k, k)
        dtype = str(x.dtype).split(".")[-1]
        return tl_reshape_matmul_rowwise_quant_int8(
            m,
            n,
            k,
            dtype=dtype,
            accum_dtype="float",
        )
>>>>>>> 9fba4bf (重构并合并 yangxiaojun0126 的 14 个提交)
