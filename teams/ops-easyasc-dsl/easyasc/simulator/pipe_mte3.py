# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from typing import Any, Optional

import torch

from .pipe_base import PipeBase, SimInstruction, _SIM_LOGGER
from .shared.layout_helpers import align16, align32, resolve_ub_to_l1_dst_need
from .shared.runtime_helpers import linear_view_from_pointer


class MTE3Pipe(PipeBase):
    pipe_name = "MTE3"

    def __init__(self, core_idx: int, atomic_lock: Optional[Any] = None) -> None:
        super().__init__(core_idx)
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
    def _align32(value: int) -> int:
        return align32(value)

    @staticmethod
    def _linear_view_from_pointer(tensor: torch.Tensor) -> torch.Tensor:
        return linear_view_from_pointer(tensor)

    @staticmethod
    def _choose_atomic_compute_dtype(dtype: torch.dtype) -> torch.dtype:
        if dtype in (torch.float16, torch.bfloat16):
            return torch.float32
        if dtype in (torch.int8, torch.uint8, torch.int16):
            return torch.int32
        return dtype

    @staticmethod
    def _apply_atomic_op(dst_region: torch.Tensor, src_region: torch.Tensor, mode: str) -> torch.Tensor:
        if mode == "add":
            return dst_region.add(src_region)
        if mode == "max":
            return torch.maximum(dst_region, src_region)
        if mode == "min":
            return torch.minimum(dst_region, src_region)
        raise ValueError(f"unsupported atomic mode for ub_to_gm_pad: {mode}")

    def _execute_ub_to_gm_pad(self, instruction: SimInstruction) -> None:
        dst = instruction.tensors.get("dst")
        src = instruction.tensors.get("src")
        if not isinstance(dst, torch.Tensor):
            raise TypeError(f"ub_to_gm_pad requires dst tensor view, got: {type(dst)}")
        if not isinstance(src, torch.Tensor):
            raise TypeError(f"ub_to_gm_pad requires src tensor view, got: {type(src)}")
        if dst.dim() != 1:
            raise ValueError(f"ub_to_gm_pad dst must be 1D pointer view, got dim={dst.dim()}")
        if src.dim() != 1:
            raise ValueError(f"ub_to_gm_pad src must be 1D pointer view, got dim={src.dim()}")

        n_burst = self._resolve_int(instruction.args.get("n_burst"), "ub_to_gm_pad n_burst")
        burst_len_byte = self._resolve_int(
            instruction.args.get("burst_len_byte"), "ub_to_gm_pad burst_len_byte"
        )
        dst_stride_byte = self._resolve_int(
            instruction.args.get("dst_stride_byte"), "ub_to_gm_pad dst_stride_byte"
        )
        src_stride = self._resolve_int(instruction.args.get("src_stride"), "ub_to_gm_pad src_stride")
        if n_burst < 0 or burst_len_byte < 0 or dst_stride_byte < 0 or src_stride < 0:
            raise ValueError(
                "ub_to_gm_pad requires non-negative n_burst/burst_len_byte/dst_stride_byte/src_stride, "
                f"got n_burst={n_burst}, burst_len_byte={burst_len_byte}, "
                f"dst_stride_byte={dst_stride_byte}, src_stride={src_stride}"
            )
        if int(src.element_size()) != int(dst.element_size()):
            raise ValueError(
                "ub_to_gm_pad requires src/dst tensor views with identical element size, got "
                f"src={int(src.element_size())}, dst={int(dst.element_size())}"
            )
        # For DataCopyPad UB->GM, local stride is counted in 32-byte blocks
        # after the aligned block footprint.
        src_stride_byte = src_stride * 32
        aligned_burst_len_byte = self._align32(burst_len_byte)

        src_bytes = self._linear_view_from_pointer(src).view(torch.uint8)
        dst_bytes = self._linear_view_from_pointer(dst).view(torch.uint8)
        src_step = aligned_burst_len_byte + src_stride_byte
        dst_step = burst_len_byte + dst_stride_byte

        src_need = 0
        dst_need = 0
        if n_burst > 0:
            src_need = (n_burst - 1) * src_step + burst_len_byte
            dst_need = (n_burst - 1) * dst_step + burst_len_byte
        if src_need > int(src_bytes.numel()):
            raise MemoryError(
                "ub_to_gm_pad source view is too small: "
                f"need={src_need} bytes, have={int(src_bytes.numel())} bytes"
            )
        if dst_need > int(dst_bytes.numel()):
            raise MemoryError(
                "ub_to_gm_pad destination view is too small: "
                f"need={dst_need} bytes, have={int(dst_bytes.numel())} bytes"
            )
        if n_burst == 0 or burst_len_byte == 0:
            return

        atomic_enabled = bool(instruction.atomic_enabled)
        if atomic_enabled:
            dst_dtype = instruction.tensor_dtypes.get("dst")
            atomic_dtype = instruction.atomic_dtype
            atomic_mode = instruction.atomic_mode
            if not isinstance(atomic_mode, str) or atomic_mode == "":
                atomic_mode = "add"
                _SIM_LOGGER.warning(
                    f"[vec][core={self.core_idx}][pipe={self.pipe_name}] "
                    "atomic mode missing for ub_to_gm_pad, defaulting to add"
                )
            if (
                isinstance(dst_dtype, str)
                and isinstance(atomic_dtype, str)
                and dst_dtype != atomic_dtype
            ):
                _SIM_LOGGER.warning(
                    f"[vec][core={self.core_idx}][pipe={self.pipe_name}] "
                    f"atomic dtype mismatch for ub_to_gm_pad: dst={dst_dtype}, atomic={atomic_dtype}"
                )

            elem_size = int(src.element_size())
            if (burst_len_byte % elem_size) != 0:
                raise ValueError(
                    "ub_to_gm_pad atomic path requires burst_len_byte aligned to element size, got: "
                    f"burst_len_byte={burst_len_byte}, element_size={elem_size}"
                )
            if (dst_stride_byte % elem_size) != 0:
                raise ValueError(
                    "ub_to_gm_pad atomic path requires dst_stride_byte aligned to element size, got: "
                    f"dst_stride_byte={dst_stride_byte}, element_size={elem_size}"
                )
            if (src_stride_byte % elem_size) != 0:
                raise ValueError(
                    "ub_to_gm_pad atomic path requires source stride aligned to element size, got: "
                    f"src_stride_byte={src_stride_byte}, element_size={elem_size}"
                )
            if (src_step % elem_size) != 0:
                raise ValueError(
                    "ub_to_gm_pad atomic path requires src step aligned to element size, got: "
                    f"src_step={src_step}, element_size={elem_size}"
                )
            if (dst_step % elem_size) != 0:
                raise ValueError(
                    "ub_to_gm_pad atomic path requires dst step aligned to element size, got: "
                    f"dst_step={dst_step}, element_size={elem_size}"
                )

            src_linear = self._linear_view_from_pointer(src)
            dst_linear = self._linear_view_from_pointer(dst)
            elems_per_burst = burst_len_byte // elem_size
            src_step_elem = src_step // elem_size
            dst_step_elem = dst_step // elem_size
            compute_dtype = self._choose_atomic_compute_dtype(dst_linear.dtype)

            lock = self._atomic_lock
            if lock is None:
                for burst_idx in range(n_burst):
                    src_begin_elem = burst_idx * src_step_elem
                    dst_begin_elem = burst_idx * dst_step_elem
                    src_slice = src_linear[src_begin_elem : src_begin_elem + elems_per_burst]
                    dst_slice = dst_linear[dst_begin_elem : dst_begin_elem + elems_per_burst]
                    updated = self._apply_atomic_op(
                        dst_slice.to(compute_dtype),
                        src_slice.to(compute_dtype),
                        atomic_mode,
                    ).to(dst_slice.dtype)
                    dst_slice.copy_(updated)
            else:
                with lock:
                    for burst_idx in range(n_burst):
                        src_begin_elem = burst_idx * src_step_elem
                        dst_begin_elem = burst_idx * dst_step_elem
                        src_slice = src_linear[src_begin_elem : src_begin_elem + elems_per_burst]
                        dst_slice = dst_linear[dst_begin_elem : dst_begin_elem + elems_per_burst]
                        updated = self._apply_atomic_op(
                            dst_slice.to(compute_dtype),
                            src_slice.to(compute_dtype),
                            atomic_mode,
                        ).to(dst_slice.dtype)
                        dst_slice.copy_(updated)
            return

        for burst_idx in range(n_burst):
            src_begin = burst_idx * src_step
            dst_begin = burst_idx * dst_step
            dst_bytes[dst_begin : dst_begin + burst_len_byte].copy_(
                src_bytes[src_begin : src_begin + burst_len_byte]
            )

    def _execute_ub_to_l1_nd2nz(self, instruction: SimInstruction) -> None:
        dst = instruction.tensors.get("dst")
        src = instruction.tensors.get("src")
        if not isinstance(dst, torch.Tensor):
            raise TypeError(f"ub_to_l1_nd2nz requires dst tensor view, got: {type(dst)}")
        if not isinstance(src, torch.Tensor):
            raise TypeError(f"ub_to_l1_nd2nz requires src tensor view, got: {type(src)}")
        if dst.dim() != 1:
            raise ValueError(
                f"ub_to_l1_nd2nz dst must be 1D pointer view, got dim={dst.dim()}"
            )
        if src.dim() != 1:
            raise ValueError(f"ub_to_l1_nd2nz src must be 1D pointer view, got dim={src.dim()}")

        m_dst = self._resolve_int(instruction.args.get("m_dst"), "ub_to_l1_nd2nz m_dst")
        n_dst = self._resolve_int(instruction.args.get("n_dst"), "ub_to_l1_nd2nz n_dst")
        m_src = self._resolve_int(instruction.args.get("m_src"), "ub_to_l1_nd2nz m_src")
        n_src = self._resolve_int(instruction.args.get("n_src"), "ub_to_l1_nd2nz n_src")
        if m_dst < 0 or n_dst < 0 or m_src < 0 or n_src < 0:
            raise ValueError(
                "ub_to_l1_nd2nz requires non-negative m_dst/n_dst/m_src/n_src, got: "
                f"m_dst={m_dst}, n_dst={n_dst}, m_src={m_src}, n_src={n_src}"
            )
        if m_src > m_dst:
            raise ValueError(f"ub_to_l1_nd2nz m_src={m_src} cannot exceed m_dst={m_dst}")
        if n_src > n_dst:
            raise ValueError(f"ub_to_l1_nd2nz n_src={n_src} cannot exceed n_dst={n_dst}")

        if int(src.element_size()) != int(dst.element_size()):
            raise ValueError(
                "ub_to_l1_nd2nz requires src/dst tensor views with identical element size, got "
                f"src={int(src.element_size())}, dst={int(dst.element_size())}"
            )
        elem_size = int(dst.element_size())
        if elem_size <= 0 or (32 % elem_size) != 0:
            raise ValueError(
                "ub_to_l1_nd2nz unsupported dst element size for C0=32-byte layout: "
                f"{elem_size} bytes"
            )
        c0 = 32 // elem_size
        dst_stride_m = self._align16(m_dst)
        block_count = (n_src + c0 - 1) // c0
        if m_src == 0 or n_src == 0:
            return

        src_linear = self._linear_view_from_pointer(src)
        dst_linear = self._linear_view_from_pointer(dst)
        src_have = int(src_linear.numel())
        dst_have = int(dst_linear.numel())
        src_need = m_src * n_src
        if src_need > src_have:
            raise MemoryError(
                "ub_to_l1_nd2nz source pointer region is too small: "
                f"need={src_need}, have={src_have}, m_src={m_src}, n_src={n_src}"
            )
        dst_need = resolve_ub_to_l1_dst_need(
            n_src=n_src,
            c0=c0,
            dst_stride_m=dst_stride_m,
            m_src=m_src,
        )
        if dst_need > dst_have:
            raise MemoryError(
                "ub_to_l1_nd2nz destination pointer region is too small: "
                f"need={dst_need}, have={dst_have}, m_dst={m_dst}, n_src={n_src}, "
                f"C0={c0}, aligned_m_dst={dst_stride_m}"
            )

        src_2d = src_linear[:src_need].reshape(m_src, n_src)
        dst_panel = dst_linear[: block_count * dst_stride_m * c0].reshape(block_count, dst_stride_m, c0)

        full_blocks = n_src // c0
        if full_blocks > 0:
            src_full = src_2d[:, : full_blocks * c0].reshape(m_src, full_blocks, c0).permute(1, 0, 2)
            dst_panel[:full_blocks, :m_src, :].copy_(src_full)

        tail = n_src - full_blocks * c0
        if tail > 0:
            src_col = full_blocks * c0
            dst_panel[full_blocks, :m_src, :tail].copy_(src_2d[:, src_col : src_col + tail])

    def _execute_ub_to_l1_nz(self, instruction: SimInstruction) -> None:
        dst = instruction.tensors.get("dst")
        src = instruction.tensors.get("src")
        if not isinstance(dst, torch.Tensor):
            raise TypeError(f"ub_to_l1_nz requires dst tensor view, got: {type(dst)}")
        if not isinstance(src, torch.Tensor):
            raise TypeError(f"ub_to_l1_nz requires src tensor view, got: {type(src)}")
        if dst.dim() != 1:
            raise ValueError(
                f"ub_to_l1_nz dst must be 1D pointer view, got dim={dst.dim()}"
            )
        if src.dim() != 1:
            raise ValueError(f"ub_to_l1_nz src must be 1D pointer view, got dim={src.dim()}")

        m_dst = self._resolve_int(instruction.args.get("m_dst"), "ub_to_l1_nz m_dst")
        n_dst = self._resolve_int(instruction.args.get("n_dst"), "ub_to_l1_nz n_dst")
        m_src = self._resolve_int(instruction.args.get("m_src"), "ub_to_l1_nz m_src")
        n_src = self._resolve_int(instruction.args.get("n_src"), "ub_to_l1_nz n_src")
        if m_dst < 0 or n_dst < 0 or m_src < 0 or n_src < 0:
            raise ValueError(
                "ub_to_l1_nz requires non-negative m_dst/n_dst/m_src/n_src, got: "
                f"m_dst={m_dst}, n_dst={n_dst}, m_src={m_src}, n_src={n_src}"
            )
        if m_src > m_dst:
            raise ValueError(f"ub_to_l1_nz m_src={m_src} cannot exceed m_dst={m_dst}")
        if n_src > n_dst:
            raise ValueError(f"ub_to_l1_nz n_src={n_src} cannot exceed n_dst={n_dst}")

        if int(src.element_size()) != int(dst.element_size()):
            raise ValueError(
                "ub_to_l1_nz requires src/dst tensor views with identical element size, got "
                f"src={int(src.element_size())}, dst={int(dst.element_size())}"
            )
        elem_size = int(dst.element_size())
        if elem_size <= 0 or (32 % elem_size) != 0:
            raise ValueError(
                "ub_to_l1_nz unsupported dst element size for C0=32-byte layout: "
                f"{elem_size} bytes"
            )
        c0 = 32 // elem_size
        block_count = (n_src + c0 - 1) // c0
        dst_stride_m = self._align16(m_dst)
        if m_src == 0 or n_src == 0:
            return

        copy_len_per_block = m_src * c0
        src_linear = self._linear_view_from_pointer(src)
        dst_linear = self._linear_view_from_pointer(dst)
        src_have = int(src_linear.numel())
        dst_have = int(dst_linear.numel())

        for block_idx in range(block_count):
            src_begin = block_idx * copy_len_per_block
            src_end = src_begin + copy_len_per_block
            if src_end > src_have:
                raise MemoryError(
                    "ub_to_l1_nz source pointer region is too small for packed NZ layout: "
                    f"need_end={src_end}, have={src_have}, "
                    f"block={block_idx}, m_src={m_src}, n_src={n_src}, C0={c0}"
                )
            dst_begin = block_idx * dst_stride_m * c0
            dst_end = dst_begin + copy_len_per_block
            if dst_end > dst_have:
                raise MemoryError(
                    "ub_to_l1_nz destination pointer region is too small for NZ layout: "
                    f"need_end={dst_end}, have={dst_have}, "
                    f"block={block_idx}, m_dst={m_dst}, n_src={n_src}, C0={c0}, "
                    f"aligned_m_dst={dst_stride_m}"
                )
            dst_linear[dst_begin:dst_end].copy_(src_linear[src_begin:src_end])

    def execute_instruction(self, instruction: SimInstruction) -> None:
        if instruction.opname == "ub_to_gm_pad":
            self._execute_ub_to_gm_pad(instruction)
            return
        if instruction.opname == "ub_to_l1_nd2nz":
            self._execute_ub_to_l1_nd2nz(instruction)
            return
        if instruction.opname == "ub_to_l1_nz":
            self._execute_ub_to_l1_nz(instruction)
            return
        super().execute_instruction(instruction)
