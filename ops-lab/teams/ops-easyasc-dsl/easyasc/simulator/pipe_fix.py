# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from typing import Any, Callable, Optional

import torch

from .pipe_base import PipeBase, SimInstruction, _SIM_LOGGER
from .shared.layout_helpers import (
    align16,
    decode_nz_to_nd,
    encode_nd_to_nz,
    gather_strided_region,
    scatter_strided_region,
)


class FIXPipe(PipeBase):
    pipe_name = "FIX"

    def __init__(
        self,
        core_idx: int,
        l0c_to_ub_publisher: Optional[Callable[[str, int, torch.Tensor, int], None]] = None,
        atomic_lock: Optional[Any] = None,
    ) -> None:
        super().__init__(core_idx)
        self._l0c_to_ub_publisher = l0c_to_ub_publisher
        self._atomic_lock = atomic_lock

    @staticmethod
    def _resolve_int(value: Any, label: str) -> int:
        if isinstance(value, bool):
            return int(value)
        if not isinstance(value, (int, float)):
            raise TypeError(f"{label} must resolve to int/float, got: {type(value)}")
        return int(value)

    @staticmethod
    def _align16(value: int) -> int:
        return align16(value)

    @staticmethod
    def _decode_nz_to_nd(
        src_flat: torch.Tensor,
        m_rows: int,
        n_cols: int,
        src_stride_m: int,
        c0: int,
    ) -> torch.Tensor:
        return decode_nz_to_nd(src_flat, m_rows, n_cols, src_stride_m, c0)

    @staticmethod
    def _encode_nd_to_nz(
        logical: torch.Tensor,
        dst_flat: torch.Tensor,
        m_rows: int,
        n_cols: int,
        dst_stride_m: int,
        c0: int,
    ) -> None:
        encode_nd_to_nz(logical, dst_flat, m_rows, n_cols, dst_stride_m, c0)

    @staticmethod
    def _choose_atomic_compute_dtype(dtype: torch.dtype) -> torch.dtype:
        if dtype in (torch.float16, torch.bfloat16):
            return torch.float32
        if dtype in (torch.int8, torch.uint8, torch.int16):
            return torch.int32
        return dtype

    @staticmethod
    def _clamp_relu(tensor: torch.Tensor) -> torch.Tensor:
        if tensor.numel() == 0:
            return tensor
        return torch.clamp(tensor, min=0)

    @staticmethod
    def _resolve_dual_mode(value: Any, label: str) -> int:
        if isinstance(value, bool):
            out = int(value)
        elif isinstance(value, (int, float)):
            out = int(value)
        else:
            raise TypeError(f"{label} must resolve to int/float, got: {type(value)}")
        if out not in (0, 1, 2):
            raise ValueError(f"{label} must be 0(SINGLE), 1(SPLITM), or 2(SPLITN), got: {out}")
        return out

    @staticmethod
    def _gather_strided_region(flat: torch.Tensor, rows: int, cols: int, stride: int) -> torch.Tensor:
        return gather_strided_region(flat, rows, cols, stride)

    @staticmethod
    def _scatter_strided_region(flat: torch.Tensor, values: torch.Tensor, stride: int) -> None:
        scatter_strided_region(flat, values, stride)

    @staticmethod
    def _apply_atomic_op(
        dst_region: torch.Tensor,
        src_region: torch.Tensor,
        mode: str,
    ) -> torch.Tensor:
        if mode == "add":
            return dst_region.add(src_region)
        if mode == "max":
            return torch.maximum(dst_region, src_region)
        if mode == "min":
            return torch.minimum(dst_region, src_region)
        raise ValueError(f"unsupported atomic mode for l0c_to_gm_nz2nd: {mode}")

    def _execute_l0c_to_gm_nz2nd(self, instruction: SimInstruction) -> None:
        dst = instruction.tensors.get("dst")
        src = instruction.tensors.get("src")
        if not isinstance(dst, torch.Tensor):
            raise TypeError(f"l0c_to_gm_nz2nd requires dst tensor view, got: {type(dst)}")
        if not isinstance(src, torch.Tensor):
            raise TypeError(f"l0c_to_gm_nz2nd requires src tensor view, got: {type(src)}")
        if dst.dim() != 1:
            raise ValueError(f"l0c_to_gm_nz2nd dst must be 1D pointer view, got dim={dst.dim()}")
        if src.dim() != 1:
            raise ValueError(f"l0c_to_gm_nz2nd src must be 1D pointer view, got dim={src.dim()}")

        m = self._resolve_int(instruction.args.get("M"), "l0c_to_gm_nz2nd M")
        n = self._resolve_int(instruction.args.get("N"), "l0c_to_gm_nz2nd N")
        n_dst = self._resolve_int(instruction.args.get("N_dst"), "l0c_to_gm_nz2nd N_dst")
        m_src = self._resolve_int(instruction.args.get("M_src"), "l0c_to_gm_nz2nd M_src")
        relu = bool(instruction.args.get("relu", False))
        if m < 0 or n < 0 or n_dst < 0 or m_src < 0:
            raise ValueError(
                "l0c_to_gm_nz2nd requires non-negative M/N/N_dst/M_src, got: "
                f"M={m}, N={n}, N_dst={n_dst}, M_src={m_src}"
            )
        if m > m_src:
            raise ValueError(f"l0c_to_gm_nz2nd M={m} cannot exceed M_src={m_src}")
        if n > n_dst:
            raise ValueError(f"l0c_to_gm_nz2nd N={n} cannot exceed N_dst={n_dst}")

        elem_size = int(src.element_size())
        if elem_size <= 0:
            raise ValueError(
                "l0c_to_gm_nz2nd unsupported src element size for fixed C0=16 layout: "
                f"{elem_size} bytes"
            )
        c0 = 16
        src_stride_m = self._align16(m_src)
        src_needed = ((n + c0 - 1) // c0) * src_stride_m * c0
        src_flat = src.reshape(-1)
        if src_needed > int(src_flat.numel()):
            raise MemoryError(
                "l0c_to_gm_nz2nd source view is too small for NZ layout: "
                f"need={src_needed}, have={int(src_flat.numel())}, "
                f"M_src={m_src}, N={n}, C0={c0}, aligned_M_src={src_stride_m}"
            )
        dst_flat = dst.reshape(-1)
        dst_need = 0
        if m > 0 and n > 0:
            dst_need = (m - 1) * n_dst + n
        if dst_need > int(dst_flat.numel()):
            raise MemoryError(
                "l0c_to_gm_nz2nd destination pointer region is too small: "
                f"need={dst_need}, have={int(dst_flat.numel())}, M={m}, N={n}, N_dst={n_dst}"
            )

        logical = self._decode_nz_to_nd(src_flat, m, n, src_stride_m, c0).to(dst.dtype)
        if relu:
            logical = self._clamp_relu(logical)
        if m == 0 or n == 0:
            return

        atomic_enabled = bool(instruction.atomic_enabled)
        if atomic_enabled:
            dst_dtype = instruction.tensor_dtypes.get("dst")
            atomic_dtype = instruction.atomic_dtype
            atomic_mode = instruction.atomic_mode
            if not isinstance(atomic_mode, str) or atomic_mode == "":
                atomic_mode = "add"
                _SIM_LOGGER.warning(
                    f"[cube][core={self.core_idx}][pipe={self.pipe_name}] "
                    "atomic mode missing for l0c_to_gm_nz2nd, defaulting to add"
                )
            if (
                isinstance(dst_dtype, str)
                and isinstance(atomic_dtype, str)
                and dst_dtype != atomic_dtype
            ):
                _SIM_LOGGER.warning(
                    f"[cube][core={self.core_idx}][pipe={self.pipe_name}] "
                    f"atomic dtype mismatch for l0c_to_gm_nz2nd: dst={dst_dtype}, atomic={atomic_dtype}"
                )
            lock = self._atomic_lock
            if lock is None:
                dst_region = self._gather_strided_region(dst_flat, m, n, n_dst)
                compute_dtype = self._choose_atomic_compute_dtype(dst_region.dtype)
                updated = self._apply_atomic_op(
                    dst_region.to(compute_dtype),
                    logical.to(compute_dtype),
                    atomic_mode,
                ).to(dst_region.dtype)
                self._scatter_strided_region(dst_flat, updated, n_dst)
            else:
                with lock:
                    dst_region = self._gather_strided_region(dst_flat, m, n, n_dst)
                    compute_dtype = self._choose_atomic_compute_dtype(dst_region.dtype)
                    updated = self._apply_atomic_op(
                        dst_region.to(compute_dtype),
                        logical.to(compute_dtype),
                        atomic_mode,
                    ).to(dst_region.dtype)
                    self._scatter_strided_region(dst_flat, updated, n_dst)
            return

        self._scatter_strided_region(dst_flat, logical, n_dst)

    def _execute_l0c_to_l1(self, instruction: SimInstruction) -> None:
        dst = instruction.tensors.get("dst")
        src = instruction.tensors.get("src")
        if not isinstance(dst, torch.Tensor):
            raise TypeError(f"l0c_to_l1 requires dst tensor view, got: {type(dst)}")
        if not isinstance(src, torch.Tensor):
            raise TypeError(f"l0c_to_l1 requires src tensor view, got: {type(src)}")
        if dst.dim() != 1:
            raise ValueError(f"l0c_to_l1 dst must be 1D pointer view, got dim={dst.dim()}")
        if src.dim() != 1:
            raise ValueError(f"l0c_to_l1 src must be 1D pointer view, got dim={src.dim()}")
        if not dst.is_contiguous():
            raise ValueError("l0c_to_l1 requires contiguous dst tensor view in simulator")
        if not src.is_contiguous():
            raise ValueError("l0c_to_l1 requires contiguous src tensor view in simulator")

        m = self._resolve_int(instruction.args.get("M"), "l0c_to_l1 M")
        n = self._resolve_int(instruction.args.get("N"), "l0c_to_l1 N")
        m_dst = self._resolve_int(instruction.args.get("M_dst"), "l0c_to_l1 M_dst")
        m_src = self._resolve_int(instruction.args.get("M_src"), "l0c_to_l1 M_src")
        relu = bool(instruction.args.get("relu", False))

        if m < 0 or n < 0 or m_dst < 0 or m_src < 0:
            raise ValueError(
                "l0c_to_l1 requires non-negative M/N/M_dst/M_src, got: "
                f"M={m}, N={n}, M_dst={m_dst}, M_src={m_src}"
            )
        if m > m_src:
            raise ValueError(f"l0c_to_l1 M={m} cannot exceed M_src={m_src}")
        if m > m_dst:
            raise ValueError(f"l0c_to_l1 M={m} cannot exceed M_dst={m_dst}")

        elem_size_src = int(src.element_size())
        if elem_size_src <= 0:
            raise ValueError(
                "l0c_to_l1 unsupported src element size for fixed L0C C0=16 layout: "
                f"{elem_size_src} bytes"
            )
        c0_src = 16
        src_stride_m = self._align16(m_src)
        src_needed = ((n + c0_src - 1) // c0_src) * src_stride_m * c0_src
        src_flat = src.reshape(-1)
        if src_needed > int(src_flat.numel()):
            raise MemoryError(
                "l0c_to_l1 source view is too small for L0C NZ layout: "
                f"need={src_needed}, have={int(src_flat.numel())}, "
                f"M_src={m_src}, N={n}, C0={c0_src}, aligned_M_src={src_stride_m}"
            )

        elem_size_dst = int(dst.element_size())
        if elem_size_dst <= 0 or (32 % elem_size_dst) != 0:
            raise ValueError(
                "l0c_to_l1 unsupported dst element size for L1 C0 layout: "
                f"{elem_size_dst} bytes"
            )
        c0_dst = 32 // elem_size_dst
        dst_stride_m = self._align16(m_dst)
        dst_needed = ((n + c0_dst - 1) // c0_dst) * dst_stride_m * c0_dst
        dst_flat = dst.reshape(-1)
        if dst_needed > int(dst_flat.numel()):
            raise MemoryError(
                "l0c_to_l1 destination view is too small for L1 NZ layout: "
                f"need={dst_needed}, have={int(dst_flat.numel())}, "
                f"M_dst={m_dst}, N={n}, C0={c0_dst}, aligned_M_dst={dst_stride_m}"
            )

        dst_flat.zero_()
        if m == 0 or n == 0:
            return

        logical = self._decode_nz_to_nd(src_flat, m, n, src_stride_m, c0_src).to(dst.dtype)
        if relu:
            logical = self._clamp_relu(logical)
        self._encode_nd_to_nz(logical, dst_flat, m, n, dst_stride_m, c0_dst)

    def _publish_l0c_to_ub_payload(
        self,
        dst_name: str,
        lane: int,
        payload: torch.Tensor,
        slot_idx: int = -1,
    ) -> None:
        if not isinstance(dst_name, str) or dst_name == "":
            raise TypeError(f"l0c_to_ub requires non-empty dst_name, got: {dst_name}")
        if not isinstance(lane, int):
            raise TypeError(f"l0c_to_ub lane must be int, got: {type(lane)}")
        if lane not in (0, 1):
            raise ValueError(f"l0c_to_ub lane must be 0 or 1, got: {lane}")
        if not isinstance(slot_idx, int):
            raise TypeError(f"l0c_to_ub slot_idx must be int, got: {type(slot_idx)}")
        if not isinstance(payload, torch.Tensor):
            raise TypeError(f"l0c_to_ub payload must be torch.Tensor, got: {type(payload)}")
        if not callable(self._l0c_to_ub_publisher):
            raise RuntimeError("l0c_to_ub publisher is not configured in FIX simulator pipe")
        self._l0c_to_ub_publisher(dst_name, lane, payload, slot_idx)

    def _execute_l0c_to_ub(self, instruction: SimInstruction) -> None:
        dst = instruction.tensors.get("dst")
        src = instruction.tensors.get("src")
        if not isinstance(dst, torch.Tensor):
            raise TypeError(f"l0c_to_ub requires dst tensor view, got: {type(dst)}")
        if not isinstance(src, torch.Tensor):
            raise TypeError(f"l0c_to_ub requires src tensor view, got: {type(src)}")
        if dst.dim() != 1:
            raise ValueError(f"l0c_to_ub dst must be 1D pointer view, got dim={dst.dim()}")
        if src.dim() != 1:
            raise ValueError(f"l0c_to_ub src must be 1D pointer view, got dim={src.dim()}")
        if not dst.is_contiguous():
            raise ValueError("l0c_to_ub requires contiguous dst tensor view in simulator")
        if not src.is_contiguous():
            raise ValueError("l0c_to_ub requires contiguous src tensor view in simulator")

        m = self._resolve_int(instruction.args.get("M"), "l0c_to_ub M")
        n = self._resolve_int(instruction.args.get("N"), "l0c_to_ub N")
        n_dst = self._resolve_int(instruction.args.get("N_dst"), "l0c_to_ub N_dst")
        m_src = self._resolve_int(instruction.args.get("M_src"), "l0c_to_ub M_src")
        dual_mode = self._resolve_dual_mode(instruction.args.get("dual_mode"), "l0c_to_ub dual_mode")
        sub_block_id = self._resolve_int(instruction.args.get("sub_block_id"), "l0c_to_ub sub_block_id")
        relu = bool(instruction.args.get("relu", False))

        if m < 0 or n < 0 or n_dst < 0 or m_src < 0:
            raise ValueError(
                "l0c_to_ub requires non-negative M/N/N_dst/M_src, got: "
                f"M={m}, N={n}, N_dst={n_dst}, M_src={m_src}"
            )
        if m > m_src:
            raise ValueError(f"l0c_to_ub M={m} cannot exceed M_src={m_src}")
        if n > n_dst:
            raise ValueError(f"l0c_to_ub N={n} cannot exceed N_dst={n_dst}")
        if sub_block_id not in (0, 1):
            raise ValueError(f"l0c_to_ub sub_block_id must be 0 or 1, got: {sub_block_id}")

        elem_size = int(src.element_size())
        if elem_size <= 0:
            raise ValueError(
                "l0c_to_ub unsupported src element size for fixed C0=16 layout: "
                f"{elem_size} bytes"
            )
        c0 = 16
        src_stride_m = self._align16(m_src)
        src_needed = ((n + c0 - 1) // c0) * src_stride_m * c0
        src_flat = src.reshape(-1)
        if src_needed > int(src_flat.numel()):
            raise MemoryError(
                "l0c_to_ub source view is too small for NZ layout: "
                f"need={src_needed}, have={int(src_flat.numel())}, "
                f"M_src={m_src}, N={n}, C0={c0}, aligned_M_src={src_stride_m}"
            )

        logical = self._decode_nz_to_nd(src_flat, m, n, src_stride_m, c0).to(dst.dtype)
        if relu:
            logical = self._clamp_relu(logical)

        if dual_mode == 0:
            required = m * n
            if required > int(dst.numel()):
                raise MemoryError(
                    "l0c_to_ub SINGLE mode destination pointer region is too small: "
                    f"need={required}, have={int(dst.numel())}, M={m}, N={n}"
                )
            self._publish_l0c_to_ub_payload(
                str(instruction.args.get("dst_name", "")),
                sub_block_id,
                logical.contiguous().view(-1),
                self._resolve_int(instruction.args.get("dst_slot_idx", -1), "l0c_to_ub dst_slot_idx"),
            )
            return

        if dual_mode == 1:
            if m % 2 != 0:
                raise ValueError(f"l0c_to_ub SPLITM mode requires even M, got: {m}")
            half_m = m // 2
            required = half_m * n
            if required > int(dst.numel()):
                raise MemoryError(
                    "l0c_to_ub SPLITM mode destination pointer region is too small: "
                    f"need={required}, have={int(dst.numel())}, M={m}, N={n}"
                )
            self._publish_l0c_to_ub_payload(
                str(instruction.args.get("dst_name", "")),
                0,
                logical[:half_m, :].contiguous().view(-1),
                self._resolve_int(instruction.args.get("dst_slot_idx", -1), "l0c_to_ub dst_slot_idx"),
            )
            self._publish_l0c_to_ub_payload(
                str(instruction.args.get("dst_name", "")),
                1,
                logical[half_m:, :].contiguous().view(-1),
                self._resolve_int(instruction.args.get("dst_slot_idx", -1), "l0c_to_ub dst_slot_idx"),
            )
            return

        if n % 2 != 0:
            raise ValueError(f"l0c_to_ub SPLITN mode requires even N, got: {n}")
        half_n = n // 2
        required = m * half_n
        if required > int(dst.numel()):
            raise MemoryError(
                "l0c_to_ub SPLITN mode destination pointer region is too small: "
                f"need={required}, have={int(dst.numel())}, M={m}, N={n}"
            )
        self._publish_l0c_to_ub_payload(
            str(instruction.args.get("dst_name", "")),
            0,
            logical[:, :half_n].contiguous().view(-1),
            self._resolve_int(instruction.args.get("dst_slot_idx", -1), "l0c_to_ub dst_slot_idx"),
        )
        self._publish_l0c_to_ub_payload(
            str(instruction.args.get("dst_name", "")),
            1,
            logical[:, half_n:].contiguous().view(-1),
            self._resolve_int(instruction.args.get("dst_slot_idx", -1), "l0c_to_ub dst_slot_idx"),
        )

    def execute_instruction(self, instruction: SimInstruction) -> None:
        if instruction.opname == "l0c_to_gm_nz2nd":
            self._execute_l0c_to_gm_nz2nd(instruction)
            return
        if instruction.opname == "l0c_to_l1":
            self._execute_l0c_to_l1(instruction)
            return
        if instruction.opname == "l0c_to_ub":
            self._execute_l0c_to_ub(instruction)
            return
        super().execute_instruction(instruction)
