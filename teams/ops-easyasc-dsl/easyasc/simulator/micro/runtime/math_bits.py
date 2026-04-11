# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import Callable, List, Number, Optional, torch


class RuntimeMathBitsMixin:
    @staticmethod
    def _is_signed_integer_torch_dtype(dtype: torch.dtype) -> bool:
        return dtype in (torch.int8, torch.int16, torch.int32, torch.int64)

    @staticmethod
    def _is_unsigned_integer_torch_dtype(dtype: torch.dtype) -> bool:
        candidates: List[torch.dtype] = [torch.uint8]
        if hasattr(torch, "uint16"):
            candidates.append(torch.uint16)  # type: ignore[attr-defined]
        if hasattr(torch, "uint32"):
            candidates.append(torch.uint32)  # type: ignore[attr-defined]
        if hasattr(torch, "uint64"):
            candidates.append(torch.uint64)  # type: ignore[attr-defined]
        return dtype in tuple(candidates)

    @staticmethod
    def _int_dtype_by_size(elem_size: int) -> torch.dtype:
        if elem_size == 1:
            return torch.int8
        if elem_size == 2:
            return torch.int16
        if elem_size == 4:
            return torch.int32
        if elem_size == 8:
            return torch.int64
        raise TypeError(f"Unsupported integer element size for micro bitwise op: {elem_size}")

    @staticmethod
    def _uint_dtype_by_size(elem_size: int) -> Optional[torch.dtype]:
        if elem_size == 1:
            return torch.uint8
        if elem_size == 2 and hasattr(torch, "uint16"):
            return torch.uint16  # type: ignore[attr-defined]
        if elem_size == 4 and hasattr(torch, "uint32"):
            return torch.uint32  # type: ignore[attr-defined]
        if elem_size == 8 and hasattr(torch, "uint64"):
            return torch.uint64  # type: ignore[attr-defined]
        return None

    def _bitwise_int_dtype(
        self,
        src: torch.Tensor,
        signed: Optional[bool] = None,
    ) -> torch.dtype:
        elem_size = int(src.element_size())
        if signed is None:
            signed = self._is_signed_integer_torch_dtype(src.dtype)
        if signed:
            return self._int_dtype_by_size(elem_size)
        unsigned_dtype = self._uint_dtype_by_size(elem_size)
        if unsigned_dtype is not None:
            return unsigned_dtype
        return self._int_dtype_by_size(elem_size)

    def _bitwise_binary(
        self,
        lhs: torch.Tensor,
        rhs: torch.Tensor,
        label: str,
        op: str,
    ) -> torch.Tensor:
        if lhs.dtype != rhs.dtype:
            raise TypeError(
                f"{label} requires matching tensor dtypes for bitwise op, "
                f"got lhs={lhs.dtype}, rhs={rhs.dtype}"
            )
        if lhs.dtype == torch.bool:
            if op == "and":
                return torch.logical_and(lhs, rhs)
            if op == "or":
                return torch.logical_or(lhs, rhs)
            if op == "xor":
                return torch.logical_xor(lhs, rhs)
            raise ValueError(f"Unsupported bitwise binary op: {op}")

        bit_dtype = self._bitwise_int_dtype(lhs, signed=False)
        lhs_bits = lhs.view(bit_dtype)
        rhs_bits = rhs.view(bit_dtype)
        if op == "and":
            out_bits = lhs_bits & rhs_bits
        elif op == "or":
            out_bits = lhs_bits | rhs_bits
        elif op == "xor":
            out_bits = lhs_bits ^ rhs_bits
        else:
            raise ValueError(f"Unsupported bitwise binary op: {op}")
        return out_bits.view(lhs.dtype)

    def _bitwise_not(self, src: torch.Tensor) -> torch.Tensor:
        if src.dtype == torch.bool:
            return torch.logical_not(src)
        bit_dtype = self._bitwise_int_dtype(src, signed=False)
        return (~src.view(bit_dtype)).view(src.dtype)

    def _shift_bits(
        self,
        src: torch.Tensor,
        shift: int,
        left: bool,
    ) -> torch.Tensor:
        if shift < 0:
            return self._shift_bits(src, -shift, not left)
        if src.dtype == torch.bool:
            bit_src = src.to(torch.uint8)
            if left:
                out = bit_src << shift
            else:
                out = bit_src >> shift
            return out.to(torch.bool)
        signed = self._is_signed_integer_torch_dtype(src.dtype)
        if not self._is_signed_integer_torch_dtype(src.dtype):
            signed = False
        bit_dtype = self._bitwise_int_dtype(src, signed=signed)
        bit_src = src.view(bit_dtype)
        if left:
            out = bit_src << shift
        else:
            out = bit_src >> shift
        return out.view(src.dtype)

    @staticmethod
    def _math_input(src: torch.Tensor) -> torch.Tensor:
        if src.dtype in (torch.float32, torch.float64):
            return src
        return src.to(torch.float32)

    def _apply_unary(
        self,
        dst_view: torch.Tensor,
        src_view: torch.Tensor,
        mask_bits: torch.Tensor,
        func: Callable[[torch.Tensor], torch.Tensor],
    ) -> None:
        src_snapshot = src_view.clone()
        dst_view.zero_()
        active = self._align_mask_device(mask_bits, src_snapshot)
        if not bool(active.any().item()):
            return
        if bool(active.all().item()):
            out = func(src_snapshot)
            if out.dtype != dst_view.dtype:
                out = out.to(dst_view.dtype)
            dst_view.copy_(out)
            return
        out = func(src_snapshot[active])
        if out.dtype != dst_view.dtype:
            out = out.to(dst_view.dtype)
        dst_view[active] = out

    def _apply_binary(
        self,
        dst_view: torch.Tensor,
        src1_view: torch.Tensor,
        src2_view: torch.Tensor,
        mask_bits: torch.Tensor,
        func: Callable[[torch.Tensor, torch.Tensor], torch.Tensor],
    ) -> None:
        src1_snapshot = src1_view.clone()
        src2_snapshot = src2_view.clone()
        dst_view.zero_()
        active = self._align_mask_device(mask_bits, src1_snapshot)
        if not bool(active.any().item()):
            return
        if bool(active.all().item()):
            out = func(src1_snapshot, src2_snapshot)
            if out.dtype != dst_view.dtype:
                out = out.to(dst_view.dtype)
            dst_view.copy_(out)
            return
        out = func(src1_snapshot[active], src2_snapshot[active])
        if out.dtype != dst_view.dtype:
            out = out.to(dst_view.dtype)
        dst_view[active] = out

    def _apply_unary_scalar(
        self,
        dst_view: torch.Tensor,
        src_view: torch.Tensor,
        mask_bits: torch.Tensor,
        value: Number,
        func: Callable[[torch.Tensor, Number], torch.Tensor],
    ) -> None:
        src_snapshot = src_view.clone()
        dst_view.zero_()
        active = self._align_mask_device(mask_bits, src_snapshot)
        if not bool(active.any().item()):
            return
        if bool(active.all().item()):
            out = func(src_snapshot, value)
            if out.dtype != dst_view.dtype:
                out = out.to(dst_view.dtype)
            dst_view.copy_(out)
            return
        out = func(src_snapshot[active], value)
        if out.dtype != dst_view.dtype:
            out = out.to(dst_view.dtype)
        dst_view[active] = out
