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

# Template for: gather_elements_v2
import torch
import torch.nn as nn

from gather_elements_v2.design.tile_level.gather_elements_v2 import gather_elements_v2 as tl_gather_elements_v2
from gather_elements_v2.model import (
    normalize_dim,
    product_dims,
    validate_gather_inputs,
    compute_gather_padding,
    compute_row_map,
)


TRANSPOSE_MODE_MAX_X_GATHER = 2048
TRANSPOSE_MODE_MAX_IDX_GATHER = 2048


class ModelNew(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self._kernel_cache = {}

    def forward(self, x: torch.Tensor, index: torch.Tensor, dim: int):
        normalized_dim = self._resolve_dim(x, index, dim)
        validate_gather_inputs(x, index, normalized_dim)

        perm = [axis for axis in range(x.ndim) if axis != normalized_dim] + [normalized_dim]
        inverse_perm = [0] * x.ndim
        for new_axis, old_axis in enumerate(perm):
            inverse_perm[old_axis] = new_axis

        x_perm = x.permute(perm).contiguous()
        index_perm = index.permute(perm).contiguous().to(torch.int32)
        index_perm = torch.where(index_perm < 0, index_perm + x_perm.shape[-1], index_perm)

        x_prefix_shape = tuple(int(v) for v in x_perm.shape[:-1])
        idx_prefix_shape = tuple(int(v) for v in index_perm.shape[:-1])
        x_rows = product_dims(x_prefix_shape)
        idx_rows = product_dims(idx_prefix_shape)

        if idx_rows == 0 or x_perm.shape[-1] == 0:
            return x.new_empty(index.shape)

        x_padded, index_padded, x_stride, y_stride, x_gather_dim, idx_gather_dim = \
            compute_gather_padding(x_perm, index_perm, x_rows, idx_rows)

        mode = self._choose_mode(x_prefix_shape, idx_prefix_shape, x_gather_dim, idx_gather_dim)
        kernel = self._build_kernel(
            mode,
            idx_rows,
            x_rows,
            x_gather_dim,
            idx_gather_dim,
            x_stride,
            y_stride,
            x.dtype,
        )

        if mode == "last_dim":
            y_padded = kernel(x_padded, index_padded)
        else:
            row_map = compute_row_map(x_prefix_shape, idx_prefix_shape, index.device)
            y_padded = kernel(x_padded, index_padded, row_map)

        y_flat = y_padded[:, :idx_gather_dim]
        y_perm = y_flat.reshape(index_perm.shape)
        return y_perm.permute(inverse_perm).contiguous()

    def _resolve_dim(self, x: torch.Tensor, index: torch.Tensor, dim: int) -> int:
        if x.ndim != index.ndim:
            raise ValueError(f"Expected x.ndim == index.ndim, got {x.ndim} and {index.ndim}")
        return normalize_dim(dim, x.ndim)

    def _choose_mode(self, x_prefix_shape, idx_prefix_shape, x_gather_dim: int, idx_gather_dim: int) -> str:
        if x_prefix_shape == idx_prefix_shape:
            return "last_dim"

        idx_rows = product_dims(idx_prefix_shape)

        if (idx_rows >= 64
                and x_gather_dim <= TRANSPOSE_MODE_MAX_X_GATHER
                and idx_gather_dim <= TRANSPOSE_MODE_MAX_IDX_GATHER):
            return "transpose"
        return "indexed"

    def _build_kernel(self, *args):
        mode, idx_rows, x_rows, x_gather_dim, idx_gather_dim, x_stride, y_stride, dtype = args
        dtype_name = str(dtype).split(".")[-1]
        cache_key = (mode, idx_rows, x_rows, x_gather_dim, idx_gather_dim, x_stride, y_stride, dtype_name)
        kernel = self._kernel_cache.get(cache_key)
        if kernel is None:
            kernel = tl_gather_elements_v2(
                idx_rows,
                x_rows,
                x_gather_dim,
                idx_gather_dim,
                x_stride,
                y_stride,
                mode=mode,
                dtype=dtype_name,
            )
            self._kernel_cache[cache_key] = kernel
        return kernel

