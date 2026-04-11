# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

import logging
import math
import re
import threading
import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple, Union

import torch

from ..utils.Tensor import DBuff, GMTensor, QBuff, TBuff, Tensor
from ..utils.datatype import DataTypeValue, Datatype
from ..utils.positions import Position
from ..utils.pipe import Pipe, PipeType
from ..utils.var import Expr, Var, VarList, VarRef
from .. import globvars
from ._core_utils import validate_core_idx
from .allcore_sync import AllCoreSyncState
from .crosscore_sync import CrossCoreSyncState
from .l0c_to_ub_state import L0CToUBState
from .micro import VecMicroRuntime
from .pipe import MTE2Pipe, MTE3Pipe, SimInstruction, VPipe
from .shared.lane_runtime_common import LaneRuntimeCommonMixin
from .shared.layout_helpers import align16
from .shared.runtime_helpers import (
    cast_scalar_to_dtype,
    dtype_size,
    event_sync_key,
    event_to_info,
    flag_sync_key,
    linear_offset,
    linear_view_from_pointer,
    resolve_flag_id,
    resolve_shape_dims,
    resolve_timeout_from_env,
    seed_bound_args,
    seed_var_values,
    shape_numel,
    to_torch_dtype,
)

if TYPE_CHECKING:
    from ..utils.instruction import Instruction
    from .trace import TraceRecorder


Number = Union[int, float, bool]
_SIM_LOGGER = logging.getLogger("easyasc.simulator.vec")
if not _SIM_LOGGER.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _SIM_LOGGER.addHandler(_handler)
_SIM_LOGGER.setLevel(logging.INFO)
_SIM_LOGGER.propagate = False


def _buffer_slot_count(buf: Union[DBuff, TBuff, QBuff]) -> int:
    if isinstance(buf, DBuff):
        return 2
    if isinstance(buf, TBuff):
        return 3
    if isinstance(buf, QBuff):
        return 4
    raise TypeError(f"unsupported buffer type: {type(buf)}")


class _BreakSignal(Exception):
    pass


class _ContinueSignal(Exception):
    pass


