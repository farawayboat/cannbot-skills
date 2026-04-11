# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import Any, Dict, List, Number, Optional, Tensor, Var, torch
from ...shared.runtime_helpers import parse_micro_scalar_text


class RuntimeStateMixin:
    def __init__(self, vec: "Vec") -> None:
        self._vec = vec
        self.reg_values: Dict[str, torch.Tensor] = {}
        self.mask_values: Dict[str, torch.Tensor] = {}
        self._micro_stack: List[Dict[str, Any]] = []
        self._micro_defs: Dict[str, Any] = {}

    def reset(self, micro_defs: Optional[Dict[str, Any]] = None) -> None:
        self.reg_values = {}
        self.mask_values = {}
        self._micro_stack = []
        self._micro_defs = {}
        if isinstance(micro_defs, dict):
            for key, value in micro_defs.items():
                if isinstance(key, str):
                    self._micro_defs[key] = value

    def active_context(self) -> Optional[Dict[str, Any]]:
        if not self._micro_stack:
            return None
        return self._micro_stack[-1]

    def get_bound_var(self, name: str) -> Optional[Number]:
        context = self.active_context()
        if context is None:
            return None
        bound = context.get("var_values", {})
        if not isinstance(bound, dict):
            return None
        if name not in bound:
            return None
        raw = bound[name]
        if not isinstance(raw, (int, float, bool)):
            raise TypeError(
                f"Micro bound Var {name} must resolve to int/float/bool, got: {type(raw)}"
            )
        return raw

    def get_bound_vars(self) -> Dict[str, Number]:
        context = self.active_context()
        if context is None:
            return {}
        bound = context.get("var_values", {})
        if not isinstance(bound, dict):
            return {}
        out: Dict[str, Number] = {}
        for key, value in bound.items():
            if not isinstance(key, str):
                continue
            if not isinstance(value, (int, float, bool)):
                raise TypeError(
                    f"Micro bound Var {key} must resolve to int/float/bool, got: {type(value)}"
                )
            out[key] = value
        return out

    def lookup_tensor_view(self, tensor: Tensor) -> torch.Tensor:
        context = self.active_context()
        if context is not None:
            bound = context.get("tensor_views", {})
            if isinstance(bound, dict):
                view = bound.get(tensor.name)
                if isinstance(view, torch.Tensor):
                    return view
        return self._vec._get_tensor_view(tensor)

    def get_micro_def(self, name: str) -> Any:
        return self._micro_defs.get(name)

    @staticmethod
    def _flat_view(view: torch.Tensor, label: str) -> torch.Tensor:
        if not isinstance(view, torch.Tensor):
            raise TypeError(f"{label} must be torch.Tensor, got: {type(view)}")
        if not view.is_contiguous():
            raise ValueError(f"{label} requires contiguous tensor view in simulator")
        return view.view(-1)

    def _store_runtime_var(self, var: Var, value: Number) -> None:
        if not isinstance(var, Var):
            raise TypeError(f"var must be Var, got: {type(var)}")
        if not isinstance(value, (int, float, bool)):
            raise TypeError(f"value must be int/float/bool, got: {type(value)}")

        context = self.active_context()
        if context is not None:
            bound = context.get("var_values", None)
            if isinstance(bound, dict):
                bound[var.name] = value
        self._vec.var_values[var.name] = value

    def _resolve_linear_offset(
        self,
        shape: Any,
        offset: Any,
        label: str,
    ) -> int:
        if not isinstance(shape, (list, tuple)):
            raise TypeError(f"{label} shape must be list/tuple, got: {type(shape)}")
        if not isinstance(offset, (list, tuple)):
            raise TypeError(f"{label} offset must be list/tuple, got: {type(offset)}")
        if len(shape) != len(offset):
            raise ValueError(
                f"{label} shape/offset dimensions must match, got: {len(shape)} vs {len(offset)}"
            )
        if not shape:
            return 0
        dim = len(shape)
        total = 0
        for idx in range(dim - 1):
            off = self._vec._resolve_int(offset[idx], f"{label} offset[{idx}]")
            stride = 1
            for j in range(idx + 1, dim):
                stride *= self._vec._resolve_int(shape[j], f"{label} shape[{j}]")
            total += off * stride
        total += self._vec._resolve_int(offset[-1], f"{label} offset[{dim - 1}]")
        return total

    def _resolve_micro_scalar(self, value: Any, label: str) -> Number:
        if isinstance(value, Var):
            return self._vec._resolve_scalar(value)
        if isinstance(value, (int, float, bool)):
            return value
        if not isinstance(value, str):
            raise TypeError(f"{label} scalar must be Var/int/float/bool/str, got: {type(value)}")
        text = value.strip()
        if text == "":
            raise ValueError(f"{label} scalar string cannot be empty")
        bound = self.get_bound_var(text)
        if bound is not None:
            return bound
        if text in self._vec.var_values:
            out = self._vec.var_values[text]
            if not isinstance(out, (int, float, bool)):
                raise TypeError(f"{label} scalar {text} has invalid type: {type(out)}")
            return out
        try:
            return parse_micro_scalar_text(text)
        except Exception as exc:
            raise ValueError(f"{label} failed to parse scalar value: {value}") from exc
