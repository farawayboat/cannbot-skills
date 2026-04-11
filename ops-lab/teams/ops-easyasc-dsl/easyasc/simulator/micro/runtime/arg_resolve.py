# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import MaskReg, Number, Reg, Tuple, torch


class RuntimeArgResolveMixin:
    def _resolve_unary_reg_args(
        self,
        inst: "Instruction",
        label: str,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, Reg):
            raise TypeError(f"{label} requires Reg dst, got: {type(dst)}")
        if not isinstance(src, Reg):
            raise TypeError(f"{label} requires Reg src, got: {type(src)}")
        if dst.dtype != src.dtype:
            raise TypeError(f"{label} requires matching dst/src dtypes")
        src_view = self._ensure_reg_value(src)
        dst_view = self._ensure_reg_value(dst)
        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, label)
        return dst_view, src_view, mask_bits

    def _resolve_binary_reg_args(
        self,
        inst: "Instruction",
        label: str,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        dst = inst.kwargs.get("dst")
        src1 = inst.kwargs.get("src1")
        src2 = inst.kwargs.get("src2")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, Reg):
            raise TypeError(f"{label} requires Reg dst, got: {type(dst)}")
        if not isinstance(src1, Reg):
            raise TypeError(f"{label} requires Reg src1, got: {type(src1)}")
        if not isinstance(src2, Reg):
            raise TypeError(f"{label} requires Reg src2, got: {type(src2)}")
        if dst.dtype != src1.dtype or dst.dtype != src2.dtype:
            raise TypeError(f"{label} requires matching dst/src1/src2 dtypes")
        src1_view = self._ensure_reg_value(src1)
        src2_view = self._ensure_reg_value(src2)
        dst_view = self._ensure_reg_value(dst)
        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, label)
        return dst_view, src1_view, src2_view, mask_bits

    def _resolve_unary_scalar_reg_args(
        self,
        inst: "Instruction",
        label: str,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, Number]:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        scalar = inst.kwargs.get("v")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, Reg):
            raise TypeError(f"{label} requires Reg dst, got: {type(dst)}")
        if not isinstance(src, Reg):
            raise TypeError(f"{label} requires Reg src, got: {type(src)}")
        if dst.dtype != src.dtype:
            raise TypeError(f"{label} requires matching dst/src dtypes")
        src_view = self._ensure_reg_value(src)
        dst_view = self._ensure_reg_value(dst)
        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, label)
        value = self._resolve_micro_scalar(scalar, label)
        return dst_view, src_view, mask_bits, value

    def _resolve_group_reg_args(
        self,
        inst: "Instruction",
        label: str,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, int]:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, Reg):
            raise TypeError(f"{label} requires Reg dst, got: {type(dst)}")
        if not isinstance(src, Reg):
            raise TypeError(f"{label} requires Reg src, got: {type(src)}")
        if dst.dtype != src.dtype:
            raise TypeError(f"{label} requires matching dst/src dtypes")
        dst_view = self._ensure_reg_value(dst)
        src_view = self._ensure_reg_value(src)
        lane_count = int(dst_view.numel())
        if int(src_view.numel()) != lane_count:
            raise ValueError(
                f"{label} requires matching dst/src lane counts, "
                f"got dst={lane_count}, src={int(src_view.numel())}"
            )
        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, label)
        return dst_view, src_view, mask_bits, lane_count

    @staticmethod
    def _reduce_group_values(values: torch.Tensor, op: str) -> torch.Tensor:
        if op == "add":
            return values.sum()
        if op == "max":
            return values.max()
        if op == "min":
            return values.min()
        raise ValueError(f"Unsupported group reduce op: {op}")

    @staticmethod
    def _cast_group_scalar(value: torch.Tensor, dst_view: torch.Tensor) -> torch.Tensor:
        out = value
        if out.dtype != dst_view.dtype:
            out = out.to(dtype=dst_view.dtype)
        if out.device != dst_view.device:
            out = out.to(device=dst_view.device)
        return out

    def _resolve_interleave_reg_args(
        self,
        inst: "Instruction",
        label: str,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, int]:
        dst0 = inst.kwargs.get("dst0")
        dst1 = inst.kwargs.get("dst1")
        src0 = inst.kwargs.get("src0")
        src1 = inst.kwargs.get("src1")
        if not isinstance(dst0, Reg):
            raise TypeError(f"{label} requires Reg dst0, got: {type(dst0)}")
        if not isinstance(dst1, Reg):
            raise TypeError(f"{label} requires Reg dst1, got: {type(dst1)}")
        if not isinstance(src0, Reg):
            raise TypeError(f"{label} requires Reg src0, got: {type(src0)}")
        if not isinstance(src1, Reg):
            raise TypeError(f"{label} requires Reg src1, got: {type(src1)}")
        if dst0.dtype != dst1.dtype or dst0.dtype != src0.dtype or dst0.dtype != src1.dtype:
            raise TypeError(f"{label} requires matching dst/src dtypes")

        dst0_view = self._ensure_reg_value(dst0)
        dst1_view = self._ensure_reg_value(dst1)
        src0_view = self._ensure_reg_value(src0)
        src1_view = self._ensure_reg_value(src1)
        lane_count = int(dst0_view.numel())
        if (
            int(dst1_view.numel()) != lane_count
            or int(src0_view.numel()) != lane_count
            or int(src1_view.numel()) != lane_count
        ):
            raise ValueError(f"{label} requires matching lane counts for dst/src regs")
        if lane_count % 2 != 0:
            raise ValueError(f"{label} requires even lane count, got: {lane_count}")
        return dst0_view, dst1_view, src0_view, src1_view, lane_count

    def _resolve_unary_mask_args(
        self,
        inst: "Instruction",
        label: str,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, MaskReg):
            raise TypeError(f"{label} requires MaskReg dst, got: {type(dst)}")
        if not isinstance(src, MaskReg):
            raise TypeError(f"{label} requires MaskReg src, got: {type(src)}")
        if dst.dtype != src.dtype:
            raise TypeError(f"{label} requires matching dst/src dtypes")
        src_view = self._ensure_mask_value(src)
        dst_view = self._ensure_mask_value(dst)
        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, label)
        return dst_view, src_view, mask_bits

    def _resolve_binary_mask_args(
        self,
        inst: "Instruction",
        label: str,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        dst = inst.kwargs.get("dst")
        src1 = inst.kwargs.get("src1")
        src2 = inst.kwargs.get("src2")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, MaskReg):
            raise TypeError(f"{label} requires MaskReg dst, got: {type(dst)}")
        if not isinstance(src1, MaskReg):
            raise TypeError(f"{label} requires MaskReg src1, got: {type(src1)}")
        if not isinstance(src2, MaskReg):
            raise TypeError(f"{label} requires MaskReg src2, got: {type(src2)}")
        if dst.dtype != src1.dtype or dst.dtype != src2.dtype:
            raise TypeError(f"{label} requires matching dst/src1/src2 dtypes")
        src1_view = self._ensure_mask_value(src1)
        src2_view = self._ensure_mask_value(src2)
        dst_view = self._ensure_mask_value(dst)
        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, label)
        return dst_view, src1_view, src2_view, mask_bits

    def _resolve_interleave_mask_args(
        self,
        inst: "Instruction",
        label: str,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, int]:
        dst0 = inst.kwargs.get("dst0")
        dst1 = inst.kwargs.get("dst1")
        src0 = inst.kwargs.get("src0")
        src1 = inst.kwargs.get("src1")
        if not isinstance(dst0, MaskReg):
            raise TypeError(f"{label} requires MaskReg dst0, got: {type(dst0)}")
        if not isinstance(dst1, MaskReg):
            raise TypeError(f"{label} requires MaskReg dst1, got: {type(dst1)}")
        if not isinstance(src0, MaskReg):
            raise TypeError(f"{label} requires MaskReg src0, got: {type(src0)}")
        if not isinstance(src1, MaskReg):
            raise TypeError(f"{label} requires MaskReg src1, got: {type(src1)}")
        if dst0.dtype != dst1.dtype or dst0.dtype != src0.dtype or dst0.dtype != src1.dtype:
            raise TypeError(f"{label} requires matching dst/src dtypes")

        dst0_view = self._ensure_mask_value(dst0)
        dst1_view = self._ensure_mask_value(dst1)
        src0_view = self._ensure_mask_value(src0)
        src1_view = self._ensure_mask_value(src1)
        lane_count = int(dst0_view.numel())
        if (
            int(dst1_view.numel()) != lane_count
            or int(src0_view.numel()) != lane_count
            or int(src1_view.numel()) != lane_count
        ):
            raise ValueError(f"{label} requires matching lane counts for dst/src masks")
        if lane_count % 2 != 0:
            raise ValueError(f"{label} requires even lane count, got: {lane_count}")
        return dst0_view, dst1_view, src0_view, src1_view, lane_count

