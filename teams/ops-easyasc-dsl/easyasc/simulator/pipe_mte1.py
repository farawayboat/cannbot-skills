# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from typing import Any

import torch

from .. import globvars
from .pipe_base import PipeBase, SimInstruction
from .shared.layout_helpers import align16, align_to, decode_nz_to_nd, decode_zz_to_nd, encode_nd_to_nz, encode_nd_to_zz


class MTE1Pipe(PipeBase):
    pipe_name = "MTE1"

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
    def _align_to(value: int, align: int) -> int:
        return align_to(value, align)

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
    def _decode_zz_to_nd(
        src_flat: torch.Tensor,
        m_rows: int,
        n_cols: int,
        n_align: int,
        row_block: int = 16,
    ) -> torch.Tensor:
        return decode_zz_to_nd(src_flat, m_rows, n_cols, n_align, row_block)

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
    def _encode_nd_to_zz(
        logical: torch.Tensor,
        dst_flat: torch.Tensor,
        m_rows: int,
        n_cols: int,
        n_align: int,
        row_block: int = 16,
    ) -> None:
        encode_nd_to_zz(logical, dst_flat, m_rows, n_cols, n_align, row_block)

    def _execute_l1_to_l0(self, instruction: SimInstruction) -> None:
        dst = instruction.tensors.get("dst")
        src = instruction.tensors.get("src")
        if not isinstance(dst, torch.Tensor):
            raise TypeError(f"l1_to_l0 requires dst tensor view, got: {type(dst)}")
        if not isinstance(src, torch.Tensor):
            raise TypeError(f"l1_to_l0 requires src tensor view, got: {type(src)}")
        if dst.dim() != 1:
            raise ValueError(f"l1_to_l0 dst must be 1D pointer view, got dim={dst.dim()}")
        if src.dim() != 1:
            raise ValueError(f"l1_to_l0 src must be 1D pointer view, got dim={src.dim()}")

        m_dst = self._resolve_int(instruction.args.get("m_dst"), "l1_to_l0 m_dst")
        n_dst = self._resolve_int(instruction.args.get("n_dst"), "l1_to_l0 n_dst")
        m_src = self._resolve_int(instruction.args.get("m_src"), "l1_to_l0 m_src")
        n_src = self._resolve_int(instruction.args.get("n_src"), "l1_to_l0 n_src")
        src_is_transpose = bool(instruction.args.get("src_is_transpose", False))
        src_row0 = 0
        src_col0 = 0
        src_row_step = 1
        src_col_step = 1
        l1_slice_offset = instruction.args.get("l1_slice_offset")
        l1_slice_step = instruction.args.get("l1_slice_step")
        if l1_slice_offset is not None:
            if not isinstance(l1_slice_offset, (list, tuple)) or len(l1_slice_offset) < 2:
                raise TypeError(
                    "l1_to_l0 l1_slice_offset must be list/tuple length>=2, "
                    f"got: {type(l1_slice_offset)}"
                )
            src_row0 = self._resolve_int(l1_slice_offset[0], "l1_to_l0 l1_slice_offset[0]")
            src_col0 = self._resolve_int(l1_slice_offset[1], "l1_to_l0 l1_slice_offset[1]")
        if l1_slice_step is not None:
            if not isinstance(l1_slice_step, (list, tuple)) or len(l1_slice_step) < 2:
                raise TypeError(
                    "l1_to_l0 l1_slice_step must be list/tuple length>=2, "
                    f"got: {type(l1_slice_step)}"
                )
            src_row_step = self._resolve_int(l1_slice_step[0], "l1_to_l0 l1_slice_step[0]")
            src_col_step = self._resolve_int(l1_slice_step[1], "l1_to_l0 l1_slice_step[1]")
        if src_row_step != 1 or src_col_step != 1:
            raise ValueError(
                "l1_to_l0 only supports L1 slice step=1 in simulator, got: "
                f"row_step={src_row_step}, col_step={src_col_step}"
            )
        if m_dst < 0 or n_dst < 0 or m_src < 0 or n_src < 0:
            raise ValueError(
                "l1_to_l0 requires non-negative m_dst/n_dst/m_src/n_src, got: "
                f"m_dst={m_dst}, n_dst={n_dst}, m_src={m_src}, n_src={n_src}"
            )
        if m_dst > m_src:
            raise ValueError(f"l1_to_l0 m_dst={m_dst} cannot exceed m_src={m_src}")
        if n_dst > n_src:
            raise ValueError(f"l1_to_l0 n_dst={n_dst} cannot exceed n_src={n_src}")
        if src_row0 < 0 or src_col0 < 0:
            raise ValueError(
                f"l1_to_l0 requires non-negative slice offsets, got row0={src_row0}, col0={src_col0}"
            )
        required_src_rows = src_row0 + m_dst if m_dst > 0 else src_row0
        required_src_cols = src_col0 + n_dst if n_dst > 0 else src_col0
        if required_src_rows > m_src:
            raise ValueError(
                "l1_to_l0 source row slice exceeds m_src: "
                f"row0={src_row0}, m_dst={m_dst}, m_src={m_src}"
            )
        if required_src_cols > n_src:
            raise ValueError(
                "l1_to_l0 source col slice exceeds n_src: "
                f"col0={src_col0}, n_dst={n_dst}, n_src={n_src}"
            )

        elem_size = int(dst.element_size())
        if elem_size <= 0 or (32 % elem_size) != 0:
            raise ValueError(
                "l1_to_l0 unsupported dst element size for C0=32-byte layout: "
                f"{elem_size} bytes"
            )
        c0 = 32 // elem_size
        device_type = str(getattr(globvars, "device_type", "")).lower()
        dst_position = str(instruction.args.get("dst_position", ""))
        src_position = str(instruction.args.get("src_position", ""))
        src_dtype = str(instruction.tensor_dtypes.get("src", ""))
        use_zz_src = device_type.startswith("b") and src_position == "L1" and src_dtype == "float"
        use_zz_dst = device_type.startswith("b") and dst_position == "L0A"

        src_flat = src.reshape(-1)
        src_blocks = (n_src + c0 - 1) // c0
        src_stride_nominal = self._align16(m_src)
        src_stride_m = src_stride_nominal
        src_numel = int(src_flat.numel())
        src_n_align = self._align_to(n_src, c0)
        if not use_zz_src:
            if src_blocks > 0:
                elems_per_stride = src_blocks * c0
                if elems_per_stride <= 0:
                    raise ValueError(
                        f"l1_to_l0 computed invalid elems_per_stride={elems_per_stride}"
                    )
                if src_numel % elems_per_stride != 0:
                    raise MemoryError(
                        "l1_to_l0 source view cannot be interpreted as NZ layout: "
                        f"numel={src_numel}, n_src={n_src}, c0={c0}, "
                        f"elems_per_stride={elems_per_stride}"
                    )
                inferred_stride = src_numel // elems_per_stride
                if inferred_stride <= 0:
                    raise MemoryError(
                        "l1_to_l0 source inferred stride must be positive, "
                        f"got inferred_stride={inferred_stride}"
                    )
                if inferred_stride < src_stride_m:
                    src_stride_m = inferred_stride
                if src_stride_m < required_src_rows:
                    raise MemoryError(
                        "l1_to_l0 source stride is too small for requested m_dst: "
                        f"stride={src_stride_m}, required_rows={required_src_rows}, "
                        f"m_src={m_src}, inferred_stride={inferred_stride}"
                    )
            src_needed = src_blocks * src_stride_m * c0
            if src_needed > src_numel:
                raise MemoryError(
                    "l1_to_l0 source view is too small for NZ layout: "
                    f"need={src_needed}, have={src_numel}, "
                    f"m_src={m_src}, n_src={n_src}, c0={c0}, "
                    f"aligned_m_src={src_stride_nominal}, inferred_m_src={src_stride_m}"
                )
            src_panel = src_flat[:src_needed].reshape(src_blocks, src_stride_m, c0)
        else:
            src_needed = ((m_src + 15) // 16) * src_n_align * 16
            if src_needed > src_numel:
                raise MemoryError(
                    "l1_to_l0 source view is too small for ZZ layout: "
                    f"need={src_needed}, have={src_numel}, m_src={m_src}, n_src={n_src}, n_align={src_n_align}"
                )
            src_panel = None

        dst_flat = dst.reshape(-1)
        if not src_is_transpose:
            if use_zz_src or use_zz_dst:
                if use_zz_src:
                    logical_full = self._decode_zz_to_nd(src_flat, required_src_rows, required_src_cols, src_n_align)
                else:
                    logical_full = self._decode_nz_to_nd(
                        src_flat,
                        required_src_rows,
                        required_src_cols,
                        src_stride_m,
                        c0,
                    )
                logical = logical_full[src_row0 : src_row0 + m_dst, src_col0 : src_col0 + n_dst].contiguous()
                self._zero_tensor_storage(dst_flat)
                if m_dst == 0 or n_dst == 0:
                    return
                if use_zz_dst:
                    dst_n_align = self._align_to(n_dst, c0)
                    dst_needed = ((m_dst + 15) // 16) * dst_n_align * 16
                    if dst_needed > int(dst_flat.numel()):
                        raise MemoryError(
                            "l1_to_l0 dst view is too small for ZZ layout: "
                            f"need={dst_needed}, have={int(dst_flat.numel())}, m_dst={m_dst}, n_dst={n_dst}, n_align={dst_n_align}"
                        )
                    self._encode_nd_to_zz(logical, dst_flat, m_dst, n_dst, dst_n_align)
                    return
                dst_stride_m = self._align16(m_dst)
                dst_needed = ((n_dst + c0 - 1) // c0) * dst_stride_m * c0
                if dst_needed > int(dst_flat.numel()):
                    raise MemoryError(
                        "l1_to_l0 dst view is too small for NZ layout: "
                        f"need={dst_needed}, have={int(dst_flat.numel())}, m_dst={m_dst}, n_dst={n_dst}, c0={c0}, aligned_m_dst={dst_stride_m}"
                    )
                self._encode_nd_to_nz(logical, dst_flat, m_dst, n_dst, dst_stride_m, c0)
                return
            dst_stride_m = self._align16(m_dst)
            dst_needed = ((n_dst + c0 - 1) // c0) * dst_stride_m * c0
            if dst_needed > int(dst_flat.numel()):
                raise MemoryError(
                    "l1_to_l0 dst view is too small for NZ layout: "
                    f"need={dst_needed}, have={int(dst_flat.numel())}, "
                    f"m_dst={m_dst}, n_dst={n_dst}, c0={c0}, aligned_m_dst={dst_stride_m}"
                )
            self._zero_tensor_storage(dst_flat)
            if m_dst == 0 or n_dst == 0:
                return
            blocks = (n_dst + c0 - 1) // c0
            dst_panel = dst_flat[: blocks * dst_stride_m * c0].reshape(blocks, dst_stride_m, c0)
            full_blocks = n_dst // c0
            src_block0 = src_col0 // c0
            src_lane0 = src_col0 % c0
            src_rows = slice(src_row0, src_row0 + m_dst)
            if full_blocks > 0:
                if src_lane0 == 0:
                    src_block1 = src_block0 + full_blocks
                    dst_panel[:full_blocks, :m_dst, :].copy_(
                        src_panel[src_block0:src_block1, src_rows, :]
                    )
                else:
                    for block in range(full_blocks):
                        for row0 in range(0, m_dst, 16):
                            row1 = min(row0 + 16, m_dst)
                            src_row_begin = src_row0 + row0
                            src_row_end = src_row0 + row1
                            for lane in range(c0):
                                src_col = src_col0 + block * c0 + lane
                                src_b = src_col // c0
                                src_lane = src_col % c0
                                dst_panel[block, row0:row1, lane].copy_(
                                    src_panel[src_b, src_row_begin:src_row_end, src_lane]
                                )
            tail = n_dst - full_blocks * c0
            if tail > 0:
                if src_lane0 == 0:
                    src_tail_block = src_block0 + full_blocks
                    dst_panel[full_blocks, :m_dst, :tail].copy_(
                        src_panel[src_tail_block, src_rows, :tail]
                    )
                else:
                    for row0 in range(0, m_dst, 16):
                        row1 = min(row0 + 16, m_dst)
                        src_row_begin = src_row0 + row0
                        src_row_end = src_row0 + row1
                        for lane in range(tail):
                            src_col = src_col0 + full_blocks * c0 + lane
                            src_b = src_col // c0
                            src_lane = src_col % c0
                            dst_panel[full_blocks, row0:row1, lane].copy_(
                                src_panel[src_b, src_row_begin:src_row_end, src_lane]
                            )
            return

        if use_zz_dst:
            # On B-series devices, L0A should already be canonicalized here.
            # When src_is_transpose=True, the logical left operand for mmad is
            # the transpose of the selected L1 slice, and we pack that operand
            # directly as ZZ so mmad does not need layout-specific branching.
            dst_rows = n_dst
            dst_cols = m_dst
            dst_n_align = self._align_to(dst_cols, c0)
            dst_needed = ((dst_rows + 15) // 16) * dst_n_align * 16
            if dst_needed > int(dst_flat.numel()):
                raise MemoryError(
                    "l1_to_l0 dst view is too small for canonical L0A ZZ layout: "
                    f"need={dst_needed}, have={int(dst_flat.numel())}, "
                    f"dst_rows={dst_rows}, dst_cols={dst_cols}, n_align={dst_n_align}"
                )
            self._zero_tensor_storage(dst_flat)
            if m_dst == 0 or n_dst == 0:
                return

            if use_zz_src:
                logical_full = self._decode_zz_to_nd(src_flat, required_src_rows, required_src_cols, src_n_align)
            else:
                logical_full = self._decode_nz_to_nd(
                    src_flat,
                    required_src_rows,
                    required_src_cols,
                    src_stride_m,
                    c0,
                )
            logical = logical_full[src_row0 : src_row0 + m_dst, src_col0 : src_col0 + n_dst].transpose(0, 1).contiguous()
            self._encode_nd_to_zz(logical, dst_flat, dst_rows, dst_cols, dst_n_align)
            return

        # NZ -> ZN transpose path: int8 uses 32-row tile, others use 16-row tile.
        row_block = 32 if elem_size == 1 else 16
        n_align = self._align_to(n_dst, 32 if elem_size == 1 else c0)
        m_blocks = (m_dst + row_block - 1) // row_block
        dst_needed = m_blocks * row_block * n_align
        if dst_needed > int(dst_flat.numel()):
            raise MemoryError(
                "l1_to_l0 dst view is too small for ZN layout: "
                f"need={dst_needed}, have={int(dst_flat.numel())}, "
                f"m_dst={m_dst}, n_dst={n_dst}, row_block={row_block}, n_align={n_align}"
            )
        self._zero_tensor_storage(dst_flat)
        if m_dst == 0 or n_dst == 0:
            return

        if use_zz_src:
            logical_full = self._decode_zz_to_nd(src_flat, required_src_rows, required_src_cols, src_n_align)
        else:
            logical_full = self._decode_nz_to_nd(
                src_flat,
                required_src_rows,
                required_src_cols,
                src_stride_m,
                c0,
            )
        logical = logical_full[src_row0 : src_row0 + m_dst, src_col0 : src_col0 + n_dst].contiguous()
        logical_pad = logical.new_zeros((m_blocks * row_block, n_align))
        logical_pad[:m_dst, :n_dst].copy_(logical)
        dst_zn = dst_flat[:dst_needed].reshape(m_blocks, n_align, row_block)
        dst_zn.copy_(logical_pad.reshape(m_blocks, row_block, n_align).permute(0, 2, 1))

    def execute_instruction(self, instruction: SimInstruction) -> None:
        if instruction.opname == "l1_to_l0":
            self._execute_l1_to_l0(instruction)
            return
        super().execute_instruction(instruction)
