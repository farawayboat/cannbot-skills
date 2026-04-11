# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import MaskReg, Reg, Var, torch
from ....utils.castconfig import CastConfig


class RuntimeVectorOpsMixin:
    _MICRO_CAST_SUPPORTED_DTYPES = (
        "half",
        "float",
        "bfloat16",
        "bfloat16_t",
        "int8_t",
        "uint8_t",
        "int",
        "float8_e4m3_t",
        "float8_e5m2_t",
    )

    @staticmethod
    def _resolve_compare_mode_name(mode: object, label: str) -> str:
        name = None
        if isinstance(mode, str):
            name = mode
        else:
            mode_name = getattr(mode, "name", None)
            if isinstance(mode_name, str):
                name = mode_name
        if not isinstance(name, str):
            raise TypeError(f"{label} requires compare mode as str or CompareModeType-like value")
        normalized = name.strip().upper()
        if normalized not in ("LT", "LE", "GT", "GE", "EQ", "NE"):
            raise ValueError(f"{label} unsupported compare mode: {name}")
        return normalized

    @staticmethod
    def _compare_values(lhs: torch.Tensor, rhs: torch.Tensor, mode_name: str) -> torch.Tensor:
        if mode_name == "LT":
            return lhs < rhs
        if mode_name == "LE":
            return lhs <= rhs
        if mode_name == "GT":
            return lhs > rhs
        if mode_name == "GE":
            return lhs >= rhs
        if mode_name == "EQ":
            return lhs == rhs
        if mode_name == "NE":
            return lhs != rhs
        raise ValueError(f"Unsupported compare mode in vec simulator: {mode_name}")

    def handle_micro_unary(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst_view, src_view, mask_bits = self._resolve_unary_reg_args(inst, opname)

        if opname == "micro_vexp":
            self._apply_unary(dst_view, src_view, mask_bits, lambda x: torch.exp(self._math_input(x)))
            return
        if opname == "micro_vabs":
            self._apply_unary(dst_view, src_view, mask_bits, torch.abs)
            return
        if opname == "micro_vrelu":
            self._apply_unary(dst_view, src_view, mask_bits, lambda x: torch.relu(x))
            return
        if opname == "micro_vsqrt":
            self._apply_unary(dst_view, src_view, mask_bits, lambda x: torch.sqrt(self._math_input(x)))
            return
        if opname in ("micro_vln", "micro_vlog"):
            self._apply_unary(dst_view, src_view, mask_bits, lambda x: torch.log(self._math_input(x)))
            return
        if opname == "micro_vlog2":
            self._apply_unary(dst_view, src_view, mask_bits, lambda x: torch.log2(self._math_input(x)))
            return
        if opname == "micro_vlog10":
            self._apply_unary(dst_view, src_view, mask_bits, lambda x: torch.log10(self._math_input(x)))
            return
        if opname == "micro_vneg":
            self._apply_unary(dst_view, src_view, mask_bits, lambda x: -x)
            return
        if opname == "micro_vnot":
            self._apply_unary(dst_view, src_view, mask_bits, self._bitwise_not)
            return
        if opname == "micro_vcopy":
            self._apply_unary(dst_view, src_view, mask_bits, lambda x: x)
            return
        raise ValueError(f"Unsupported micro unary op in vec simulator: {opname}")

    def handle_micro_binary(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst_view, src1_view, src2_view, mask_bits = self._resolve_binary_reg_args(inst, opname)

        if opname == "micro_vmax":
            self._apply_binary(dst_view, src1_view, src2_view, mask_bits, torch.maximum)
            return
        if opname == "micro_vmin":
            self._apply_binary(dst_view, src1_view, src2_view, mask_bits, torch.minimum)
            return
        if opname == "micro_vadd":
            self._apply_binary(dst_view, src1_view, src2_view, mask_bits, lambda a, b: a + b)
            return
        if opname == "micro_vsub":
            self._apply_binary(dst_view, src1_view, src2_view, mask_bits, lambda a, b: a - b)
            return
        if opname == "micro_vmul":
            self._apply_binary(dst_view, src1_view, src2_view, mask_bits, lambda a, b: a * b)
            return
        if opname == "micro_vdiv":
            self._apply_binary(dst_view, src1_view, src2_view, mask_bits, lambda a, b: a / b)
            return
        if opname == "micro_vand":
            self._apply_binary(
                dst_view,
                src1_view,
                src2_view,
                mask_bits,
                lambda a, b: self._bitwise_binary(a, b, opname, "and"),
            )
            return
        if opname == "micro_vor":
            self._apply_binary(
                dst_view,
                src1_view,
                src2_view,
                mask_bits,
                lambda a, b: self._bitwise_binary(a, b, opname, "or"),
            )
            return
        if opname == "micro_vxor":
            self._apply_binary(
                dst_view,
                src1_view,
                src2_view,
                mask_bits,
                lambda a, b: self._bitwise_binary(a, b, opname, "xor"),
            )
            return
        if opname == "micro_vprelu":
            self._apply_binary(
                dst_view,
                src1_view,
                src2_view,
                mask_bits,
                lambda a, b: torch.where(a > 0, a, a * b),
            )
            return
        raise ValueError(f"Unsupported micro binary op in vec simulator: {opname}")

    def handle_micro_unaryscalar(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst_view, src_view, mask_bits, value = self._resolve_unary_scalar_reg_args(inst, opname)

        if opname == "micro_vmaxs":
            self._apply_unary_scalar(
                dst_view,
                src_view,
                mask_bits,
                value,
                lambda x, v: torch.maximum(
                    x,
                    torch.tensor(v, dtype=x.dtype, device=x.device),
                ),
            )
            return
        if opname == "micro_vmins":
            self._apply_unary_scalar(
                dst_view,
                src_view,
                mask_bits,
                value,
                lambda x, v: torch.minimum(
                    x,
                    torch.tensor(v, dtype=x.dtype, device=x.device),
                ),
            )
            return
        if opname == "micro_vadds":
            self._apply_unary_scalar(dst_view, src_view, mask_bits, value, lambda x, v: x + v)
            return
        if opname == "micro_vmuls":
            self._apply_unary_scalar(dst_view, src_view, mask_bits, value, lambda x, v: x * v)
            return
        if opname == "micro_vlrelu":
            self._apply_unary_scalar(
                dst_view,
                src_view,
                mask_bits,
                value,
                lambda x, v: torch.where(x > 0, x, x * v),
            )
            return
        if opname in ("micro_shiftls", "micro_shiftrs"):
            shift_value = int(value)
            shift_left = opname == "micro_shiftls"
            self._apply_unary_scalar(
                dst_view,
                src_view,
                mask_bits,
                shift_value,
                lambda x, v: self._shift_bits(x, int(v), shift_left),
            )
            return
        if opname == "micro_vaxpy":
            active = self._align_mask_device(mask_bits, dst_view)
            dst_snapshot = dst_view.clone()
            dst_view.zero_()
            if not bool(active.any().item()):
                return
            active_dst = active
            if active_dst.device != dst_snapshot.device:
                active_dst = active_dst.to(device=dst_snapshot.device)
            active_src = active
            if active_src.device != src_view.device:
                active_src = active_src.to(device=src_view.device)
            out = dst_snapshot[active_dst] + src_view[active_src] * value
            if out.dtype != dst_view.dtype:
                out = out.to(dst_view.dtype)
            dst_view[active] = out
            return
        raise ValueError(f"Unsupported micro unaryscalar op in vec simulator: {opname}")

    def handle_micro_compare(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst = inst.kwargs.get("dst")
        src1 = inst.kwargs.get("src1")
        src2 = inst.kwargs.get("src2")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, MaskReg):
            raise TypeError(f"{opname} requires MaskReg dst, got: {type(dst)}")
        if not isinstance(src1, Reg):
            raise TypeError(f"{opname} requires Reg src1, got: {type(src1)}")
        if not isinstance(src2, (Reg, Var, int, float, bool, str)):
            raise TypeError(
                f"{opname} requires Reg/Var/int/float/bool/str src2, got: {type(src2)}"
            )
        if dst.dtype != src1.dtype:
            raise TypeError(f"{opname} requires matching dst/src1 dtypes")
        if isinstance(src2, Reg) and src2.dtype != src1.dtype:
            raise TypeError(f"{opname} requires matching src1/src2 dtypes when src2 is Reg")

        mode_name = self._resolve_compare_mode_name(inst.kwargs.get("mode"), opname)
        dst_view = self._ensure_mask_value(dst)
        src1_view = self._ensure_reg_value(src1)
        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, opname)
        active = self._align_mask_device(mask_bits, dst_view)
        if not bool(active.any().item()):
            return

        active_src1 = active
        if active_src1.device != src1_view.device:
            active_src1 = active_src1.to(device=src1_view.device)
        lhs = src1_view[active_src1]

        if isinstance(src2, Reg):
            src2_view = self._ensure_reg_value(src2)
            active_src2 = active
            if active_src2.device != src2_view.device:
                active_src2 = active_src2.to(device=src2_view.device)
            rhs = src2_view[active_src2]
        else:
            scalar = self._resolve_micro_scalar(src2, opname)
            rhs = torch.tensor(scalar, dtype=lhs.dtype, device=lhs.device)

        values = self._compare_values(lhs, rhs, mode_name)
        if values.device != dst_view.device:
            values = values.to(device=dst_view.device)
        dst_view[active] = values

    def handle_micro_select(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst = inst.kwargs.get("dst")
        src1 = inst.kwargs.get("src1")
        src2 = inst.kwargs.get("src2")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, Reg):
            raise TypeError(f"{opname} requires Reg dst, got: {type(dst)}")
        if not isinstance(src1, Reg):
            raise TypeError(f"{opname} requires Reg src1, got: {type(src1)}")
        if not isinstance(src2, Reg):
            raise TypeError(f"{opname} requires Reg src2, got: {type(src2)}")
        if dst.dtype != src1.dtype or dst.dtype != src2.dtype:
            raise TypeError(f"{opname} requires matching dst/src1/src2 dtypes")

        dst_view = self._ensure_reg_value(dst)
        src1_view = self._ensure_reg_value(src1)
        src2_view = self._ensure_reg_value(src2)
        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, opname)
        active = self._align_mask_device(mask_bits, dst_view)

        # Snapshot sources first so dst aliasing src1/src2 follows select semantics.
        src1_snapshot = src1_view.clone()
        src2_snapshot = src2_view.clone()
        if src2_snapshot.dtype != dst_view.dtype:
            src2_snapshot = src2_snapshot.to(dtype=dst_view.dtype)
        if src2_snapshot.device != dst_view.device:
            src2_snapshot = src2_snapshot.to(device=dst_view.device)
        dst_view.copy_(src2_snapshot)
        if not bool(active.any().item()):
            return

        active_src1 = active
        if active_src1.device != src1_snapshot.device:
            active_src1 = active_src1.to(device=src1_snapshot.device)
        values = src1_snapshot[active_src1]
        if values.dtype != dst_view.dtype:
            values = values.to(dtype=dst_view.dtype)
        if values.device != dst_view.device:
            values = values.to(device=dst_view.device)
        dst_view[active] = values

    @staticmethod
    def _micro_cast_layout_slot(layout_name: str, ratio: int) -> int:
        if ratio <= 0:
            raise ValueError(f"micro_cast invalid layout ratio: {ratio}")
        mapping = {
            "ZERO": 0,
            "ONE": 1,
            "TWO": 2,
            "THREE": 3,
        }
        normalized = layout_name.strip().upper()
        if normalized not in mapping:
            raise ValueError(f"micro_cast unsupported RegLayout: {layout_name}")
        slot = mapping[normalized]
        if slot >= ratio:
            raise ValueError(
                f"micro_cast RegLayout {normalized} is invalid for ratio {ratio}"
            )
        return slot

    @staticmethod
    def _micro_cast_float_dtype(dst_dtype: torch.dtype) -> bool:
        return bool(torch.empty((), dtype=dst_dtype).is_floating_point())

    @staticmethod
    def _micro_cast_is_float8_dtype(dtype: torch.dtype) -> bool:
        return str(dtype).startswith("torch.float8_")

    def _micro_cast_apply_dtype(
        self,
        values: torch.Tensor,
        dst_dtype: torch.dtype,
        saturate: bool,
    ) -> torch.Tensor:
        if not saturate:
            return values.to(dtype=dst_dtype)

        if self._micro_cast_float_dtype(dst_dtype):
            info = torch.finfo(dst_dtype)
            work = values.to(dtype=torch.float64)
            finite = torch.isfinite(work)
            if bool(finite.any().item()):
                work[finite] = torch.clamp(
                    work[finite],
                    min=float(info.min),
                    max=float(info.max),
                )
            return work.to(dtype=dst_dtype)

        info = torch.iinfo(dst_dtype)
        work = values.to(dtype=torch.float64)
        finite = torch.isfinite(work)
        if bool(finite.any().item()):
            work[finite] = torch.clamp(
                work[finite],
                min=float(info.min),
                max=float(info.max),
            )
        pos_inf = work == float("inf")
        if bool(pos_inf.any().item()):
            work[pos_inf] = float(info.max)
        neg_inf = work == float("-inf")
        if bool(neg_inf.any().item()):
            work[neg_inf] = float(info.min)
        nan_mask = torch.isnan(work)
        if bool(nan_mask.any().item()):
            work[nan_mask] = 0.0
        return work.to(dtype=dst_dtype)

    def handle_micro_cast(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mask = inst.kwargs.get("mask")
        config = inst.kwargs.get("config")
        ddst = inst.kwargs.get("ddst")
        dsrc = inst.kwargs.get("dsrc")

        if not isinstance(dst, Reg):
            raise TypeError(f"{opname} requires Reg dst, got: {type(dst)}")
        if not isinstance(src, Reg):
            raise TypeError(f"{opname} requires Reg src, got: {type(src)}")
        if not isinstance(config, CastConfig):
            raise TypeError(f"{opname} requires CastConfig config, got: {type(config)}")
        if ddst is not None and str(ddst) != str(dst.dtype):
            raise ValueError(
                f"{opname} ddst mismatch: expected={dst.dtype}, instruction={ddst}"
            )
        if dsrc is not None and str(dsrc) != str(src.dtype):
            raise ValueError(
                f"{opname} dsrc mismatch: expected={src.dtype}, instruction={dsrc}"
            )

        dst_name = str(dst.dtype)
        src_name = str(src.dtype)
        if dst_name not in self._MICRO_CAST_SUPPORTED_DTYPES:
            raise NotImplementedError(f"{opname} dst dtype is not supported yet: {dst.dtype}")
        if src_name not in self._MICRO_CAST_SUPPORTED_DTYPES:
            raise NotImplementedError(f"{opname} src dtype is not supported yet: {src.dtype}")

        try:
            dst_view = self._ensure_reg_value(dst)
            src_view = self._ensure_reg_value(src)
        except ValueError as exc:
            raise NotImplementedError(f"{opname} dtype mapping is not supported yet") from exc

        src_snapshot = src_view.clone()
        src_indexable = src_snapshot
        if self._micro_cast_is_float8_dtype(src_snapshot.dtype):
            src_indexable = src_snapshot.to(dtype=torch.float32)

        dst_is_float8 = self._micro_cast_is_float8_dtype(dst_view.dtype)
        if dst_is_float8:
            dst_work = dst_view.to(dtype=torch.float32)
            dst_work.zero_()
        else:
            dst_work = dst_view
            dst_work.zero_()

        def _commit_dst() -> None:
            if not dst_is_float8:
                return
            casted = dst_work.to(dtype=dst_view.dtype)
            if casted.device != dst_view.device:
                casted = casted.to(device=dst_view.device)
            dst_view.copy_(casted)

        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, opname)
        active = self._align_mask_device(mask_bits, dst_work)
        active_idx = torch.nonzero(active, as_tuple=False).view(-1)
        if int(active_idx.numel()) == 0:
            _commit_dst()
            return

        src_size = int(src.dtype.size)
        dst_size = int(dst.dtype.size)
        if src_size <= 0 or dst_size <= 0:
            raise ValueError(
                f"{opname} invalid dtype size, src_size={src_size}, dst_size={dst_size}"
            )

        saturate = bool(getattr(config, "saturate", False))
        if src_size == dst_size:
            src_idx = active_idx
            if src_idx.device != src_indexable.device:
                src_idx = src_idx.to(device=src_indexable.device)
            values = src_indexable[src_idx]
            values = self._micro_cast_apply_dtype(values, dst_view.dtype, saturate)
            if values.dtype != dst_work.dtype or values.device != dst_work.device:
                values = values.to(dtype=dst_work.dtype, device=dst_work.device)
            dst_view_idx = active_idx
            if dst_view_idx.device != dst_work.device:
                dst_view_idx = dst_view_idx.to(device=dst_work.device)
            dst_work[dst_view_idx] = values
            _commit_dst()
            return

        if src_size < dst_size:
            if (dst_size % src_size) != 0:
                raise ValueError(
                    f"{opname} unsupported cast ratio: src_size={src_size}, dst_size={dst_size}"
                )
            ratio = dst_size // src_size
            slot = self._micro_cast_layout_slot(str(config.reg_layout), ratio)
            src_idx = active_idx * ratio + slot
            if src_idx.device != src_indexable.device:
                src_idx = src_idx.to(device=src_indexable.device)
            values = src_indexable[src_idx]
            values = self._micro_cast_apply_dtype(values, dst_view.dtype, saturate)
            if values.dtype != dst_work.dtype or values.device != dst_work.device:
                values = values.to(dtype=dst_work.dtype, device=dst_work.device)
            dst_view_idx = active_idx
            if dst_view_idx.device != dst_work.device:
                dst_view_idx = dst_view_idx.to(device=dst_work.device)
            dst_work[dst_view_idx] = values
            _commit_dst()
            return

        if (src_size % dst_size) != 0:
            raise ValueError(
                f"{opname} unsupported cast ratio: src_size={src_size}, dst_size={dst_size}"
            )
        ratio = src_size // dst_size
        slot = self._micro_cast_layout_slot(str(config.reg_layout), ratio)
        selected = (active_idx % ratio) == slot
        if not bool(selected.any().item()):
            _commit_dst()
            return
        dst_idx = active_idx[selected]
        src_idx = dst_idx // ratio
        if src_idx.device != src_indexable.device:
            src_idx = src_idx.to(device=src_indexable.device)
        values = src_indexable[src_idx]
        values = self._micro_cast_apply_dtype(values, dst_view.dtype, saturate)
        if values.dtype != dst_work.dtype or values.device != dst_work.device:
            values = values.to(dtype=dst_work.dtype, device=dst_work.device)
        dst_view_idx = dst_idx
        if dst_view_idx.device != dst_work.device:
            dst_view_idx = dst_view_idx.to(device=dst_work.device)
        dst_work[dst_view_idx] = values
        _commit_dst()

    def handle_micro_group(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst_view, src_view, mask_bits, lane_count = self._resolve_group_reg_args(inst, opname)
        active = self._align_mask_device(mask_bits, src_view)
        src_snapshot = src_view.clone()
        dst_view.zero_()

        if opname in ("micro_vcadd", "micro_vcmax", "micro_vcmin"):
            op = opname.replace("micro_vc", "")
            active_values = src_snapshot[active]
            if int(active_values.numel()) > 0:
                reduced = self._reduce_group_values(active_values, op)
                dst_view[0] = self._cast_group_scalar(reduced, dst_view)
            return

        if opname in ("micro_vcgadd", "micro_vcgmax", "micro_vcgmin"):
            op = opname.replace("micro_vcg", "")
            block_count = 8
            c0 = self._c0_lane_count(inst.kwargs["dst"].dtype)
            if lane_count != (block_count * c0):
                raise ValueError(
                    f"{opname} lane count mismatch for block reduce: "
                    f"expected={block_count * c0}, actual={lane_count}"
                )
            for block_idx in range(block_count):
                start = block_idx * c0
                end = start + c0
                block_active = active[start:end]
                block_values = src_snapshot[start:end][block_active]
                if int(block_values.numel()) == 0:
                    continue
                reduced = self._reduce_group_values(block_values, op)
                dst_view[block_idx] = self._cast_group_scalar(reduced, dst_view)
            return

        if opname == "micro_vcpadd":
            if lane_count % 2 != 0:
                raise ValueError(f"{opname} requires even lane count, got: {lane_count}")
            pair_count = lane_count // 2
            pair_values = src_snapshot.view(pair_count, 2)
            pair_active = active.view(pair_count, 2)
            masked_values = torch.where(pair_active, pair_values, torch.zeros_like(pair_values))
            reduced = masked_values.sum(dim=1)
            if reduced.dtype != dst_view.dtype:
                reduced = reduced.to(dtype=dst_view.dtype)
            if reduced.device != dst_view.device:
                reduced = reduced.to(device=dst_view.device)
            dst_view[:pair_count] = reduced
            return

        raise ValueError(f"Unsupported micro group op in vec simulator: {opname}")

    def handle_micro_dup(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, Reg):
            raise TypeError(f"micro_vdup requires Reg dst, got: {type(dst)}")
        if src is None:
            raise TypeError("micro_vdup requires src")

        dst_view = self._ensure_reg_value(dst)
        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, "micro_vdup")
        active = self._align_mask_device(mask_bits, dst_view)

        if isinstance(src, Reg):
            if src.dtype != dst.dtype:
                raise TypeError(
                    f"micro_vdup requires matching dst/src dtypes for Reg source, "
                    f"got dst={dst.dtype}, src={src.dtype}"
                )
            src_view = self._ensure_reg_value(src)
            fill_value = src_view[0].item()
        else:
            scalar_value = self._resolve_micro_scalar(src, "micro_vdup")
            fill_value = torch.tensor(
                scalar_value,
                dtype=dst_view.dtype,
                device=dst_view.device,
            ).item()

        # Read src before zeroing dst so aliasing forms like dup(reg, reg) stay stable.
        dst_view.zero_()
        if not bool(active.any().item()):
            return
        dst_view[active] = fill_value

    def handle_micro_arange(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        mode = inst.kwargs.get("mode")
        start = inst.kwargs.get("v")
        if not isinstance(dst, Reg):
            raise TypeError(f"micro_arange requires Reg dst, got: {type(dst)}")
        if not isinstance(mode, str):
            raise TypeError(f"micro_arange requires str mode, got: {type(mode)}")
        if start is None:
            raise TypeError("micro_arange requires start value v")

        dst_view = self._ensure_reg_value(dst)
        lane_count = int(dst_view.numel())
        start_value = self._resolve_micro_scalar(start, "micro_arange")

        if mode.endswith("INCREASE_ORDER"):
            increase = True
        elif mode.endswith("DECREASE_ORDER"):
            increase = False
        else:
            raise ValueError(f"micro_arange unsupported mode: {mode}")

        compute_dtype = torch.float64 if dst_view.is_floating_point() else torch.int64
        indices = torch.arange(lane_count, dtype=compute_dtype, device=dst_view.device)
        if dst_view.is_floating_point():
            base = float(start_value)
        else:
            base = int(start_value)
        out = indices + base if increase else base - indices
        dst_view.copy_(out.to(dst_view.dtype))

    def handle_micro_interleave(self, inst: "Instruction") -> None:
        opname = inst.opname
        dst0_view, dst1_view, src0_view, src1_view, lane_count = self._resolve_interleave_reg_args(
            inst, opname
        )
        half_lane = lane_count // 2
        src0_snapshot = src0_view.clone()
        src1_snapshot = src1_view.clone()
        out0 = torch.empty_like(dst0_view)
        out1 = torch.empty_like(dst1_view)

        if opname == "micro_interleave":
            out0[0::2] = src0_snapshot[:half_lane]
            out0[1::2] = src1_snapshot[:half_lane]
            out1[0::2] = src0_snapshot[half_lane:]
            out1[1::2] = src1_snapshot[half_lane:]
        elif opname == "micro_dinterleave":
            out0[:half_lane] = src0_snapshot[0::2]
            out1[:half_lane] = src0_snapshot[1::2]
            out0[half_lane:] = src1_snapshot[0::2]
            out1[half_lane:] = src1_snapshot[1::2]
        else:
            raise ValueError(f"Unsupported interleave op in vec simulator: {opname}")

        dst0_view.copy_(out0)
        dst1_view.copy_(out1)
