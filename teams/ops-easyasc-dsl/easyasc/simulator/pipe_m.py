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
from .shared.layout_helpers import align16, align_to, decode_nz_to_nd, decode_zz_to_nd, encode_nd_to_nz


class MPipe(PipeBase):
    pipe_name = "M"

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
    def _choose_compute_dtype(dst_dtype: torch.dtype) -> torch.dtype:
        if dst_dtype in (torch.float16, torch.bfloat16):
            return torch.float32
        if dst_dtype in (torch.int8, torch.uint8, torch.int16):
            return torch.int32
        return dst_dtype

    def _execute_mmad(self, instruction: SimInstruction) -> None:
        dst = instruction.tensors.get("dst")
        src_a = instruction.tensors.get("src_a")
        src_b = instruction.tensors.get("src_b")
        if not isinstance(dst, torch.Tensor):
            raise TypeError(f"mmad requires dst tensor view, got: {type(dst)}")
        if not isinstance(src_a, torch.Tensor):
            raise TypeError(f"mmad requires src_a tensor view, got: {type(src_a)}")
        if not isinstance(src_b, torch.Tensor):
            raise TypeError(f"mmad requires src_b tensor view, got: {type(src_b)}")
        if dst.dim() != 1:
            raise ValueError(f"mmad dst must be 1D pointer view, got dim={dst.dim()}")
        if src_a.dim() != 1:
            raise ValueError(f"mmad src_a must be 1D pointer view, got dim={src_a.dim()}")
        if src_b.dim() != 1:
            raise ValueError(f"mmad src_b must be 1D pointer view, got dim={src_b.dim()}")

        m = self._resolve_int(instruction.args.get("M"), "mmad M")
        n = self._resolve_int(instruction.args.get("N"), "mmad N")
        k = self._resolve_int(instruction.args.get("K"), "mmad K")
        is_init = bool(instruction.args.get("is_init", True))
        dst_row0 = 0
        dst_col0 = 0
        dst_row_step = 1
        dst_col_step = 1
        l0c_slice_offset = instruction.args.get("l0c_slice_offset")
        l0c_slice_step = instruction.args.get("l0c_slice_step")
        if l0c_slice_offset is not None:
            if not isinstance(l0c_slice_offset, (list, tuple)) or len(l0c_slice_offset) < 2:
                raise TypeError(
                    "mmad l0c_slice_offset must be list/tuple length>=2, "
                    f"got: {type(l0c_slice_offset)}"
                )
            dst_row0 = self._resolve_int(l0c_slice_offset[0], "mmad l0c_slice_offset[0]")
            dst_col0 = self._resolve_int(l0c_slice_offset[1], "mmad l0c_slice_offset[1]")
        if l0c_slice_step is not None:
            if not isinstance(l0c_slice_step, (list, tuple)) or len(l0c_slice_step) < 2:
                raise TypeError(
                    "mmad l0c_slice_step must be list/tuple length>=2, "
                    f"got: {type(l0c_slice_step)}"
                )
            dst_row_step = self._resolve_int(l0c_slice_step[0], "mmad l0c_slice_step[0]")
            dst_col_step = self._resolve_int(l0c_slice_step[1], "mmad l0c_slice_step[1]")
        if dst_row_step != 1 or dst_col_step != 1:
            raise ValueError(
                "mmad only supports L0C slice step=1 in simulator, got: "
                f"row_step={dst_row_step}, col_step={dst_col_step}"
            )
        if m < 0 or n < 0 or k < 0:
            raise ValueError(f"mmad requires non-negative M/N/K, got: M={m}, N={n}, K={k}")

        src_a_rows = m
        src_a_cols = k
        src_b_rows = n
        src_b_cols = k
        dst_rows = self._resolve_int(
            instruction.args.get("l0c_slice_m_src", m),
            "mmad dst rows",
        )
        dst_cols = self._resolve_int(
            instruction.args.get("l0c_slice_n_src", n),
            "mmad dst cols",
        )
        if m > src_a_rows:
            raise ValueError(f"mmad M={m} exceeds src_a rows={src_a_rows}")
        if n > src_b_rows:
            raise ValueError(f"mmad N={n} exceeds src_b rows={src_b_rows}")
        if m > dst_rows:
            raise ValueError(f"mmad M={m} exceeds dst rows={dst_rows}")
        if n > dst_cols:
            raise ValueError(f"mmad N={n} exceeds dst cols={dst_cols}")
        if k > src_a_cols:
            raise ValueError(f"mmad K={k} exceeds src_a cols={src_a_cols}")
        if k > src_b_cols:
            raise ValueError(f"mmad K={k} exceeds src_b cols={src_b_cols}")
        if dst_row0 < 0 or dst_col0 < 0:
            raise ValueError(
                f"mmad requires non-negative dst slice offsets, got: row0={dst_row0}, col0={dst_col0}"
            )
        required_dst_rows = dst_row0 + m if m > 0 else dst_row0
        required_dst_cols = dst_col0 + n if n > 0 else dst_col0
        if required_dst_rows > dst_rows:
            raise ValueError(
                "mmad destination row slice exceeds dst rows: "
                f"row0={dst_row0}, M={m}, dst_rows={dst_rows}"
            )
        if required_dst_cols > dst_cols:
            raise ValueError(
                "mmad destination col slice exceeds dst cols: "
                f"col0={dst_col0}, N={n}, dst_cols={dst_cols}"
            )

        elem_a = int(src_a.element_size())
        elem_b = int(src_b.element_size())
        elem_dst = int(dst.element_size())
        if elem_a <= 0 or (32 % elem_a) != 0:
            raise ValueError(f"mmad unsupported src_a element size: {elem_a}")
        if elem_b <= 0 or (32 % elem_b) != 0:
            raise ValueError(f"mmad unsupported src_b element size: {elem_b}")
        if elem_dst <= 0:
            raise ValueError(f"mmad unsupported dst element size: {elem_dst}")
        c0_a = 32 // elem_a
        c0_b = 32 // elem_b
        c0_dst = 16
        device_type = str(getattr(globvars, "device_type", "")).lower()
        src_a_position = str(instruction.args.get("src_a_position", ""))
        # For B-series L0A, mmad should consume the left operand through a single
        # canonical logical interpretation. Whether the source reached L0A via
        # `src` or `src.T` is already baked into the l1_to_l0 packing step; mmad
        # must not branch on layout names like ZZ/NN here.
        use_b_device_zz_a = device_type.startswith("b") and src_a_position == "L0A"

        src_a_stride_m = self._align16(src_a_rows)
        src_b_stride_m = self._align16(src_b_rows)
        dst_stride_m = self._align16(dst_rows)
        src_a_n_align = self._align_to(k, c0_a)
        need_src_a = ((src_a_rows + 15) // 16) * src_a_n_align * 16 if use_b_device_zz_a else ((k + c0_a - 1) // c0_a) * src_a_stride_m * c0_a
        need_src_b = ((k + c0_b - 1) // c0_b) * src_b_stride_m * c0_b
        need_dst_cols = dst_cols if l0c_slice_offset is not None else n
        need_dst = ((need_dst_cols + c0_dst - 1) // c0_dst) * dst_stride_m * c0_dst

        src_a_flat = src_a.reshape(-1)
        src_b_flat = src_b.reshape(-1)
        dst_flat = dst.reshape(-1)
        if need_src_a > int(src_a_flat.numel()):
            layout_name = "ZZ" if use_b_device_zz_a else "NN"
            raise MemoryError(
                f"mmad src_a view is too small for {layout_name} layout: "
                f"need={need_src_a}, have={int(src_a_flat.numel())}"
            )
        if need_src_b > int(src_b_flat.numel()):
            raise MemoryError(
                "mmad src_b view is too small for NZ layout: "
                f"need={need_src_b}, have={int(src_b_flat.numel())}"
            )
        if need_dst > int(dst_flat.numel()):
            raise MemoryError(
                "mmad dst view is too small for NZ layout: "
                f"need={need_dst}, have={int(dst_flat.numel())}"
            )

        if use_b_device_zz_a:
            a_nd = self._decode_zz_to_nd(src_a_flat, m, k, src_a_n_align)
        else:
            a_nd = self._decode_nz_to_nd(src_a_flat, m, k, src_a_stride_m, c0_a)
        b_nd = self._decode_nz_to_nd(src_b_flat, n, k, src_b_stride_m, c0_b)

        compute_dtype = self._choose_compute_dtype(dst.dtype)
        prod = torch.matmul(a_nd.to(compute_dtype), b_nd.to(compute_dtype).transpose(0, 1))
        if l0c_slice_offset is None:
            if not is_init:
                prev = self._decode_nz_to_nd(dst_flat, m, n, dst_stride_m, c0_dst).to(compute_dtype)
                prod = prev + prod
            out = prod.to(dst.dtype)
            self._encode_nd_to_nz(out, dst_flat, m, n, dst_stride_m, c0_dst)
            return

        logical_dst = self._decode_nz_to_nd(dst_flat, dst_rows, dst_cols, dst_stride_m, c0_dst)
        if not is_init:
            prev = logical_dst[dst_row0 : dst_row0 + m, dst_col0 : dst_col0 + n].to(compute_dtype)
            prod = prev + prod
        out = prod.to(dst.dtype)
        logical_dst[dst_row0 : dst_row0 + m, dst_col0 : dst_col0 + n].copy_(out)
        dst_flat.zero_()
        self._encode_nd_to_nz(logical_dst, dst_flat, dst_rows, dst_cols, dst_stride_m, c0_dst)

    def execute_instruction(self, instruction: SimInstruction) -> None:
        if instruction.opname == "mmad":
            self._execute_mmad(instruction)
            return
        super().execute_instruction(instruction)