class Vec(LaneRuntimeCommonMixin):
    def __init__(
        self,
        core_idx: int,
        core_num: int,
        sub_block_idx: int,
        l1: torch.Tensor,
        ub: torch.Tensor,
        workspace_views: Optional[Dict[str, torch.Tensor]] = None,
        workspace_specs: Optional[Dict[str, Tuple[str, Tuple[int, ...]]]] = None,
        workspace_lock: Optional[Any] = None,
        atomic_lock: Optional[Any] = None,
        crosscore_sync: Optional[CrossCoreSyncState] = None,
        allcore_sync: Optional[AllCoreSyncState] = None,
        l0c_to_ub_state: Optional[L0CToUBState] = None,
        trace_recorder: Optional["TraceRecorder"] = None,
    ) -> None:
        self.core_idx = validate_core_idx(core_idx)
        self.core_id = self.core_idx
        if isinstance(core_num, bool) or not isinstance(core_num, int):
            raise TypeError(f"core_num must be int, got: {type(core_num)}")
        if core_num <= 0:
            raise ValueError(f"core_num must be > 0, got: {core_num}")
        self._core_num = core_num
        if workspace_views is None:
            workspace_views = {}
        if workspace_specs is None:
            workspace_specs = {}
        if workspace_lock is None:
            workspace_lock = threading.Lock()
        if atomic_lock is None:
            atomic_lock = threading.Lock()
        if not isinstance(sub_block_idx, int):
            raise TypeError(f"sub_block_idx must be int, got: {type(sub_block_idx)}")
        if sub_block_idx not in (0, 1):
            raise ValueError(f"sub_block_idx must be 0 or 1, got: {sub_block_idx}")
        self.sub_block_idx = sub_block_idx
        self.MTE2 = MTE2Pipe(core_idx)
        self.MTE3 = MTE3Pipe(core_idx, atomic_lock=atomic_lock)
        self.L1 = l1
        self.UB = ub
        self.var_values: Dict[str, Number] = {}
        self.varlist_lengths: Dict[str, int] = {}
        self.buffer_views: Dict[str, Union[torch.Tensor, Tuple[torch.Tensor, ...]]] = {}
        self.gm_views: Dict[str, Optional[torch.Tensor]] = {}
        self.vector_mask = torch.ones((256,), dtype=torch.uint8)
        self._micro_runtime = VecMicroRuntime(self)
        self.V = VPipe(core_idx, self._micro_runtime_execute_instruction, current_mask=self.vector_mask)
        self._alloc_offsets: Dict[str, int] = {
            "L1": 0,
            "UB": 0,
        }
        self._dispatch_seq = 0
        self.atomic_enabled = False
        self.atomic_dtype: Optional[DataTypeValue] = None
        self.atomic_mode: Optional[str] = None
        self._sync_tokens: Dict[Tuple[str, str, str, str], bool] = {}
        self._pipe_order: List[Union[MTE2Pipe, MTE3Pipe, VPipe]] = []
        self._pipe_next_indices: List[int] = []
        self._workspace_views = workspace_views
        self._workspace_specs = workspace_specs
        self._workspace_lock = workspace_lock
        self._crosscore_sync = crosscore_sync
        self._allcore_sync = allcore_sync
        self._l0c_to_ub_state = l0c_to_ub_state
        self._crosscore_wait_timeout_s = resolve_timeout_from_env(
            20.0,
            ("EASYASC_SIM_CROSSCORE_WAIT_TIMEOUT_S", "EASYASC_SIM_WAIT_TIMEOUT_S"),
        )
        self._allcore_wait_timeout_s = resolve_timeout_from_env(
            20.0,
            ("EASYASC_SIM_ALLCORE_WAIT_TIMEOUT_S", "EASYASC_SIM_WAIT_TIMEOUT_S"),
        )
        self._trace_recorder = trace_recorder
        self._crosscore_wait_poll_s = 0.01
        self._has_allcore_ops = False
        self._local_slice_contexts: Dict[str, Dict[str, Any]] = {}
        self._reset_pipe_progress()

    def _resolve_core_num(self) -> int:
        return self._core_num

    def _var_storage_key(self, var: Var, label: str = "Var") -> str:
        if isinstance(var, VarRef) and isinstance(var.parent, VarList) and var.index is not None:
            resolved_idx = self._resolve_int(var.index, f"{label} index")
            length = var.parent.length
            if resolved_idx < 0 or resolved_idx >= length:
                raise IndexError(
                    f"{label} index out of range for {var.parent.name}: "
                    f"idx={resolved_idx}, length={length}"
                )
            return f"{var.parent.name}[{resolved_idx}]"
        return var.name

    def _seed_var_values(self, instructions: List["Instruction"]) -> None:
        seed_var_values(instructions, self.var_values)

    def _resolve_scalar(self, value: Any) -> Number:
        if isinstance(value, Var):
            if not isinstance(value, VarRef):
                bound = self._micro_runtime.get_bound_var(value.name)
                if bound is not None:
                    return bound
            storage_key = self._var_storage_key(value)
            if storage_key in self.var_values:
                return self.var_values[storage_key]
            if isinstance(value.value, (int, float, bool)):
                return value.value
            raise ValueError(f"Var {value.name} has no runtime value in vec simulator")
        if isinstance(value, Expr):
            return self._eval_expr(str(value))
        if isinstance(value, (int, float, bool)):
            return value
        raise TypeError(f"Unsupported scalar value type: {type(value)}")

    def _resolve_int(self, value: Any, label: str) -> int:
        scalar = self._resolve_scalar(value)
        if isinstance(scalar, bool):
            return int(scalar)
        if not isinstance(scalar, (int, float)):
            raise TypeError(f"{label} must resolve to int/float, got: {type(scalar)}")
        return int(scalar)

    def _resolve_bool(self, value: Any) -> bool:
        if isinstance(value, Expr):
            return bool(self._eval_expr(str(value)))
        if isinstance(value, Var):
            return bool(self._resolve_scalar(value))
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        raise TypeError(f"Unsupported condition type: {type(value)}")

    def _eval_expr(self, expr: str) -> Number:
        py_expr = expr.replace("&&", " and ").replace("||", " or ")
        py_expr = re.sub(r"(?<![=!<>])!(?!=)", " not ", py_expr)
        py_expr = re.sub(r"\btrue\b", "True", py_expr, flags=re.IGNORECASE)
        py_expr = re.sub(r"\bfalse\b", "False", py_expr, flags=re.IGNORECASE)
        env: Dict[str, Any] = dict(self.var_values)
        env.update(self._micro_runtime.get_bound_vars())
        for name, length in self.varlist_lengths.items():
            env[name] = [self.var_values.get(f"{name}[{idx}]", 0) for idx in range(length)]
        try:
            out = eval(py_expr, {"__builtins__": {}}, env)
        except Exception as exc:
            raise ValueError(f"Failed to evaluate expression {expr!r}: {exc}") from exc
        if not isinstance(out, (int, float, bool)):
            raise TypeError(f"Expression result must be int/float/bool, got: {type(out)}")
        return out

    def _assign_var_op(self, inst: "Instruction") -> None:
        out = inst.kwargs.get("out")
        if not isinstance(out, Var):
            raise TypeError(f"{inst.opname} requires Var out, got: {type(out)}")
        opname = inst.opname
        if opname == "GetCubeNum":
            value: Number = self._resolve_core_num()
        elif opname == "GetCubeIdx":
            value = self.core_idx
        elif opname == "GetVecNum":
            value: Number = self._resolve_core_num() * 2
        elif opname == "GetSubBlockIdx":
            value = self.sub_block_idx
        elif opname == "GetVecIdx":
            value = self.core_id * 2 + self.sub_block_idx
        elif opname == "CeilDiv":
            a = self._resolve_int(inst.kwargs.get("a"), "CeilDiv a")
            b = self._resolve_int(inst.kwargs.get("b"), "CeilDiv b")
            value = (a + b - 1) // b
        elif opname == "Min":
            a = self._resolve_scalar(inst.kwargs.get("a"))
            b = self._resolve_scalar(inst.kwargs.get("b"))
            value = min(a, b)
        elif opname == "Max":
            a = self._resolve_scalar(inst.kwargs.get("a"))
            b = self._resolve_scalar(inst.kwargs.get("b"))
            value = max(a, b)
        elif opname == "var_mul":
            a = self._resolve_scalar(inst.kwargs.get("a"))
            b = self._resolve_scalar(inst.kwargs.get("b"))
            value = a * b
        elif opname == "var_div":
            a = self._resolve_scalar(inst.kwargs.get("a"))
            b = self._resolve_scalar(inst.kwargs.get("b"))
            if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
                raise TypeError("var_div operands must resolve to numeric values")
            if b == 0:
                raise ZeroDivisionError("var_div divide by zero")
            if str(getattr(out, "dtype", "")) == "int":
                value = int(a) // int(b)
            else:
                value = a / b
        elif opname == "var_add":
            a = self._resolve_scalar(inst.kwargs.get("a"))
            b = self._resolve_scalar(inst.kwargs.get("b"))
            value = a + b
        elif opname == "var_sub":
            a = self._resolve_scalar(inst.kwargs.get("a"))
            b = self._resolve_scalar(inst.kwargs.get("b"))
            value = a - b
        elif opname == "var_mod":
            a = self._resolve_scalar(inst.kwargs.get("a"))
            b = self._resolve_scalar(inst.kwargs.get("b"))
            if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
                raise TypeError("var_mod operands must resolve to numeric values")
            if int(b) == 0:
                raise ZeroDivisionError("var_mod divide by zero")
            value = int(a) % int(b)
        elif opname == "var_assign":
            src = inst.kwargs.get("src")
            if not isinstance(src, (Var, int, float, bool)):
                raise TypeError(f"var_assign requires Var/int/float src, got: {type(src)}")
            if not isinstance(out.dtype, DataTypeValue):
                raise TypeError(f"var_assign requires destination Var dtype, got: {type(out.dtype)}")
            src_value = self._resolve_scalar(src)
            value = self._cast_scalar_to_dtype(src_value, out.dtype)
        elif opname == "scalar_sqrt":
            a = self._resolve_scalar(inst.kwargs.get("a"))
            if not isinstance(a, (int, float)):
                raise TypeError(f"scalar_sqrt requires numeric operand, got: {type(a)}")
            value = math.sqrt(float(a))
        elif opname in ("Align8", "Align16", "Align32", "Align64", "Align128", "Align256"):
            a = self._resolve_int(inst.kwargs.get("a"), opname + " a")
            align = int(opname.replace("Align", ""))
            value = ((a + align - 1) // align) * align
        else:
            raise ValueError(f"Unsupported scalar assignment op in vec simulator: {opname}")
        self.var_values[self._var_storage_key(out, opname + " out")] = value

    def _seed_bound_args(self, bound_args: Optional[Dict[str, Any]]) -> None:
        seed_bound_args(bound_args, self.var_values)

    @staticmethod
    def _dtype_size(dtype: DataTypeValue) -> int:
        return dtype_size(dtype)

    @staticmethod
    def _to_torch_dtype(dtype: DataTypeValue) -> torch.dtype:
        return to_torch_dtype(dtype, context="vec simulator")

    def _cast_scalar_to_dtype(self, value: Number, dtype: DataTypeValue) -> Number:
        return cast_scalar_to_dtype(value, dtype, context="vec simulator")

    def _get_memory_by_position(self, position: str) -> torch.Tensor:
        if position == "L1":
            return self.L1
        if position == "UB":
            return self.UB
        raise ValueError(f"Unsupported local position for vec simulator: {position}")

    @staticmethod
    def _is_vec_local_position(position: str) -> bool:
        return position in ("L1", "UB")

    @staticmethod
    def _is_nz_local_position(position: str) -> bool:
        return position in ("L1", "L0A", "L0B", "L0C")

    @staticmethod
    def _is_local_position(position: str) -> bool:
        return position in ("L1", "UB")

    @staticmethod
    def _align16(value: int) -> int:
        return align16(value)

    @staticmethod
    def _align8(value: int) -> int:
        return ((value + 7) // 8) * 8

    @staticmethod
    def _linear_view_from_pointer(tensor: torch.Tensor) -> torch.Tensor:
        return linear_view_from_pointer(tensor)

    def _resolve_local_c0(self, position: str, elem_size: int, label: str) -> int:
        if position == "L0C":
            return 16
        if position in ("L1", "L0A", "L0B"):
            if elem_size <= 0 or (32 % elem_size) != 0:
                raise ValueError(
                    f"{label} unsupported element size for 32-byte C0 layout: {elem_size}"
                )
            return 32 // elem_size
        raise ValueError(f"{label} unsupported NZ local position: {position}")

    def _uses_zz_l1_float_layout(self, tensor: Tensor) -> bool:
        device_type = str(getattr(globvars, "device_type", "")).lower()
        return (
            str(tensor.position) == "L1"
            and device_type.startswith("b")
            and tensor.dtype is Datatype.float
        )

    def _make_local_slice_context(self, tensor: Tensor, view: torch.Tensor) -> Dict[str, Any]:
        position = str(tensor.position)
        if not self._is_local_position(position):
            raise ValueError(f"local slice context requires local position, got: {position}")
        if view.dim() != 1:
            raise ValueError(
                f"local slice context requires 1D tensor view, got dim={view.dim()}"
            )
        return {
            "base_linear": view,
            "position": position,
            "m_src": self._resolve_int(tensor.shape[0], "local slice m_src"),
            "n_src": self._resolve_int(tensor.shape[1], "local slice n_src"),
            "row_offset": 0,
            "col_offset": 0,
        }

    def _get_or_create_local_slice_context(
        self,
        tensor: Tensor,
        view: torch.Tensor,
    ) -> Dict[str, Any]:
        existing = self._local_slice_contexts.get(tensor.name)
        if isinstance(existing, dict):
            return existing
        context = self._make_local_slice_context(tensor, view)
        self._local_slice_contexts[tensor.name] = dict(context)
        return context

    def _sync_local_slice_context_for_view(self, tensor: Tensor, view: torch.Tensor) -> None:
        position = str(tensor.position)
        if not self._is_local_position(position):
            self._local_slice_contexts.pop(tensor.name, None)
            return
        self._local_slice_contexts[tensor.name] = self._make_local_slice_context(tensor, view)

    def _alloc_bytes(self, position: str, size_bytes: int) -> torch.Tensor:
        if size_bytes < 0:
            raise ValueError(f"size_bytes must be non-negative, got: {size_bytes}")
        memory = self._get_memory_by_position(position)
        start = self._alloc_offsets[position]
        end = start + size_bytes
        if end > int(memory.numel()):
            raise MemoryError(
                f"{position} memory overflow: request={size_bytes} bytes, "
                f"offset={start}, capacity={int(memory.numel())}"
            )
        self._alloc_offsets[position] = end
        return memory[start:end]

    def _resolve_shape_dims(self, shape: Any, label: str) -> List[int]:
        return resolve_shape_dims(shape, label, self._resolve_int)

    @staticmethod
    def _shape_numel(shape: List[int]) -> int:
        return shape_numel(shape)

    @staticmethod
    def _linear_offset(shape: List[int], offset: List[int]) -> int:
        return linear_offset(shape, offset)

    def _allocate_tensor(self, tensor: Tensor, shape_override: Optional[List[Any]] = None) -> torch.Tensor:
        position = str(tensor.position)
        shape = tensor.shape if shape_override is None else shape_override
        shape0 = self._resolve_int(shape[0], "shape[0]")
        shape1 = self._resolve_int(shape[1], "shape[1]")
        numel = shape0 * shape1
        dtype = tensor.dtype
        elem_size = self._dtype_size(dtype)
        raw = self._alloc_bytes(position, numel * elem_size)
        torch_dtype = self._to_torch_dtype(dtype)
        return raw.view(torch_dtype).view(-1)

    def _allocate_buffer_views(
        self,
        buf: Union[DBuff, TBuff, QBuff],
        slot_count: int,
        shape_override: Optional[List[Any]] = None,
    ) -> Tuple[torch.Tensor, ...]:
        position = str(buf.position)
        shape = buf.shape if shape_override is None else shape_override
        shape0 = self._resolve_int(shape[0], "shape[0]")
        shape1 = self._resolve_int(shape[1], "shape[1]")
        numel = shape0 * shape1
        dtype = buf.dtype
        elem_size = self._dtype_size(dtype)
        torch_dtype = self._to_torch_dtype(dtype)
        return tuple(
            self._alloc_bytes(position, numel * elem_size).view(torch_dtype).view(-1)
            for _ in range(slot_count)
        )

    def _get_tensor_view(self, tensor: Tensor) -> torch.Tensor:
        view = self.buffer_views.get(tensor.name)
        if isinstance(view, tuple):
            raise TypeError(f"Tensor {tensor.name} unexpectedly mapped to buffer tuple")
        if view is None:
            raise KeyError(f"Tensor view not found for {tensor.name}")
        return view

    def _resolve_l0c_to_ub_slot_idx(self, tensor: Tensor) -> int:
        source_buf = getattr(tensor, "source_buf", None)
        source_index = getattr(tensor, "source_index", None)
        if not isinstance(source_buf, (DBuff, TBuff, QBuff)):
            return -1
        if source_index is None:
            return -1
        idx = self._resolve_int(source_index, "l0c_to_ub slot index")
        slot_count = _buffer_slot_count(source_buf)
        return idx % slot_count

    @staticmethod
    def _resolve_l0c_to_ub_tensor_names(tensor: Tensor) -> List[str]:
        names = [tensor.name]
        source_buf = getattr(tensor, "source_buf", None)
        if isinstance(source_buf, (DBuff, TBuff, QBuff)) and getattr(source_buf, "position", None) is Position.UB:
            if source_buf.name not in names:
                names.append(source_buf.name)
        return names

    def _register_l0c_to_ub_view(self, tensor: Tensor, view: torch.Tensor) -> None:
        if not isinstance(self._l0c_to_ub_state, L0CToUBState):
            return
        slot_idx = self._resolve_l0c_to_ub_slot_idx(tensor)
        for name in self._resolve_l0c_to_ub_tensor_names(tensor):
            self._l0c_to_ub_state.register_view(
                name,
                self.sub_block_idx,
                view,
                slot_idx=slot_idx,
            )

    def _active_micro_context(self) -> Optional[Dict[str, Any]]:
        return self._micro_runtime.active_context()

    def _lookup_tensor_view(self, tensor: Tensor) -> torch.Tensor:
        return self._micro_runtime.lookup_tensor_view(tensor)

    def _get_gm_view(self, tensor: GMTensor) -> torch.Tensor:
        view = self.gm_views.get(tensor.name)
        if view is None:
            raise ValueError(
                f"GMTensor data is not available for {tensor.name}; "
                "please provide input data for simulator execution"
            )
        return view

    def _handle_create_tensor(self, inst: "Instruction") -> None:
        val = inst.kwargs.get("val")
        if not isinstance(val, Tensor):
            raise TypeError(f"create_tensor requires Tensor value, got: {type(val)}")
        if not self._is_vec_local_position(str(val.position)):
            return
        shape = inst.kwargs.get("shape")
        if shape is not None and not isinstance(shape, list):
            raise TypeError(f"create_tensor shape must be list or None, got: {type(shape)}")
        view = self._allocate_tensor(val, shape_override=shape)
        self.buffer_views[val.name] = view
        self._sync_local_slice_context_for_view(val, view)
        self._register_l0c_to_ub_view(val, view)

    def _handle_create_dbuf(self, inst: "Instruction") -> None:
        val = inst.kwargs.get("val")
        if not isinstance(val, DBuff):
            raise TypeError(f"create_dbuf requires DBuff value, got: {type(val)}")
        if not self._is_vec_local_position(str(val.position)):
            return
        shape = inst.kwargs.get("shape")
        if shape is not None and not isinstance(shape, list):
            raise TypeError(f"create_dbuf shape must be list or None, got: {type(shape)}")
        self.buffer_views[val.name] = self._allocate_buffer_views(val, 2, shape_override=shape)

    def _handle_create_tbuf(self, inst: "Instruction") -> None:
        val = inst.kwargs.get("val")
        if not isinstance(val, TBuff):
            raise TypeError(f"create_tbuf requires TBuff value, got: {type(val)}")
        if not self._is_vec_local_position(str(val.position)):
            return
        shape = inst.kwargs.get("shape")
        if shape is not None and not isinstance(shape, list):
            raise TypeError(f"create_tbuf shape must be list or None, got: {type(shape)}")
        self.buffer_views[val.name] = self._allocate_buffer_views(val, 3, shape_override=shape)

    def _handle_create_qbuf(self, inst: "Instruction") -> None:
        val = inst.kwargs.get("val")
        if not isinstance(val, QBuff):
            raise TypeError(f"create_qbuf requires QBuff value, got: {type(val)}")
        if not self._is_vec_local_position(str(val.position)):
            return
        shape = inst.kwargs.get("shape")
        if shape is not None and not isinstance(shape, list):
            raise TypeError(f"create_qbuf shape must be list or None, got: {type(shape)}")
        self.buffer_views[val.name] = self._allocate_buffer_views(val, 4, shape_override=shape)

    def _handle_get_value_from(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst", None)
        if dst is None:
            dst = inst.kwargs.get("out", None)
        if not isinstance(dst, Var):
            raise TypeError(f"GetValueFrom requires Var dst/out, got: {type(dst)}")
        if not isinstance(dst.dtype, DataTypeValue):
            raise TypeError(f"GetValueFrom requires destination Var dtype, got: {type(dst.dtype)}")
        src = inst.kwargs.get("src", None)
        if isinstance(src, Tensor):
            if src.position is not Position.UB:
                raise ValueError(
                    f"GetValueFrom on Tensor only supports UB position, current position: {src.position}"
                )
            src_view = self._get_tensor_view(src)
        elif isinstance(src, GMTensor):
            src_view = self._get_gm_view(src)
            if src_view is None:
                raise ValueError(f"GetValueFrom source GMTensor has no data view: {src.name}")
        else:
            raise TypeError(f"GetValueFrom requires Tensor/GMTensor src, got: {type(src)}")
        if int(src_view.numel()) <= 0:
            raise ValueError("GetValueFrom source tensor must have non-zero numel")
        value = src_view[0].item()
        if not isinstance(value, (int, float, bool)):
            raise TypeError(f"GetValueFrom source value must be numeric, got: {type(value)}")
        self.var_values[self._var_storage_key(dst, "GetValueFrom dst")] = self._cast_scalar_to_dtype(value, dst.dtype)

    def _handle_set_value_to(self, inst: "Instruction") -> None:
        src = inst.kwargs.get("src", None)
        if isinstance(src, Tensor):
            if src.position is not Position.UB:
                raise ValueError(f"SetValueTo only supports UB Tensor src, current position: {src.position}")
            src_view = self._get_tensor_view(src)
        elif isinstance(src, GMTensor):
            src_view = self._get_gm_view(src)
        else:
            raise TypeError(f"SetValueTo requires Tensor/GMTensor src, got: {type(src)}")
        dst = inst.kwargs.get("dst", None)
        if not isinstance(dst, Var):
            raise TypeError(f"SetValueTo requires Var dst, got: {type(dst)}")
        if not isinstance(dst.dtype, DataTypeValue):
            raise TypeError(f"SetValueTo requires Var dtype, got: {type(dst.dtype)}")
        if int(src_view.numel()) <= 0:
            raise ValueError("SetValueTo source tensor must have non-zero numel")
        value = self._resolve_scalar(dst)
        casted = self._cast_scalar_to_dtype(value, dst.dtype)
        src_view[0] = torch.tensor(casted, dtype=src_view.dtype, device=src_view.device)

    def _handle_get_buf(self, inst: "Instruction") -> None:
        buf = inst.kwargs.get("buf")
        index = inst.kwargs.get("index")
        out = inst.kwargs.get("out")
        if not isinstance(buf, (DBuff, TBuff, QBuff)):
            raise TypeError(f"get_buf requires DBuff/TBuff/QBuff buf, got: {type(buf)}")
        if not isinstance(out, Tensor):
            raise TypeError(f"get_buf requires Tensor out, got: {type(out)}")
        if not self._is_vec_local_position(str(buf.position)):
            return
        views = self.buffer_views.get(buf.name)
        if not isinstance(views, tuple):
            raise KeyError(f"Buffer views not found for {buf.name}")
        idx = self._resolve_int(index, "get_buf index")
        slot_count = _buffer_slot_count(buf)
        view = views[idx % slot_count]
        self.buffer_views[out.name] = view
        self._sync_local_slice_context_for_view(out, view)
        self._register_l0c_to_ub_view(out, view)

    def _handle_slice_tensor(self, inst: "Instruction") -> None:
        src = inst.kwargs.get("src")
        out = inst.kwargs.get("out")
        offset = inst.kwargs.get("offset")
        span = inst.kwargs.get("span")
        step = inst.kwargs.get("step")
        if not isinstance(src, Tensor):
            raise TypeError(f"slice_tensor requires Tensor src, got: {type(src)}")
        if not isinstance(out, Tensor):
            raise TypeError(f"slice_tensor requires Tensor out, got: {type(out)}")
        if not self._is_vec_local_position(str(src.position)):
            return
        if not isinstance(offset, (list, tuple)) or not isinstance(span, (list, tuple)):
            raise TypeError("slice_tensor requires list/tuple offset/span")
        src_view = self._get_tensor_view(src)
        row0 = self._resolve_int(offset[0], "slice_tensor offset[0]")
        col0 = self._resolve_int(offset[1], "slice_tensor offset[1]")
        row_span = self._resolve_int(span[0], "slice_tensor span[0]")
        col_span = self._resolve_int(span[1], "slice_tensor span[1]")
        row_step = 1
        col_step = 1
        if isinstance(step, (list, tuple)) and len(step) >= 2:
            row_step = self._resolve_int(step[0], "slice_tensor step[0]")
            col_step = self._resolve_int(step[1], "slice_tensor step[1]")
        if row_step != 1 or col_step != 1:
            raise ValueError(
                "slice_tensor only supports step=1 in simulator, got: "
                f"row_step={row_step}, col_step={col_step}"
            )
        position = str(src.position)
        context = self._get_or_create_local_slice_context(src, src_view)
        base_linear = context.get("base_linear")
        if not isinstance(base_linear, torch.Tensor):
            raise TypeError(
                f"slice_tensor local base_linear must be torch.Tensor, got: {type(base_linear)}"
            )
        m_src = int(context.get("m_src", 0))
        n_src = int(context.get("n_src", 0))
        base_row = int(context.get("row_offset", 0))
        base_col = int(context.get("col_offset", 0))
        row_acc = base_row + row0
        col_acc = base_col + col0
        if row_acc < 0 or col_acc < 0:
            raise ValueError(
                f"slice_tensor requires non-negative accumulated offsets, got: row={row_acc}, col={col_acc}"
            )
        if row_acc + row_span > m_src:
            raise ValueError(
                "slice_tensor row span exceeds source rows after accumulation: "
                f"row={row_acc}, span={row_span}, m_src={m_src}"
            )
        if col_acc + col_span > n_src:
            raise ValueError(
                "slice_tensor col span exceeds source cols after accumulation: "
                f"col={col_acc}, span={col_span}, n_src={n_src}"
            )
        if self._uses_zz_l1_float_layout(src):
            linear_offset = (
                (row_acc // 16) * 16 * self._align8(n_src)
                + col_acc * 16
                + (row_acc % 16)
            )
        elif self._is_nz_local_position(position):
            c0 = self._resolve_local_c0(position, int(base_linear.element_size()), "slice_tensor")
            stride_m = self._align16(m_src)
            linear_offset = (col_acc // c0) * stride_m * c0 + row_acc * c0 + (col_acc % c0)
        else:
            linear_offset = row_acc * n_src + col_acc
        if linear_offset < 0 or linear_offset > int(base_linear.numel()):
            raise MemoryError(
                "slice_tensor linear offset out of range for local pointer view: "
                f"offset={linear_offset}, numel={int(base_linear.numel())}"
            )
        view = base_linear[linear_offset:]
        self.buffer_views[out.name] = view
        self._local_slice_contexts[out.name] = {
            "base_linear": base_linear,
            "position": position,
            "m_src": m_src,
            "n_src": n_src,
            "row_offset": row_acc,
            "col_offset": col_acc,
        }
        self._register_l0c_to_ub_view(out, view)

    def _handle_reinterpret(self, inst: "Instruction") -> None:
        src = inst.kwargs.get("src")
        dst = inst.kwargs.get("dst")
        if not isinstance(src, Tensor):
            raise TypeError(f"reinterpret requires Tensor src, got: {type(src)}")
        if not isinstance(dst, Tensor):
            raise TypeError(f"reinterpret requires Tensor dst, got: {type(dst)}")
        if src.position is Position.L0C or dst.position is Position.L0C:
            raise ValueError("reinterpret does not support L0C position")
        if not self._is_vec_local_position(str(src.position)):
            return
        if not self._is_vec_local_position(str(dst.position)):
            return

        src_view = self._get_tensor_view(src)
        if src_view.dim() != 1:
            raise ValueError(f"reinterpret src must be 1D pointer view, got dim={src_view.dim()}")
        if not src_view.is_contiguous():
            raise ValueError("reinterpret requires contiguous src tensor view in vec simulator")

        if not isinstance(src.span, (list, tuple)) or len(src.span) < 2:
            raise ValueError(f"reinterpret src must have 2D span metadata, got: {src.span}")
        src_rows = self._resolve_int(src.span[0], "reinterpret src span[0]")
        src_cols = self._resolve_int(src.span[1], "reinterpret src span[1]")
        src_elem_size = int(src_view.element_size())
        dst_elem_size = int(self._dtype_size(dst.dtype))
        if dst_elem_size <= 0:
            raise ValueError(f"reinterpret dst dtype size must be positive, got: {dst_elem_size}")
        src_required_numel = src_rows * src_cols
        if src_required_numel > int(src_view.numel()):
            raise MemoryError(
                "reinterpret source pointer region is too small: "
                f"required_numel={src_required_numel}, available={int(src_view.numel())}"
            )

        row_bytes = src_cols * src_elem_size
        if row_bytes % dst_elem_size != 0:
            raise ValueError(
                "reinterpret cannot rescale second dimension exactly: "
                f"src_cols={src_cols}, src_elem_size={src_elem_size}, "
                f"dst_elem_size={dst_elem_size}"
            )
        dst_rows = src_rows
        dst_cols = row_bytes // dst_elem_size

        dst_span = inst.kwargs.get("dst_span", getattr(dst, "span", None))
        if isinstance(dst_span, (list, tuple)) and len(dst_span) >= 2:
            span_rows = self._resolve_int(dst_span[0], "reinterpret dst span[0]")
            span_cols = self._resolve_int(dst_span[1], "reinterpret dst span[1]")
            if span_rows != dst_rows or span_cols != dst_cols:
                raise ValueError(
                    "reinterpret dst span does not match dtype-width rescale result: "
                    f"dst_span=({span_rows}, {span_cols}), expected=({dst_rows}, {dst_cols})"
                )

        dst_torch_dtype = self._to_torch_dtype(dst.dtype)
        src_bytes = src_view[:src_required_numel].view(torch.uint8)
        dst_numel = dst_rows * dst_cols
        if dst_numel * dst_elem_size != int(src_bytes.numel()):
            raise ValueError(
                "reinterpret byte-size mismatch after rescale: "
                f"required={dst_numel * dst_elem_size}, available={int(src_bytes.numel())}"
            )
        view = src_bytes.view(dst_torch_dtype).view(-1)
        self.buffer_views[dst.name] = view
        self._sync_local_slice_context_for_view(dst, view)
        self._register_l0c_to_ub_view(dst, view)

    def _handle_create_gm_tensor(self, inst: "Instruction") -> None:
        self._handle_create_gm_tensor_common(inst)

    def _handle_split_workspace(self, inst: "Instruction") -> None:
        self._handle_split_workspace_common(inst)

    def _handle_slice_gm_tensor(self, inst: "Instruction") -> None:
        self._handle_slice_gm_tensor_common(inst)

    def _handle_reshape_gm_tensor(self, inst: "Instruction") -> None:
        self._handle_reshape_gm_tensor_common(inst)

    def _micro_runtime_execute_instruction(self, instruction: SimInstruction) -> None:
        self._micro_runtime.execute_call_micro_instruction(instruction)

    @staticmethod
    def _flag_sync_key(src: str, dst: str, event_id: Any) -> Tuple[str, str, str, str]:
        return flag_sync_key(src, dst, event_id)

    @staticmethod
    def _event_sync_key(event_info: Dict[str, Any]) -> Tuple[str, str, str, str]:
        return event_sync_key(event_info)

    def _event_to_info(self, event: Any) -> Dict[str, Any]:
        return event_to_info(event, self._pipe_name)

    def _resolve_flag_id(self, value: Any, label: str) -> int:
        return resolve_flag_id(value, label, self._resolve_scalar)

    @staticmethod
    def _is_vec_crosscore_pipe(pipe_name: str) -> bool:
        return pipe_name in ("MTE2", "V", "MTE3", "S")

    @staticmethod
    def _is_crosscore_wait_on_vec(opname: str) -> bool:
        return opname == "wait_cube"

    @staticmethod
    def _is_crosscore_ready_on_vec(opname: str) -> bool:
        return opname == "vec_ready"

    @staticmethod
    def _is_allvec_wait_on_vec(opname: str) -> bool:
        return opname == "allvec_wait"

    @staticmethod
    def _is_allvec_ready_on_vec(opname: str) -> bool:
        return opname == "allvec_ready"

    def _global_vec_idx(self) -> int:
        return self.core_id * 2 + self.sub_block_idx

    def _emit_vec_ready_token(self, flag_id: int) -> None:
        if not isinstance(self._crosscore_sync, CrossCoreSyncState):
            return
        self._crosscore_sync.vec_ready(flag_id, self.sub_block_idx)

    def _can_wait_cube_token(self, flag_id: int) -> bool:
        if not isinstance(self._crosscore_sync, CrossCoreSyncState):
            return False
        return self._crosscore_sync.can_wait_cube(flag_id, self.sub_block_idx)

    def _consume_wait_cube_token(self, flag_id: int) -> bool:
        if not isinstance(self._crosscore_sync, CrossCoreSyncState):
            return False
        return self._crosscore_sync.consume_wait_cube(flag_id, self.sub_block_idx)

    def _emit_allvec_ready_token(self, flag_id: int) -> None:
        if not isinstance(self._allcore_sync, AllCoreSyncState):
            return
        self._allcore_sync.allvec_ready(flag_id, self._global_vec_idx())

    def _can_allvec_wait_token(self, flag_id: int) -> bool:
        if not isinstance(self._allcore_sync, AllCoreSyncState):
            return False
        return self._allcore_sync.can_allvec_wait(flag_id, self._global_vec_idx())

    def _consume_allvec_wait_token(self, flag_id: int) -> bool:
        if not isinstance(self._allcore_sync, AllCoreSyncState):
            return False
        return self._allcore_sync.consume_allvec_wait(flag_id, self._global_vec_idx())

    def _wait_for_sync_change(
        self,
        deadline: float,
        include_crosscore: bool = True,
        include_allcore: bool = True,
    ) -> bool:
        return LaneRuntimeCommonMixin._wait_for_sync_change(
            self,
            deadline,
            include_crosscore=include_crosscore,
            include_allcore=include_allcore,
        )

    def _blocked_by_sync_wait(self) -> bool:
        for pipe_idx, pipe in enumerate(self._pipe_order):
            idx = self._pipe_next_indices[pipe_idx]
            if idx >= len(pipe.instructions):
                continue
            inst = pipe.instructions[idx]
            if self._is_crosscore_wait_on_vec(inst.opname) or self._is_allvec_wait_on_vec(inst.opname):
                return True
        return False

    def _pipe_from_name(self, pipe_name: str) -> Optional[Union[MTE2Pipe, MTE3Pipe, VPipe]]:
        if pipe_name == "MTE2":
            return self.MTE2
        if pipe_name == "MTE3":
            return self.MTE3
        if pipe_name == "V":
            return self.V
        return None

    def _resolve_pipe(self, inst: "Instruction") -> Optional[Union[MTE2Pipe, MTE3Pipe, VPipe]]:
        opname = inst.opname
        if opname == "gm_to_ub_pad":
            return self.MTE2
        if opname in (
            "exp",
            "ln",
            "abs",
            "rec",
            "sqrt",
            "rsqrt",
            "vnot",
            "relu",
            "add",
            "sub",
            "mul",
            "div",
            "vmax",
            "vmin",
            "vand",
            "vor",
            "muladddst",
            "adds",
            "muls",
            "vmaxs",
            "vmins",
            "lrelu",
            "axpy",
            "dup",
            "brcb",
            "cast",
            "cmax",
            "cmin",
            "cadd",
            "cgmax",
            "cgmin",
            "cgadd",
            "cpadd",
            "gather",
            "scatter",
            "compare",
            "compare_scalar",
            "select",
            "set_mask",
            "reset_mask",
            "sort32",
            "mergesort4",
            "mergesort_2seq",
            "ub_to_ub",
        ):
            return self.V
        if opname in ("ub_to_gm_pad", "ub_to_l1_nd2nz", "ub_to_l1_nz"):
            return self.MTE3
        if opname == "call_micro":
            return self.V
        if opname == "sim_dump_tensor":
            return self._pipe_from_name(self._pipe_name(inst.kwargs.get("pipe")))
        if opname == "sim_print":
            return self._pipe_from_name(self._pipe_name(inst.kwargs.get("pipe")))
        if opname == "setflag":
            return self._pipe_from_name(self._pipe_name(inst.kwargs.get("src")))
        if opname == "waitflag":
            return self._pipe_from_name(self._pipe_name(inst.kwargs.get("dst")))
        if opname in ("event_set", "event_setall", "event_release"):
            event_info = self._event_to_info(inst.kwargs.get("event", None))
            return self._pipe_from_name(str(event_info["src_pipe"]))
        if opname == "event_wait":
            event_info = self._event_to_info(inst.kwargs.get("event", None))
            return self._pipe_from_name(str(event_info["dst_pipe"]))
        if opname in ("vec_ready", "wait_cube", "allvec_ready", "allvec_wait", "barrier"):
            return self._pipe_from_name(self._pipe_name(inst.kwargs.get("pipe")))
        return None

    def _build_sim_instruction(self, inst: "Instruction", assign_seq: bool = True) -> SimInstruction:
        args: Dict[str, Any] = {}
        tensors: Dict[str, Any] = {}
        tensor_names: Dict[str, str] = {}
        tensor_dtypes: Dict[str, str] = {}
        if inst.opname == "call_micro":
            args["payload"] = self._micro_runtime.build_call_micro_payload(inst)
            seq = -1
            if assign_seq:
                seq = self._dispatch_seq
                self._dispatch_seq += 1
            return SimInstruction(
                opname=inst.opname,
                args=args,
                tensors=tensors,
                tensor_names=tensor_names,
                tensor_dtypes=tensor_dtypes,
                seq=seq,
            )
        for key, value in inst.kwargs.items():
            if inst.opname == "sim_print" and key == "payload":
                if not isinstance(value, (list, tuple)):
                    raise TypeError(f"sim_print payload must be list/tuple, got: {type(value)}")
                args[key] = [self._resolve_print_item(item) for item in value]
                continue
            if key == "event":
                args[key] = self._event_to_info(value)
                continue
            if isinstance(value, Tensor):
                tensor_view = self._lookup_tensor_view(value)
                if tensor_view.dim() != 1:
                    raise ValueError(
                        f"{inst.opname} tensor runtime view must be 1D, got dim={tensor_view.dim()}"
                    )
                tensors[key] = tensor_view
                tensor_names[key] = value.name
                tensor_dtypes[key] = str(value.dtype)
                continue
            if isinstance(value, GMTensor):
                tensors[key] = self._get_gm_view(value)
                tensor_names[key] = value.name
                tensor_dtypes[key] = str(value.dtype)
                continue
            args[key] = self._resolve_misc_value(value)
        seq = -1
        if assign_seq:
            seq = self._dispatch_seq
            self._dispatch_seq += 1
        atomic_enabled: Optional[bool] = None
        atomic_dtype: Optional[str] = None
        atomic_mode: Optional[str] = None
        if inst.opname == "ub_to_gm_pad":
            atomic_enabled = self.atomic_enabled
            atomic_dtype = str(self.atomic_dtype) if self.atomic_dtype is not None else None
            atomic_mode = self.atomic_mode
        return SimInstruction(
            opname=inst.opname,
            args=args,
            tensors=tensors,
            tensor_names=tensor_names,
            tensor_dtypes=tensor_dtypes,
            atomic_enabled=atomic_enabled,
            atomic_dtype=atomic_dtype,
            atomic_mode=atomic_mode,
            seq=seq,
        )

    def _record_trace(self, inst: SimInstruction, pipe_name: str) -> None:
        if self._trace_recorder is None:
            return
        self._trace_recorder.record_instruction(
            entity="vec",
            core_idx=self.core_idx,
            sub_block_idx=self.sub_block_idx,
            pipe_name=pipe_name,
            inst=inst,
        )

    def _record_main_loop_trace(self, inst: "Instruction", pipe_name: str) -> None:
        if self._trace_recorder is None:
            return
        self._record_trace(self._build_sim_instruction(inst, assign_seq=False), pipe_name)

    def _dispatch_to_pipe(self, inst: "Instruction") -> bool:
        pipe = self._resolve_pipe(inst)
        if pipe is None:
            return False
        sim_inst = self._build_sim_instruction(inst)
        if self._trace_recorder is not None:
            sim_inst.issue_time = self._trace_recorder.current_control_time(
                entity="vec",
                core_idx=self.core_idx,
                sub_block_idx=self.sub_block_idx,
            )
        pipe.issue(sim_inst)
        return True

    def _pipe_list(self) -> List[Union[MTE2Pipe, MTE3Pipe, VPipe]]:
        return [self.MTE2, self.V, self.MTE3]

    def _clear_pipes(self) -> None:
        self.MTE2.clear()
        self.V.clear()
        self.MTE3.clear()

    def _reset_pipe_progress(self) -> None:
        self._pipe_order = list(self._pipe_list())
        self._pipe_next_indices = [0 for _ in self._pipe_order]

    def _instruction_blocked(self, inst: SimInstruction) -> bool:
        if self._is_crosscore_wait_on_vec(inst.opname):
            flag_id = self._resolve_flag_id(inst.args.get("flag_id", 0), inst.opname + " flag_id")
            return not self._can_wait_cube_token(flag_id)
        if self._is_allvec_wait_on_vec(inst.opname):
            flag_id = self._resolve_flag_id(inst.args.get("flag_id", 0), inst.opname + " flag_id")
            return not self._can_allvec_wait_token(flag_id)
        if inst.opname == "waitflag":
            key = self._flag_sync_key(
                str(inst.args.get("src", "")),
                str(inst.args.get("dst", "")),
                inst.args.get("event_id", None),
            )
            return not self._sync_tokens.get(key, False)
        if inst.opname == "event_wait":
            event_info = inst.args.get("event", None)
            if not isinstance(event_info, dict):
                raise TypeError(f"event_wait requires event dict in args, got: {type(event_info)}")
            key = self._event_sync_key(event_info)
            return not self._sync_tokens.get(key, False)
        return False

    def _execute_sync_instruction(self, inst: SimInstruction) -> bool:
        if self._is_crosscore_ready_on_vec(inst.opname):
            flag_id = self._resolve_flag_id(inst.args.get("flag_id", 0), inst.opname + " flag_id")
            self._emit_vec_ready_token(flag_id)
            return True
        if self._is_crosscore_wait_on_vec(inst.opname):
            flag_id = self._resolve_flag_id(inst.args.get("flag_id", 0), inst.opname + " flag_id")
            if not self._consume_wait_cube_token(flag_id):
                raise RuntimeError(
                    f"{inst.opname} token unexpectedly unavailable on vec pipe execution, flag_id={flag_id}"
                )
            return True
        if self._is_allvec_ready_on_vec(inst.opname):
            flag_id = self._resolve_flag_id(inst.args.get("flag_id", 0), inst.opname + " flag_id")
            self._emit_allvec_ready_token(flag_id)
            return True
        if self._is_allvec_wait_on_vec(inst.opname):
            flag_id = self._resolve_flag_id(inst.args.get("flag_id", 0), inst.opname + " flag_id")
            if not self._consume_allvec_wait_token(flag_id):
                raise RuntimeError(
                    f"{inst.opname} token unexpectedly unavailable on vec pipe execution, flag_id={flag_id}"
                )
            return True
        if inst.opname == "setflag":
            key = self._flag_sync_key(
                str(inst.args.get("src", "")),
                str(inst.args.get("dst", "")),
                inst.args.get("event_id", None),
            )
            self._sync_tokens[key] = True
            return True
        if inst.opname == "waitflag":
            key = self._flag_sync_key(
                str(inst.args.get("src", "")),
                str(inst.args.get("dst", "")),
                inst.args.get("event_id", None),
            )
            self._sync_tokens[key] = False
            return True
        if inst.opname in ("event_set", "event_setall"):
            event_info = inst.args.get("event", None)
            if not isinstance(event_info, dict):
                raise TypeError(f"{inst.opname} requires event dict in args, got: {type(event_info)}")
            self._sync_tokens[self._event_sync_key(event_info)] = True
            return True
        if inst.opname in ("event_wait", "event_release"):
            event_info = inst.args.get("event", None)
            if not isinstance(event_info, dict):
                raise TypeError(f"{inst.opname} requires event dict in args, got: {type(event_info)}")
            self._sync_tokens[self._event_sync_key(event_info)] = False
            return True
        return False

    def _pending_pipe_instruction_count(self) -> int:
        return LaneRuntimeCommonMixin._pending_pipe_instruction_count(self)

    def _step_one_pipe_instruction(self) -> bool:
        best_seq: Optional[int] = None
        best_pipe_idx: int = -1
        best_pipe: Optional[Union[MTE2Pipe, MTE3Pipe, VPipe]] = None
        best_inst: Optional[SimInstruction] = None
        for pipe_idx, pipe in enumerate(self._pipe_order):
            idx = self._pipe_next_indices[pipe_idx]
            if idx >= len(pipe.instructions):
                continue
            inst = pipe.instructions[idx]
            if self._instruction_blocked(inst):
                continue
            seq = inst.seq
            if best_seq is None or seq < best_seq:
                best_seq = seq
                best_pipe_idx = pipe_idx
                best_pipe = pipe
                best_inst = inst
        if best_pipe is None or best_inst is None:
            return False
        if not self._execute_sync_instruction(best_inst):
            if best_inst.opname == "sim_print":
                raw_payload = best_inst.args.get("payload", [])
                if not isinstance(raw_payload, (list, tuple)):
                    raise TypeError(
                        f"sim_print payload must be list/tuple, got: {type(raw_payload)}"
                    )
                payload = [item for item in raw_payload]
                self._log_sim_print(best_pipe.pipe_name, payload)
            else:
                best_pipe.execute_instruction(best_inst)
        self._record_trace(best_inst, best_pipe.pipe_name)
        self._pipe_next_indices[best_pipe_idx] += 1
        return True

    def _blocked_pipe_heads(self) -> List[str]:
        return LaneRuntimeCommonMixin._blocked_pipe_heads(self)

    def _execute_pipes(self) -> None:
        deadline = time.monotonic() + self._sync_wait_timeout_s()
        while self._pending_pipe_instruction_count() > 0:
            if self._step_one_pipe_instruction():
                deadline = time.monotonic() + self._sync_wait_timeout_s()
                continue
            if self._blocked_by_sync_wait() and self._wait_for_sync_change(deadline):
                continue
            raise RuntimeError(
                "Vec simulator deadlock while executing pipes with waits: "
                + ", ".join(self._blocked_pipe_heads())
            )
        self._clear_pipes()
        self._reset_pipe_progress()

    @staticmethod
    def _pipe_name(pipe: Any) -> str:
        if isinstance(pipe, PipeType):
            return str(pipe)
        if isinstance(pipe, str):
            return pipe
        return ""

    def _resolve_misc_value(self, value: Any) -> Any:
        if isinstance(value, Var):
            return self._resolve_scalar(value)
        if isinstance(value, Expr):
            return self._eval_expr(str(value))
        if isinstance(value, PipeType):
            return str(value)
        if isinstance(value, (int, float, bool, str)):
            return value
        if isinstance(value, (list, tuple)):
            out: List[Any] = []
            for item in value:
                out.append(self._resolve_misc_value(item))
            if isinstance(value, tuple):
                return tuple(out)
            return out
        if value is None:
            return None
        return str(value)

    def _resolve_print_item(self, item: Any) -> Any:
        if isinstance(item, Tensor):
            return self._lookup_tensor_view(item)
        if isinstance(item, GMTensor):
            return self._get_gm_view(item)
        if isinstance(item, (Var, Expr, PipeType, int, float, bool, str, list, tuple)):
            return self._resolve_misc_value(item)
        return item

    def _log_sim_print(self, pipe_name: str, payload: List[Any]) -> None:
        message = " ".join(str(item) for item in payload)
        prefix = f"[vec][core={self.core_idx}][subblock={self.sub_block_idx}]"
        if pipe_name != str(Pipe.S):
            prefix = f"{prefix}[pipe={pipe_name}]"
        _SIM_LOGGER.info(f"{prefix} {message}")

    def _execute_sim_dump_tensor_main_loop(self, inst: "Instruction") -> None:
        sim_inst = self._build_sim_instruction(inst)
        tensor = sim_inst.tensors.get("tensor")
        filename = sim_inst.args.get("filename")
        if not isinstance(tensor, torch.Tensor):
            raise TypeError(f"sim_dump_tensor requires tensor runtime view, got: {type(tensor)}")
        if not isinstance(filename, str):
            raise TypeError(f"sim_dump_tensor requires filename str, got: {type(filename)}")
        torch.save(tensor.detach().clone(), filename)

    def _handle_setflag_main_loop(self, inst: "Instruction") -> bool:
        src_pipe = self._pipe_name(inst.kwargs.get("src", None))
        if src_pipe == "":
            raise ValueError("setflag requires a valid source pipe")
        if src_pipe == str(Pipe.S):
            raise ValueError("setflag source pipe cannot be Pipe.S")
        dispatched = self._dispatch_to_pipe(inst)
        if not dispatched:
            raise ValueError(f"setflag has unsupported source pipe on vec simulator: {src_pipe}")
        return True

    def _handle_waitflag_main_loop(self, inst: "Instruction") -> bool:
        src_pipe = self._pipe_name(inst.kwargs.get("src", None))
        dst_pipe = self._pipe_name(inst.kwargs.get("dst", None))
        if src_pipe == "":
            raise ValueError("waitflag requires a valid source pipe")
        if src_pipe == str(Pipe.S):
            raise ValueError("waitflag source pipe cannot be Pipe.S")
        if dst_pipe != str(Pipe.S):
            dispatched = self._dispatch_to_pipe(inst)
            if not dispatched:
                raise ValueError(f"waitflag has unsupported destination pipe on vec simulator: {dst_pipe}")
            return True

        event_id = self._resolve_misc_value(inst.kwargs.get("event_id", None))
        key = self._flag_sync_key(src_pipe, dst_pipe, event_id)
        while not self._sync_tokens.get(key, False):
            if self._step_one_pipe_instruction():
                continue
            raise RuntimeError(
                "Vec simulator deadlock while waiting waitflag on main loop: "
                f"src={src_pipe}, dst={dst_pipe}, event_id={event_id}"
            )
        self._sync_tokens[key] = False
        self._record_main_loop_trace(inst, str(Pipe.S))
        return True

    def _handle_wait_cube_main_loop(self, flag_id: int, pipe_name: str) -> None:
        deadline = time.monotonic() + self._crosscore_wait_timeout_s
        while not self._consume_wait_cube_token(flag_id):
            if self._step_one_pipe_instruction():
                deadline = time.monotonic() + self._crosscore_wait_timeout_s
                continue
            if self._wait_for_sync_change(deadline, include_crosscore=True, include_allcore=False):
                continue
            raise RuntimeError(
                "Vec simulator deadlock while waiting wait_cube on vec main loop: "
                f"flag_id={flag_id}, pipe={pipe_name}, subblock={self.sub_block_idx}"
            )

    def _handle_allvec_wait_main_loop(self, flag_id: int, pipe_name: str) -> None:
        deadline = time.monotonic() + self._allcore_wait_timeout_s
        while not self._consume_allvec_wait_token(flag_id):
            if self._step_one_pipe_instruction():
                deadline = time.monotonic() + self._allcore_wait_timeout_s
                continue
            if self._wait_for_sync_change(deadline, include_crosscore=False, include_allcore=True):
                continue
            raise RuntimeError(
                "Vec simulator deadlock while waiting allvec_wait on vec main loop: "
                f"flag_id={flag_id}, pipe={pipe_name}, subblock={self.sub_block_idx}"
            )

    def _handle_crosscore_main_loop(self, inst: "Instruction") -> bool:
        opname = inst.opname
        if opname not in ("vec_ready", "wait_cube", "allvec_ready", "allvec_wait"):
            return False
        pipe_name = self._pipe_name(inst.kwargs.get("pipe", None))
        if pipe_name == "":
            raise ValueError(f"{opname} requires a valid pipe")
        if not self._is_vec_crosscore_pipe(pipe_name):
            raise ValueError(
                f"{opname} has unsupported pipe on vec simulator: {pipe_name}"
            )
        flag_id = self._resolve_flag_id(inst.kwargs.get("flag_id", 0), opname + " flag_id")
        if pipe_name == str(Pipe.S):
            if self._is_crosscore_ready_on_vec(opname):
                self._emit_vec_ready_token(flag_id)
            elif self._is_crosscore_wait_on_vec(opname):
                self._handle_wait_cube_main_loop(flag_id, pipe_name)
            elif self._is_allvec_ready_on_vec(opname):
                self._emit_allvec_ready_token(flag_id)
            else:
                self._handle_allvec_wait_main_loop(flag_id, pipe_name)
            self._record_main_loop_trace(inst, pipe_name)
            return True
        dispatched = self._dispatch_to_pipe(inst)
        if not dispatched:
            raise ValueError(f"{opname} has unsupported pipe on vec simulator: {pipe_name}")
        return True

    def _issue_main_loop_setflag(
        self,
        src_pipe_name: str,
        event_id: int,
    ) -> None:
        pipe = self._pipe_from_name(src_pipe_name)
        if pipe is None:
            raise ValueError(
                f"barrier(Pipe.ALL) has unsupported source pipe on vec simulator: {src_pipe_name}"
            )
        key = self._flag_sync_key(src_pipe_name, str(Pipe.S), event_id)
        self._sync_tokens[key] = False
        seq = self._dispatch_seq
        self._dispatch_seq += 1
        pipe.issue(
            SimInstruction(
                opname="setflag",
                args={
                    "src": src_pipe_name,
                    "dst": str(Pipe.S),
                    "event_id": event_id,
                },
                seq=seq,
                issue_time=(
                    self._trace_recorder.current_control_time(
                        entity="vec",
                        core_idx=self.core_idx,
                        sub_block_idx=self.sub_block_idx,
                    )
                    if self._trace_recorder is not None
                    else 0
                ),
            )
        )

    def _wait_main_loop_pipe_flag(
        self,
        src_pipe_name: str,
        event_id: int,
    ) -> None:
        key = self._flag_sync_key(src_pipe_name, str(Pipe.S), event_id)
        while not self._sync_tokens.get(key, False):
            if self._step_one_pipe_instruction():
                continue
            raise RuntimeError(
                "Vec simulator deadlock while waiting barrier(Pipe.ALL) on main loop: "
                f"src={src_pipe_name}, dst={Pipe.S}, event_id={event_id}"
            )
        self._sync_tokens[key] = False

    def _handle_barrier_all_main_loop(self) -> None:
        event_id = 8
        src_pipes = ("MTE2", "V", "MTE3")
        for src_pipe_name in src_pipes:
            self._issue_main_loop_setflag(src_pipe_name, event_id)
        for src_pipe_name in src_pipes:
            self._wait_main_loop_pipe_flag(src_pipe_name, event_id)

    def _find_loop_end(self, instructions: List["Instruction"], start_idx: int, end_idx: int) -> int:
        depth = 1
        idx = start_idx + 1
        while idx < end_idx:
            opname = instructions[idx].opname
            if opname in ("start_loop", "start_micro_loop"):
                depth += 1
            elif opname == "end_loop":
                depth -= 1
                if depth == 0:
                    return idx
            idx += 1
        raise ValueError("start_loop/start_micro_loop without matching end_loop")

    def _find_if_end(self, instructions: List["Instruction"], start_idx: int, end_idx: int) -> int:
        depth = 1
        idx = start_idx + 1
        while idx < end_idx:
            opname = instructions[idx].opname
            if opname == "start_if":
                depth += 1
            elif opname == "end_if":
                depth -= 1
                if depth == 0:
                    return idx
            idx += 1
        raise ValueError("start_if without matching end_if")

    def _execute_if_chain(self, instructions: List["Instruction"], start_idx: int, end_idx: int) -> int:
        if_end = self._find_if_end(instructions, start_idx, end_idx)
        segments: List[Tuple[int, int, int]] = []
        segment_header = start_idx
        segment_body_start = start_idx + 1
        nested_if = 0
        nested_loop = 0
        idx = start_idx + 1
        while idx < if_end:
            opname = instructions[idx].opname
            if opname in ("start_loop", "start_micro_loop"):
                nested_loop += 1
            elif opname == "end_loop":
                nested_loop -= 1
            elif opname == "start_if":
                nested_if += 1
            elif opname == "end_if":
                nested_if -= 1
            elif opname in ("start_elif", "start_else") and nested_if == 0 and nested_loop == 0:
                segments.append((segment_header, segment_body_start, idx))
                segment_header = idx
                segment_body_start = idx + 1
            idx += 1
        segments.append((segment_header, segment_body_start, if_end))

        for header_idx, body_start, body_end in segments:
            header_inst = instructions[header_idx]
            if header_inst.opname == "start_else":
                self._execute_block(instructions, body_start, body_end)
                break
            cond = header_inst.kwargs.get("cond")
            if self._resolve_bool(cond):
                self._execute_block(instructions, body_start, body_end)
                break
        return if_end + 1

    def _execute_inst(self, inst: "Instruction") -> None:
        opname = inst.opname
        if opname == "reset_cache":
            self._alloc_offsets = {key: 0 for key in self._alloc_offsets}
            self._local_slice_contexts = {}
            return
        if opname == "create_var":
            val = inst.kwargs.get("val")
            if not isinstance(val, Var):
                raise TypeError(f"create_var requires Var value, got: {type(val)}")
            raw_value = val.value
            if isinstance(raw_value, (int, float, bool)):
                self.var_values[val.name] = raw_value
            elif raw_value is None:
                self.var_values[val.name] = 0
            else:
                self.var_values[val.name] = self._resolve_scalar(raw_value)
            return
        if opname == "create_varlist":
            varlist = inst.kwargs.get("varlist")
            if not isinstance(varlist, VarList):
                raise TypeError(f"create_varlist requires VarList value, got: {type(varlist)}")
            self.varlist_lengths[varlist.name] = varlist.length
            for idx in range(varlist.length):
                self.var_values[f"{varlist.name}[{idx}]"] = 0
            return
        if opname == "GetValueFrom":
            self._handle_get_value_from(inst)
            return
        if opname == "SetValueTo":
            self._handle_set_value_to(inst)
            return
        if self._micro_runtime.handle_inst(inst):
            return
        if opname in (
            "GetCubeNum",
            "GetCubeIdx",
            "GetVecNum",
            "GetVecIdx",
            "GetSubBlockIdx",
            "CeilDiv",
            "Min",
            "Max",
            "var_mul",
            "var_div",
            "var_add",
            "var_sub",
            "var_mod",
            "var_assign",
            "scalar_sqrt",
            "Align8",
            "Align16",
            "Align32",
            "Align64",
            "Align128",
            "Align256",
        ):
            self._assign_var_op(inst)
            return
        if opname == "create_tensor":
            self._handle_create_tensor(inst)
            return
        if opname == "create_dbuf":
            self._handle_create_dbuf(inst)
            return
        if opname == "create_tbuf":
            self._handle_create_tbuf(inst)
            return
        if opname == "create_qbuf":
            self._handle_create_qbuf(inst)
            return
        if opname == "get_buf":
            self._handle_get_buf(inst)
            return
        if opname == "slice_tensor":
            self._handle_slice_tensor(inst)
            return
        if opname == "reinterpret":
            self._handle_reinterpret(inst)
            return
        if opname == "create_gm_tensor":
            self._handle_create_gm_tensor(inst)
            return
        if opname == "split_workspace":
            self._handle_split_workspace(inst)
            return
        if opname == "slice_gm_tensor":
            self._handle_slice_gm_tensor(inst)
            return
        if opname == "reshape_gm_tensor":
            self._handle_reshape_gm_tensor(inst)
            return
        if opname in ("create_sevent", "create_devent"):
            event_info = self._event_to_info(inst.kwargs.get("val", None))
            self._sync_tokens[self._event_sync_key(event_info)] = bool(event_info.get("preset", False))
            if bool(event_info.get("preset", False)) and self._trace_recorder is not None:
                token_count = 2 if opname == "create_devent" else 1
                self._trace_recorder.seed_local_preset_event(
                    entity="vec",
                    core_idx=self.core_idx,
                    sub_block_idx=self.sub_block_idx,
                    event_info=event_info,
                    token_count=token_count,
                )
            return
        if opname == "setflag":
            self._handle_setflag_main_loop(inst)
            return
        if opname == "waitflag":
            self._handle_waitflag_main_loop(inst)
            return
        if self._handle_crosscore_main_loop(inst):
            return
        if opname == "barrier" and self._pipe_name(inst.kwargs.get("pipe")) == str(Pipe.ALL):
            self._handle_barrier_all_main_loop()
            return
        if opname == "atomic_add":
            self.atomic_enabled = True
            self.atomic_mode = "add"
            return
        if opname == "atomic_max":
            self.atomic_enabled = True
            self.atomic_mode = "max"
            return
        if opname == "atomic_min":
            self.atomic_enabled = True
            self.atomic_mode = "min"
            return
        if opname == "set_atomic_type":
            dtype = inst.kwargs.get("dtype")
            if isinstance(dtype, DataTypeValue):
                self.atomic_dtype = dtype
                self.atomic_enabled = True
            return
        if opname == "atomic_end":
            self.atomic_enabled = False
            self.atomic_dtype = None
            self.atomic_mode = None
            return
        if opname in (
            "gm_to_ub_pad",
            "ub_to_gm_pad",
            "ub_to_ub",
            "ub_to_l1_nd2nz",
            "ub_to_l1_nz",
            "exp",
            "ln",
            "abs",
            "rec",
            "sqrt",
            "rsqrt",
            "vnot",
            "relu",
            "add",
            "sub",
            "mul",
            "div",
            "vmax",
            "vmin",
            "vand",
            "vor",
            "muladddst",
            "adds",
            "muls",
            "vmaxs",
            "vmins",
            "lrelu",
            "axpy",
            "dup",
            "brcb",
            "cast",
            "cmax",
            "cmin",
            "cadd",
            "cgmax",
            "cgmin",
            "cgadd",
            "cpadd",
            "gather",
            "scatter",
            "compare",
            "compare_scalar",
            "select",
            "set_mask",
            "reset_mask",
            "sort32",
            "mergesort4",
            "mergesort_2seq",
            "call_micro",
            "event_set",
            "event_wait",
            "event_setall",
            "event_release",
            "vec_ready",
            "wait_cube",
            "allvec_ready",
            "allvec_wait",
            "barrier",
        ):
            self._dispatch_to_pipe(inst)
            return
        if opname == "sim_dump_tensor":
            pipe_name = self._pipe_name(inst.kwargs.get("pipe"))
            if pipe_name == "":
                pipe_name = str(Pipe.S)
            if pipe_name == str(Pipe.S):
                self._execute_sim_dump_tensor_main_loop(inst)
            else:
                dispatched = self._dispatch_to_pipe(inst)
                if not dispatched:
                    raise ValueError(
                        f"sim_dump_tensor has unsupported pipe on vec simulator: {pipe_name}"
                    )
            return
        if opname == "sim_print":
            pipe_name = self._pipe_name(inst.kwargs.get("pipe"))
            if pipe_name == "":
                pipe_name = str(Pipe.S)
            if pipe_name == str(Pipe.S):
                raw_payload = inst.kwargs.get("payload", [])
                if not isinstance(raw_payload, (list, tuple)):
                    raise TypeError(f"sim_print payload must be list/tuple, got: {type(raw_payload)}")
                payload = [self._resolve_print_item(item) for item in raw_payload]
                self._log_sim_print(pipe_name, payload)
            else:
                dispatched = self._dispatch_to_pipe(inst)
                if not dispatched:
                    raw_payload = inst.kwargs.get("payload", [])
                    if not isinstance(raw_payload, (list, tuple)):
                        raise TypeError(f"sim_print payload must be list/tuple, got: {type(raw_payload)}")
                    payload = [self._resolve_print_item(item) for item in raw_payload]
                    self._log_sim_print(pipe_name, payload)
            return
        if opname == "inline":
            return
        if opname == "clean_dcache":
            return
        if opname == "kernel_dump_tensor":
            return
        if opname == "kernel_print":
            return
        if opname in ("start_auto_sync", "end_auto_sync"):
            return

    def _execute_block(self, instructions: List["Instruction"], start_idx: int, end_idx: int) -> None:
        idx = start_idx
        while idx < end_idx:
            inst = instructions[idx]
            opname = inst.opname
            if opname == "break_loop":
                raise _BreakSignal()
            if opname == "continue_loop":
                raise _ContinueSignal()
            if opname in ("start_loop", "start_micro_loop"):
                loop_end = self._find_loop_end(instructions, idx, end_idx)
                loop_var = inst.kwargs.get("var")
                if not isinstance(loop_var, Var):
                    raise TypeError(f"{opname} requires Var loop variable, got: {type(loop_var)}")
                start = self._resolve_int(inst.kwargs.get("start"), opname + " start")
                stop = self._resolve_int(inst.kwargs.get("stop"), opname + " stop")
                step = self._resolve_int(inst.kwargs.get("step"), opname + " step")
                if step == 0:
                    raise ValueError(opname + " step cannot be zero")
                for value in range(start, stop, step):
                    self.var_values[loop_var.name] = value
                    try:
                        self._execute_block(instructions, idx + 1, loop_end)
                    except _ContinueSignal:
                        continue
                    except _BreakSignal:
                        break
                idx = loop_end + 1
                continue
            if opname == "end_loop":
                return
            if opname == "start_if":
                idx = self._execute_if_chain(instructions, idx, end_idx)
                continue
            if opname in ("start_elif", "start_else", "end_if"):
                return
            self._execute_inst(inst)
            idx += 1

    def run(
        self,
        instructions: List["Instruction"],
        bound_args: Optional[Dict[str, Any]] = None,
        micro_defs: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.var_values = {}
        self.varlist_lengths = {}
        self.buffer_views = {}
        self.gm_views = {}
        self._local_slice_contexts = {}
        self._micro_runtime.reset(micro_defs)
        self._alloc_offsets = {key: 0 for key in self._alloc_offsets}
        self._dispatch_seq = 0
        self.atomic_enabled = False
        self.atomic_dtype = None
        self.atomic_mode = None
        self.vector_mask.fill_(1)
        self._sync_tokens = {}
        self._has_allcore_ops = any(
            inst.opname in ("allvec_ready", "allvec_wait") for inst in instructions
        )
        self._clear_pipes()
        self._reset_pipe_progress()
        self._seed_bound_args(bound_args)
        self._seed_var_values(instructions)
        self._execute_block(instructions, 0, len(instructions))
        self._execute_pipes()

    def _sync_wait_timeout_s(self) -> float:
        if self._has_allcore_ops:
            return self._allcore_wait_timeout_s
        return self._crosscore_wait_timeout_s
