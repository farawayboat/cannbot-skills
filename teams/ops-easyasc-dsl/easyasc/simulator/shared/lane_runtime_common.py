# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

import torch

from ...utils.Tensor import GMTensor
from ...utils.datatype import DataTypeValue
from ..allcore_sync import AllCoreSyncState
from ..crosscore_sync import CrossCoreSyncState
from .runtime_helpers import (
    linear_offset,
    linear_view_from_pointer,
    resolve_shape_dims,
    shape_numel,
    wait_for_sync_change,
)

if TYPE_CHECKING:
    from ...utils.instruction import Instruction


class LaneRuntimeCommonMixin:
    _pipe_order: List[Any]
    _pipe_next_indices: List[int]

    def _reset_pipe_progress(self) -> None:
        self._pipe_order = list(self._pipe_list())
        self._pipe_next_indices = [0 for _ in self._pipe_order]

    def _pending_pipe_instruction_count(self) -> int:
        total = 0
        for pipe_idx, pipe in enumerate(self._pipe_order):
            next_idx = self._pipe_next_indices[pipe_idx]
            total += len(pipe.instructions) - next_idx
        return total

    def _blocked_pipe_heads(self) -> List[str]:
        blocked: List[str] = []
        for pipe_idx, pipe in enumerate(self._pipe_order):
            idx = self._pipe_next_indices[pipe_idx]
            if idx >= len(pipe.instructions):
                continue
            inst = pipe.instructions[idx]
            blocked.append(str(pipe.pipe_name) + ":" + str(inst.opname))
        return blocked

    def _wait_for_sync_change(
        self,
        deadline: float,
        include_crosscore: bool = True,
        include_allcore: bool = True,
    ) -> bool:
        states: List[Tuple[Any, int]] = []
        if include_crosscore and isinstance(self._crosscore_sync, CrossCoreSyncState):
            states.append((self._crosscore_sync, self._crosscore_sync.version()))
        if include_allcore and isinstance(self._allcore_sync, AllCoreSyncState):
            states.append((self._allcore_sync, self._allcore_sync.version()))
        return wait_for_sync_change(states, deadline, self._crosscore_wait_poll_s)

    def _handle_create_gm_tensor_common(self, inst: "Instruction") -> None:
        val = inst.kwargs.get("val")
        if not isinstance(val, GMTensor):
            raise TypeError("create_gm_tensor requires GMTensor value, got: " + str(type(val)))
        data = val.data
        if data is None:
            self.gm_views[val.name] = None
            return
        if not isinstance(data, torch.Tensor):
            raise TypeError(
                "create_gm_tensor data must be torch.Tensor or None, got: " + str(type(data))
            )
        flat = data.contiguous().view(-1)
        self.gm_views[val.name] = flat
        val.data = flat

    def _handle_split_workspace_common(self, inst: "Instruction") -> None:
        dtype = inst.kwargs.get("dtype")
        name = inst.kwargs.get("name")
        numel = inst.kwargs.get("numel")
        val = inst.kwargs.get("val")
        if not isinstance(dtype, DataTypeValue):
            raise TypeError("split_workspace requires DataTypeValue dtype, got: " + str(type(dtype)))
        if not isinstance(name, str) or name == "":
            raise TypeError("split_workspace requires non-empty str name, got: " + str(type(name)))
        if not isinstance(val, GMTensor):
            raise TypeError("split_workspace requires GMTensor val, got: " + str(type(val)))
        if not isinstance(val.shape, (list, tuple)):
            raise ValueError(
                "split_workspace requires GMTensor shape as list/tuple in simulator, got: "
                + str(getattr(val, "shape", None))
            )
        shape_dims = resolve_shape_dims(
            getattr(val, "shape", None),
            "split_workspace",
            self._resolve_int,
        )
        if len(shape_dims) == 0:
            raise ValueError("split_workspace requires at least 1 shape dimension in simulator")
        for dim in shape_dims:
            if dim < 0:
                raise ValueError("split_workspace shape must be non-negative, got: " + str(shape_dims))
        expected_numel = shape_numel(shape_dims)
        resolved_numel = self._resolve_int(numel, "split_workspace numel")
        if resolved_numel != expected_numel:
            raise ValueError(
                "split_workspace numel does not match shape product in simulator: "
                + "numel="
                + str(resolved_numel)
                + ", shape_numel="
                + str(expected_numel)
            )

        gm_name = val.name
        dtype_name = str(dtype)
        shape_spec = tuple(shape_dims)
        with self._workspace_lock:
            view = self._workspace_views.get(gm_name)
            if view is None:
                torch_dtype = self._to_torch_dtype(dtype)
                if str(torch_dtype).startswith("torch.float8_"):
                    raw = torch.zeros((expected_numel,), dtype=torch.uint8)
                    view = raw.view(torch_dtype)
                else:
                    view = torch.zeros((expected_numel,), dtype=torch_dtype)
                self._workspace_views[gm_name] = view
                self._workspace_specs[gm_name] = (dtype_name, shape_spec)
            else:
                spec = self._workspace_specs.get(gm_name)
                if spec is not None:
                    old_dtype, old_shape = spec
                    if old_dtype != dtype_name:
                        raise TypeError(
                            "split_workspace dtype mismatch for existing workspace tensor "
                            + gm_name
                            + ": old="
                            + str(old_dtype)
                            + ", new="
                            + str(dtype_name)
                        )
                    if old_shape != shape_spec:
                        raise ValueError(
                            "split_workspace shape mismatch for existing workspace tensor "
                            + gm_name
                            + ": old="
                            + str(old_shape)
                            + ", new="
                            + str(shape_spec)
                        )
                if int(view.numel()) != expected_numel:
                    raise ValueError(
                        "split_workspace runtime numel mismatch for existing workspace tensor "
                        + gm_name
                        + ": old_numel="
                        + str(int(view.numel()))
                        + ", new_numel="
                        + str(expected_numel)
                    )

        self.gm_views[gm_name] = view
        self.gm_views[name] = view
        val.data = view

    def _handle_slice_gm_tensor_common(self, inst: "Instruction") -> None:
        src = inst.kwargs.get("src")
        out = inst.kwargs.get("out")
        offset = inst.kwargs.get("offset")
        span = inst.kwargs.get("span")
        step = inst.kwargs.get("step")
        if not isinstance(src, GMTensor):
            raise TypeError("slice_gm_tensor requires GMTensor src, got: " + str(type(src)))
        if not isinstance(out, GMTensor):
            raise TypeError("slice_gm_tensor requires GMTensor out, got: " + str(type(out)))
        if not isinstance(offset, (list, tuple)) or not isinstance(span, (list, tuple)):
            raise TypeError("slice_gm_tensor requires list/tuple offset/span")
        src_view = self._get_gm_view(src)
        src_linear = linear_view_from_pointer(src_view)
        shape_vals = resolve_shape_dims(
            getattr(src, "shape", None),
            "slice_gm_tensor",
            self._resolve_int,
        )
        dims = len(shape_vals)
        if len(offset) != dims or len(span) != dims:
            raise ValueError(
                "slice_gm_tensor shape/offset/span dimensions must match, got: "
                + "shape="
                + str(dims)
                + ", offset="
                + str(len(offset))
                + ", span="
                + str(len(span))
            )
        if step is not None and (not isinstance(step, (list, tuple)) or len(step) != dims):
            raise ValueError(
                "slice_gm_tensor step dimensions must match shape, got: "
                + "shape="
                + str(dims)
                + ", step="
                + str(None if step is None else len(step))
            )
        offset_vals: List[int] = []
        span_vals: List[int] = []
        for dim_idx in range(dims):
            off = self._resolve_int(offset[dim_idx], "slice_gm_tensor offset[" + str(dim_idx) + "]")
            sp = self._resolve_int(span[dim_idx], "slice_gm_tensor span[" + str(dim_idx) + "]")
            st = 1
            if isinstance(step, (list, tuple)):
                st = self._resolve_int(step[dim_idx], "slice_gm_tensor step[" + str(dim_idx) + "]")
            if st != 1:
                raise ValueError(
                    "slice_gm_tensor only supports step=1 in simulator, got: "
                    + "step["
                    + str(dim_idx)
                    + "]="
                    + str(st)
                )
            if off < 0 or sp < 0:
                raise ValueError(
                    "slice_gm_tensor offset/span must be non-negative, got: "
                    + "offset="
                    + str(off)
                    + ", span="
                    + str(sp)
                )
            dim_size = shape_vals[dim_idx]
            if off + sp > dim_size:
                raise ValueError(
                    "slice_gm_tensor span exceeds source shape after offset: "
                    + "dim="
                    + str(dim_idx)
                    + ", offset="
                    + str(off)
                    + ", span="
                    + str(sp)
                    + ", shape="
                    + str(dim_size)
                )
            offset_vals.append(off)
            span_vals.append(sp)

        start_offset = linear_offset(shape_vals, offset_vals)
        if start_offset < 0 or start_offset > int(src_linear.numel()):
            raise MemoryError(
                "slice_gm_tensor linear offset out of range: "
                + "offset="
                + str(start_offset)
                + ", numel="
                + str(int(src_linear.numel()))
            )
        if shape_numel(span_vals) > 0:
            max_offsets = [offset_vals[i] + span_vals[i] - 1 for i in range(dims)]
            max_index = linear_offset(shape_vals, max_offsets)
            if max_index >= int(src_linear.numel()):
                raise MemoryError(
                    "slice_gm_tensor source pointer region is too small: "
                    + "required_max_index="
                    + str(max_index)
                    + ", numel="
                    + str(int(src_linear.numel()))
                )
        self.gm_views[out.name] = src_linear[start_offset:]

    def _handle_reshape_gm_tensor_common(self, inst: "Instruction") -> None:
        src = inst.kwargs.get("src")
        out = inst.kwargs.get("out")
        if not isinstance(src, GMTensor):
            raise TypeError("reshape_gm_tensor requires GMTensor src, got: " + str(type(src)))
        if not isinstance(out, GMTensor):
            raise TypeError("reshape_gm_tensor requires GMTensor out, got: " + str(type(out)))
        src_view = self._get_gm_view(src)
        src_linear = linear_view_from_pointer(src_view)
        src_shape = resolve_shape_dims(getattr(src, "shape", None), "reshape_gm_tensor", self._resolve_int)
        dst_shape = resolve_shape_dims(getattr(out, "shape", None), "reshape_gm_tensor", self._resolve_int)
        if shape_numel(src_shape) != shape_numel(dst_shape):
            raise ValueError(
                "reshape_gm_tensor requires same numel in simulator: "
                + "src_shape="
                + str(src_shape)
                + ", dst_shape="
                + str(dst_shape)
            )
        self.gm_views[out.name] = src_linear
