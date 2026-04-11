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

import os
import re
import time
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

import torch

from ...utils.datatype import DataTypeValue
from ...utils.var import Var

if TYPE_CHECKING:
    from ...utils.instruction import Instruction


Number = Union[int, float, bool]


def resolve_core_num(device_type: str) -> int:
    lowered = str(device_type).lower()
    if lowered in ("b3", "b4"):
        return 20
    if lowered in ("b1", "b2"):
        return 24
    if lowered == "950":
        return 32
    raise ValueError("Unsupported device_type for simulator: " + lowered)


def resolve_simulator_core_num(core_num: Any, device_type: str) -> int:
    if core_num is None:
        return resolve_core_num(device_type)
    if isinstance(core_num, bool) or not isinstance(core_num, int):
        raise TypeError(
            "globvars.core_num must be None or a positive int, got: "
            + str(type(core_num))
        )
    if core_num <= 0:
        raise ValueError("globvars.core_num must be > 0, got: " + str(core_num))
    return int(core_num)


def resolve_timeout_from_env(default_value: float, env_keys: Sequence[str]) -> float:
    for key in env_keys:
        raw = os.getenv(key)
        if raw is None:
            continue
        value_text = str(raw).strip()
        if value_text == "":
            continue
        try:
            parsed = float(value_text)
        except Exception:
            continue
        if parsed <= 0:
            continue
        return parsed
    return float(default_value)


def linear_view_from_pointer(tensor: torch.Tensor) -> torch.Tensor:
    elem_size = int(tensor.element_size())
    if elem_size <= 0:
        raise ValueError("tensor element size must be positive, got: " + str(elem_size))
    storage_elems: Optional[int] = None
    if hasattr(tensor, "untyped_storage"):
        try:
            storage_elems = int(tensor.untyped_storage().nbytes()) // elem_size
        except Exception:
            storage_elems = None
    if storage_elems is None:
        storage = tensor.storage()
        if hasattr(storage, "nbytes"):
            storage_elems = int(storage.nbytes()) // elem_size
        else:
            storage_elems = int(storage.size())
    offset = int(tensor.storage_offset())
    available = int(storage_elems) - offset
    if available < 0:
        raise MemoryError(
            "tensor storage offset exceeds storage capacity: "
            + "offset="
            + str(offset)
            + ", storage_elems="
            + str(int(storage_elems))
        )
    return tensor.as_strided((available,), (1,), storage_offset=offset)


def dtype_size(dtype: DataTypeValue) -> int:
    try:
        return int(dtype.size)
    except Exception:
        if str(dtype) == "bfloat16_t":
            return 2
        raise


def to_torch_dtype(dtype: DataTypeValue, *, context: str) -> torch.dtype:
    name = str(dtype)
    mapping: Dict[str, torch.dtype] = {
        "half": torch.float16,
        "float": torch.float32,
        "int": torch.int32,
        "bool": torch.bool,
        "int8_t": torch.int8,
        "uint8_t": torch.uint8,
        "int16_t": torch.int16,
        "int32_t": torch.int32,
        "int64_t": torch.int64,
        "float_t": torch.float32,
        "float16_t": torch.float16,
        "bool_t": torch.bool,
        "bfloat16_t": torch.bfloat16,
        "bfloat16": torch.bfloat16,
    }
    if hasattr(torch, "uint16"):
        mapping["uint16_t"] = torch.uint16  # type: ignore[attr-defined]
    if hasattr(torch, "uint32"):
        mapping["uint32_t"] = torch.uint32  # type: ignore[attr-defined]
    else:
        mapping["uint32_t"] = torch.int32
    if hasattr(torch, "uint64"):
        mapping["uint64_t"] = torch.uint64  # type: ignore[attr-defined]
    if hasattr(torch, "float8_e4m3fn"):
        mapping["float8_e4m3_t"] = torch.float8_e4m3fn  # type: ignore[attr-defined]
    if hasattr(torch, "float8_e5m2"):
        mapping["float8_e5m2_t"] = torch.float8_e5m2  # type: ignore[attr-defined]
    if name not in mapping:
        raise ValueError("Unsupported dtype for " + context + " tensor view: " + str(dtype))
    return mapping[name]


def cast_scalar_to_dtype(value: Number, dtype: DataTypeValue, *, context: str) -> Number:
    casted = torch.tensor(value).to(to_torch_dtype(dtype, context=context)).item()
    if not isinstance(casted, (int, float, bool)):
        raise TypeError("Cast result must be int/float/bool, got: " + str(type(casted)))
    return casted


def flag_sync_key(src: str, dst: str, event_id: Any) -> Tuple[str, str, str, str]:
    return ("flag", src, dst, str(event_id))


def event_sync_key(event_info: Dict[str, Any]) -> Tuple[str, str, str, str]:
    src_pipe = str(event_info.get("src_pipe", ""))
    dst_pipe = str(event_info.get("dst_pipe", ""))
    name = str(event_info.get("name", ""))
    return ("event", src_pipe, dst_pipe, name)


