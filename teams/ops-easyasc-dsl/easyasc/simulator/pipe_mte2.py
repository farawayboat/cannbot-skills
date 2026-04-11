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

from .pipe_base import PipeBase, SimInstruction
from .shared.layout_helpers import align16, align32
from .shared.runtime_helpers import linear_view_from_pointer


class MTE2Pipe(PipeBase):
    pipe_name = "MTE2"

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

    def _execute_gm_to_l1_nd2nz(self, instruction: SimInstruction) -> None:
        dst = instruction.tensors.get("dst")
        src = instruction.tensors.get("src")
        if not isinstance(dst, torch.Tensor):
            raise TypeError(f"gm_to_l1_nd2nz requires dst tensor view, got: {type(dst)}")
        if not isinstance(src, torch.Tensor):
            raise TypeError(f"gm_to_l1_nd2nz requires src tensor view, got: {type(src)}")
        if dst.dim() != 1:
            raise ValueError(f"gm_to_l1_nd2nz dst must be 1D pointer view, got dim={dst.dim()}")
        if src.dim() != 1:
            raise ValueError(f"gm_to_l1_nd2nz src must be 1D pointer view, got dim={src.dim()}")

        h = self._resolve_int(instruction.args.get("M"), "gm_to_l1_nd2nz M")
        w = self._resolve_int(instruction.args.get("N"), "gm_to_l1_nd2nz N")
        w_src = self._resolve_int(instruction.args.get("N_src"), "gm_to_l1_nd2nz N_src")
        h_dst = self._resolve_int(instruction.args.get("M_dst"), "gm_to_l1_nd2nz M_dst")
        if h < 0 or w < 0 or w_src < 0 or h_dst < 0:
            raise ValueError(
                "gm_to_l1_nd2nz requires non-negative M/N/N_src/M_dst, got: "
                f"M={h}, N={w}, N_src={w_src}, M_dst={h_dst}"
            )
        if w > w_src:
            raise ValueError(f"gm_to_l1_nd2nz N={w} cannot exceed N_src={w_src}")
        if h > h_dst:
            raise ValueError(f"gm_to_l1_nd2nz M={h} cannot exceed M_dst={h_dst}")

        elem_size = int(dst.element_size())
        if elem_size <= 0 or (32 % elem_size) != 0:
            raise ValueError(
                "gm_to_l1_nd2nz unsupported dst element size for C0=32-byte layout: "
                f"{elem_size} bytes"
            )
        c0 = 32 // elem_size
        dst_stride_h = self._align16(h_dst)
        needed = ((w + c0 - 1) // c0) * dst_stride_h * c0
        dst_flat = dst.reshape(-1)
        if needed > int(dst_flat.numel()):
            raise MemoryError(
                "gm_to_l1_nd2nz destination view is too small for NZ layout: "
                f"need={needed}, have={int(dst_flat.numel())}, "
                f"M_dst={h_dst}, N={w}, C0={c0}, aligned_M_dst={dst_stride_h}"
            )

        self._zero_tensor_storage(dst_flat)
        if h == 0 or w == 0:
            return

        block_count = (w + c0 - 1) // c0
        src_linear = self._linear_view_from_pointer(src)
        src_need = 0
        if h > 0:
            src_need = (h - 1) * w_src + w
        if src_need > int(src_linear.numel()):
            raise MemoryError(
                "gm_to_l1_nd2nz source view is too small for ND layout: "
                f"need={src_need}, have={int(src_linear.numel())}, "
                f"M={h}, N={w}, N_src={w_src}"
            )
        dst_panel = dst_flat[: block_count * dst_stride_h * c0].reshape(block_count, dst_stride_h, c0)

        # src is a 1D pointer view that may already include a non-zero column
        # slice offset. Materializing as (h, w_src) requires h*w_src contiguous
        # elements and can overrun valid tail views. Build the logical ND window
        # directly using row stride w_src and logical width w.
        src_2d = src_linear.as_strided((h, w), (w_src, 1))
        full_blocks = w // c0
        if full_blocks > 0:
            src_full = src_2d[:, : full_blocks * c0].reshape(h, full_blocks, c0).permute(1, 0, 2)
            dst_panel[:full_blocks, :h, :].copy_(src_full)

        tail = w - full_blocks * c0
        if tail > 0:
            src_col = full_blocks * c0
            dst_panel[full_blocks, :h, :tail].copy_(src_2d[:, src_col : src_col + tail])

    def _execute_set_constant_to_l1(self, instruction: SimInstruction) -> None:
        tensor = instruction.tensors.get("tensor")
        if not isinstance(tensor, torch.Tensor):
            raise TypeError(
                f"set_constant_to_l1 requires tensor runtime view, got: {type(tensor)}"
            )
        if tensor.dim() != 1:
            raise ValueError(
                f"set_constant_to_l1 tensor must be 1D pointer view, got dim={tensor.dim()}"
            )
        n_blocks = self._resolve_int(instruction.args.get("n_blocks"), "set_constant_to_l1 n_blocks")
        if n_blocks < 0:
            raise ValueError(f"set_constant_to_l1 n_blocks must be non-negative, got: {n_blocks}")
        raw_val = instruction.args.get("val")
        if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
            raise TypeError(
                f"set_constant_to_l1 val must resolve to numeric scalar, got: {type(raw_val)}"
            )

        elem_size = int(tensor.element_size())
        if elem_size <= 0 or (32 % elem_size) != 0:
            raise ValueError(
                "set_constant_to_l1 unsupported tensor element size for 32-byte block layout: "
                + str(elem_size)
            )
        c0 = 32 // elem_size
        fill_elements = n_blocks * c0
        linear = self._linear_view_from_pointer(tensor)
        if fill_elements > int(linear.numel()):
            raise MemoryError(
                "set_constant_to_l1 destination view is too small: "
                + "need="
                + str(fill_elements)
                + ", have="
                + str(int(linear.numel()))
                + ", n_blocks="
                + str(n_blocks)
                + ", c0="
                + str(c0)
            )
        if fill_elements == 0:
            return
        fill_value = torch.tensor(raw_val, dtype=linear.dtype, device=linear.device).item()
        linear[:fill_elements].fill_(fill_value)

    def _execute_gm_to_ub_pad(self, instruction: SimInstruction) -> None:
        dst = instruction.tensors.get("dst")
        src = instruction.tensors.get("src")
        if not isinstance(dst, torch.Tensor):
            raise TypeError(f"gm_to_ub_pad requires dst tensor view, got: {type(dst)}")
        if not isinstance(src, torch.Tensor):
            raise TypeError(f"gm_to_ub_pad requires src tensor view, got: {type(src)}")
        if dst.dim() != 1:
            raise ValueError(f"gm_to_ub_pad dst must be 1D pointer view, got dim={dst.dim()}")
        if src.dim() != 1:
            raise ValueError(f"gm_to_ub_pad src must be 1D pointer view, got dim={src.dim()}")

        n_burst = self._resolve_int(instruction.args.get("n_burst"), "gm_to_ub_pad n_burst")
        burst_len_byte = self._resolve_int(
            instruction.args.get("burst_len_byte"), "gm_to_ub_pad burst_len_byte"
        )
        src_stride_byte = self._resolve_int(
            instruction.args.get("src_stride_byte"), "gm_to_ub_pad src_stride_byte"
        )
        dst_stride = self._resolve_int(instruction.args.get("dst_stride"), "gm_to_ub_pad dst_stride")
        if n_burst < 0 or burst_len_byte < 0 or src_stride_byte < 0 or dst_stride < 0:
            raise ValueError(
                "gm_to_ub_pad requires non-negative n_burst/burst_len_byte/src_stride_byte/dst_stride, "
                f"got n_burst={n_burst}, burst_len_byte={burst_len_byte}, "
                f"src_stride_byte={src_stride_byte}, dst_stride={dst_stride}"
            )
        if int(src.element_size()) != int(dst.element_size()):
            raise ValueError(
                "gm_to_ub_pad requires src/dst tensor views with identical element size, got "
                f"src={int(src.element_size())}, dst={int(dst.element_size())}"
            )
        # For DataCopyPad GM->UB, local stride is counted in 32-byte blocks
        # after the aligned block footprint.
        dst_stride_byte = dst_stride * 32
        aligned_burst_len_byte = self._align32(burst_len_byte)

        src_bytes = self._linear_view_from_pointer(src).view(torch.uint8)
        dst_bytes = self._linear_view_from_pointer(dst).view(torch.uint8)
        src_step = burst_len_byte + src_stride_byte
        dst_step = aligned_burst_len_byte + dst_stride_byte

        src_need = 0
        dst_need = 0
        if n_burst > 0:
            src_need = (n_burst - 1) * src_step + burst_len_byte
            dst_need = (n_burst - 1) * dst_step + burst_len_byte
        if src_need > int(src_bytes.numel()):
            raise MemoryError(
                "gm_to_ub_pad source view is too small: "
                f"need={src_need} bytes, have={int(src_bytes.numel())} bytes"
            )
        if dst_need > int(dst_bytes.numel()):
            raise MemoryError(
                "gm_to_ub_pad destination view is too small: "
                f"need={dst_need} bytes, have={int(dst_bytes.numel())} bytes"
            )
        if n_burst == 0 or burst_len_byte == 0:
            return

        for burst_idx in range(n_burst):
            src_begin = burst_idx * src_step
            dst_begin = burst_idx * dst_step
            dst_bytes[dst_begin : dst_begin + burst_len_byte].copy_(
                src_bytes[src_begin : src_begin + burst_len_byte]
            )
            if aligned_burst_len_byte > burst_len_byte:
                dst_bytes[
                    dst_begin + burst_len_byte : dst_begin + aligned_burst_len_byte
                ].zero_()

    def execute_instruction(self, instruction: SimInstruction) -> None:
        if instruction.opname == "gm_to_l1_nd2nz":
            self._execute_gm_to_l1_nd2nz(instruction)
            return
        if instruction.opname == "set_constant_to_l1":
            self._execute_set_constant_to_l1(instruction)
            return
        if instruction.opname == "gm_to_ub_pad":
            self._execute_gm_to_ub_pad(instruction)
            return
        super().execute_instruction(instruction)
