# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import MaskReg, Var, torch


class RuntimeMaskOpsMixin:
    def handle_micro_mask_unary(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst_view, src_view, mask_bits = self._resolve_unary_mask_args(inst, opname)
        active = self._align_mask_device(mask_bits, dst_view)
        if not bool(active.any().item()):
            return
        src_active = active
        if src_active.device != src_view.device:
            src_active = src_active.to(device=src_view.device)

        if opname == "micro_masknot":
            values = torch.logical_not(src_view[src_active])
        elif opname == "micro_maskmov":
            values = src_view[src_active]
        else:
            raise ValueError(f"Unsupported micro mask unary op in vec simulator: {opname}")
        if values.device != dst_view.device:
            values = values.to(device=dst_view.device)
        dst_view[active] = values

    def handle_micro_mask_binary(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst_view, src1_view, src2_view, mask_bits = self._resolve_binary_mask_args(inst, opname)
        active = self._align_mask_device(mask_bits, dst_view)
        if not bool(active.any().item()):
            return
        src1_active = active
        src2_active = active
        if src1_active.device != src1_view.device:
            src1_active = src1_active.to(device=src1_view.device)
        if src2_active.device != src2_view.device:
            src2_active = src2_active.to(device=src2_view.device)

        if opname == "micro_maskand":
            values = torch.logical_and(src1_view[src1_active], src2_view[src2_active])
        elif opname == "micro_maskor":
            values = torch.logical_or(src1_view[src1_active], src2_view[src2_active])
        elif opname == "micro_maskxor":
            values = torch.logical_xor(src1_view[src1_active], src2_view[src2_active])
        elif opname == "micro_masksel":
            dst_view.copy_(src2_view)
            values = src1_view[src1_active]
        else:
            raise ValueError(f"Unsupported micro mask binary op in vec simulator: {opname}")
        if values.device != dst_view.device:
            values = values.to(device=dst_view.device)
        dst_view[active] = values

    def handle_micro_mask_interleave(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst0_view, dst1_view, src0_view, src1_view, lane_count = self._resolve_interleave_mask_args(
            inst, opname
        )
        half_lane = lane_count // 2
        src0_snapshot = src0_view.clone()
        src1_snapshot = src1_view.clone()
        out0 = torch.empty_like(dst0_view)
        out1 = torch.empty_like(dst1_view)

        if opname == "micro_maskinterl":
            out0[0::2] = src0_snapshot[:half_lane]
            out0[1::2] = src1_snapshot[:half_lane]
            out1[0::2] = src0_snapshot[half_lane:]
            out1[1::2] = src1_snapshot[half_lane:]
        elif opname == "micro_maskdeinterl":
            out0[:half_lane] = src0_snapshot[0::2]
            out1[:half_lane] = src0_snapshot[1::2]
            out0[half_lane:] = src1_snapshot[0::2]
            out1[half_lane:] = src1_snapshot[1::2]
        else:
            raise ValueError(f"Unsupported mask interleave op in vec simulator: {opname}")

        dst0_view.copy_(out0)
        dst1_view.copy_(out1)

    def handle_micro_mask_pack_unpack(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mode = inst.kwargs.get("mode")
        if not isinstance(dst, MaskReg):
            raise TypeError(f"{opname} requires MaskReg dst, got: {type(dst)}")
        if not isinstance(src, MaskReg):
            raise TypeError(f"{opname} requires MaskReg src, got: {type(src)}")
        if dst.dtype != src.dtype:
            raise TypeError(f"{opname} requires matching dst/src dtypes")
        if not isinstance(mode, str):
            raise TypeError(f"{opname} requires str mode, got: {type(mode)}")
        is_low = False
        if mode.endswith("LOWEST"):
            is_low = True
        elif mode.endswith("HIGHEST"):
            is_low = False
        else:
            raise ValueError(f"{opname} unsupported mode: {mode}")

        dst_view = self._ensure_mask_value(dst)
        src_view = self._ensure_mask_value(src)
        lane_count = int(dst_view.numel())
        if int(src_view.numel()) != lane_count:
            raise ValueError(
                f"{opname} requires matching dst/src lane counts: "
                f"dst={lane_count}, src={int(src_view.numel())}"
            )
        if lane_count % 2 != 0:
            raise ValueError(f"{opname} requires even lane count, got: {lane_count}")

        half = lane_count // 2
        src_snapshot = src_view.clone()
        out = torch.zeros_like(dst_view)
        if opname == "micro_maskpack":
            even_values = src_snapshot[0::2]
            if is_low:
                out[:half] = even_values
            else:
                out[half:] = even_values
        elif opname == "micro_maskunpack":
            packed = src_snapshot[:half] if is_low else src_snapshot[half:]
            out[0::2] = packed
        else:
            raise ValueError(f"Unsupported mask pack/unpack op in vec simulator: {opname}")
        dst_view.copy_(out)

    def handle_micro_updatemask(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        cnt = inst.kwargs.get("cnt")
        if not isinstance(dst, MaskReg):
            raise TypeError(f"micro_updatemask requires MaskReg dst, got: {type(dst)}")
        if not isinstance(cnt, Var):
            raise TypeError(f"micro_updatemask requires Var cnt, got: {type(cnt)}")

        dst_view = self._ensure_mask_value(dst)
        lane_count = int(dst_view.numel())
        cnt_value = self._vec._resolve_int(cnt, "micro_updatemask cnt")
        active_count = min(max(cnt_value, 0), lane_count)

        out = torch.zeros_like(dst_view)
        if active_count > 0:
            out[:active_count] = True
        dst_view.copy_(out)

        next_value = cnt_value - lane_count
        if next_value < 0:
            next_value = 0
        self._store_runtime_var(cnt, int(next_value))

    @staticmethod
    def handle_micro_movemaskspr(inst: "Instruction") -> None:
        _ = inst
        raise NotImplementedError("SPR-related mask ops are not supported in simulator yet")