def event_to_info(event: Any, pipe_name_resolver: Callable[[Any], str]) -> Dict[str, Any]:
    if isinstance(event, dict):
        name = event.get("name", None)
        src_pipe = pipe_name_resolver(event.get("src_pipe", None))
        dst_pipe = pipe_name_resolver(event.get("dst_pipe", None))
        preset = bool(event.get("preset", False))
    else:
        name = getattr(event, "name", None)
        src_pipe = pipe_name_resolver(getattr(event, "src_pipe", None))
        dst_pipe = pipe_name_resolver(getattr(event, "dst_pipe", None))
        preset = bool(getattr(event, "preset", False))
    if not isinstance(name, str) or name == "":
        raise TypeError("event must have non-empty string name, got: " + str(name))
    if src_pipe == "" or dst_pipe == "":
        raise TypeError("event must have valid src/dst pipes, got: src=" + src_pipe + ", dst=" + dst_pipe)
    return {
        "name": name,
        "src_pipe": src_pipe,
        "dst_pipe": dst_pipe,
        "preset": preset,
    }


def resolve_flag_id(value: Any, label: str, resolve_scalar: Optional[Callable[[Any], Number]] = None) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, Var):
        if not callable(resolve_scalar):
            raise TypeError(label + " requires resolve_scalar callback for Var values")
        resolved = resolve_scalar(value)
        if not isinstance(resolved, (int, float, bool)):
            raise TypeError(label + " must resolve to int/float/bool, got: " + str(type(resolved)))
        return int(resolved)
    raise TypeError(label + " must be int-like, got: " + str(type(value)))


def seed_var_values(instructions: List["Instruction"], var_values: Dict[str, Number]) -> None:
    def _visit(value: Any) -> None:
        if isinstance(value, Var):
            if isinstance(value.value, (int, float, bool)):
                var_values.setdefault(value.name, value.value)
            return
        if isinstance(value, dict):
            for item in value.values():
                _visit(item)
            return
        if isinstance(value, (list, tuple, set)):
            for item in value:
                _visit(item)
            return

    for inst in instructions:
        for value in inst.kwargs.values():
            _visit(value)


def seed_bound_args(bound_args: Optional[Dict[str, Any]], var_values: Dict[str, Number]) -> None:
    if not isinstance(bound_args, dict):
        return
    for key, value in bound_args.items():
        if not isinstance(key, str):
            continue
        if not isinstance(value, Var):
            continue
        if not isinstance(value.value, (int, float, bool)):
            continue
        var_values.setdefault(key, value.value)
        var_values.setdefault(value.name, value.value)


def resolve_shape_dims(
    shape: Any,
    label: str,
    resolve_int: Callable[[Any, str], int],
) -> List[int]:
    if not isinstance(shape, (list, tuple)):
        raise TypeError(label + " shape must be list/tuple, got: " + str(type(shape)))
    out: List[int] = []
    for idx, dim in enumerate(shape):
        out.append(resolve_int(dim, label + " shape[" + str(idx) + "]"))
    return out


def shape_numel(shape: List[int]) -> int:
    total = 1
    for dim in shape:
        if dim < 0:
            raise ValueError("shape dims must be non-negative, got: " + str(shape))
        total *= dim
    return total


def linear_offset(shape: List[int], offset: List[int]) -> int:
    if len(shape) != len(offset):
        raise ValueError(
            "shape and offset dimensions must match, got: "
            + str(len(shape))
            + " vs "
            + str(len(offset))
        )
    if len(shape) == 0:
        return 0
    total = 0
    dim = len(shape)
    for idx in range(dim - 1):
        stride = 1
        for j in range(idx + 1, dim):
            stride *= shape[j]
        total += offset[idx] * stride
    total += offset[-1]
    return total


def wait_for_sync_change(
    states: Sequence[Tuple[Any, int]],
    deadline: float,
    poll_interval_s: float,
) -> bool:
    if len(states) == 0:
        return False
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        timeout = min(float(poll_interval_s), remaining)
        timeout_per_state = timeout / float(len(states))
        if timeout_per_state <= 0:
            return False
        for state, version in states:
            if state.wait_for_change(version, timeout_per_state):
                return True


_MICRO_SCALAR_CAST_PATTERN = re.compile(r"^\([A-Za-z_][A-Za-z0-9_]*\)")


def parse_micro_scalar_text(text: str) -> Number:
    raw = str(text).strip()
    if raw == "":
        raise ValueError("scalar string cannot be empty")
    while True:
        match = _MICRO_SCALAR_CAST_PATTERN.match(raw)
        if match is None:
            break
        raw = raw[match.end() :].lstrip()
    if raw.endswith(("f", "F")):
        raw = raw[:-1]
    if raw == "":
        raise ValueError("scalar text is empty after cast removal")
    if re.fullmatch(r"[+-]?\d+", raw):
        return int(raw)
    return float(raw)
