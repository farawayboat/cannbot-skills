# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import MaskReg, Reg, Tensor, torch


class RuntimeDataOpsMixin:
    def _clear_reg_namespace(self, base_name: str) -> None:
        if not isinstance(base_name, str):
            raise TypeError(f"base_name must be str, got: {type(base_name)}")
        stale_keys = [
            key for key in self.reg_values
            if key == base_name or key.startswith(base_name + "[")
        ]
        for key in stale_keys:
            del self.reg_values[key]

    @staticmethod
    def _is_float8_dtype(dtype: torch.dtype) -> bool:
        return str(dtype).startswith("torch.float8_")

    @classmethod
    def _gather_1d(cls, view: torch.Tensor, indices: torch.Tensor) -> torch.Tensor:
        if not isinstance(indices, torch.Tensor):
            raise TypeError("gather indices must be torch.Tensor, got: {}".format(type(indices)))
        gather_idx = indices
        if gather_idx.dtype != torch.long:
            gather_idx = gather_idx.to(dtype=torch.long)
        if gather_idx.device != view.device:
            gather_idx = gather_idx.to(device=view.device)
        if cls._is_float8_dtype(view.dtype):
            return view.view(torch.uint8)[gather_idx].view(view.dtype)
        return view[gather_idx]

    @classmethod
    def _mask_select_1d(cls, view: torch.Tensor, mask_bits: torch.Tensor) -> torch.Tensor:
        if not isinstance(mask_bits, torch.Tensor):
            raise TypeError("mask_bits must be torch.Tensor, got: {}".format(type(mask_bits)))
        active_idx = torch.nonzero(mask_bits, as_tuple=False).view(-1)
        if int(active_idx.numel()) == 0:
            return view[:0]
        return cls._gather_1d(view, active_idx)

    @classmethod
    def _scatter_1d(cls, dst: torch.Tensor, indices: torch.Tensor, values: torch.Tensor) -> None:
        if not isinstance(indices, torch.Tensor):
            raise TypeError("scatter indices must be torch.Tensor, got: {}".format(type(indices)))
        scatter_idx = indices
        if scatter_idx.dtype != torch.long:
            scatter_idx = scatter_idx.to(dtype=torch.long)
        if scatter_idx.device != dst.device:
            scatter_idx = scatter_idx.to(device=dst.device)

        write_values = values
        if write_values.dtype != dst.dtype or write_values.device != dst.device:
            write_values = write_values.to(dtype=dst.dtype, device=dst.device)

        if cls._is_float8_dtype(dst.dtype):
            dst.view(torch.uint8)[scatter_idx] = write_values.contiguous().view(torch.uint8)
            return
        dst[scatter_idx] = write_values

    def handle_create_reg(self, inst: "Instruction") -> None:
        reg = inst.kwargs.get("reg")
        if not isinstance(reg, Reg):
            raise TypeError(f"create_reg requires Reg value, got: {type(reg)}")
        expected_dtype = self._vec._to_torch_dtype(reg.dtype)
        expected_len = self._micro_lane_count(reg.dtype)
        self._clear_reg_namespace(reg.name)
        self.reg_values[reg.name] = torch.zeros((expected_len,), dtype=expected_dtype)

    def handle_create_reglist(self, inst: "Instruction") -> None:
        from ....utils.reg import RegList

        reglist = inst.kwargs.get("reglist")
        if not isinstance(reglist, RegList):
            raise TypeError(f"create_reglist requires RegList value, got: {type(reglist)}")
        expected_dtype = self._vec._to_torch_dtype(reglist.dtype)
        expected_len = self._micro_lane_count(reglist.dtype)
        self._clear_reg_namespace(reglist.name)
        for idx in range(reglist.length):
            reg = object.__new__(Reg)
            reg.dtype = reglist.dtype
            reg.name = f"{reglist.name}[{idx}]"
            self.reg_values[reg.name] = torch.zeros((expected_len,), dtype=expected_dtype)

    def handle_create_maskreg(self, inst: "Instruction") -> None:
        reg = inst.kwargs.get("reg")
        if not isinstance(reg, MaskReg):
            raise TypeError(f"create_maskreg requires MaskReg value, got: {type(reg)}")
        self.mask_values[reg.name] = self._mask_bits_from_mode(reg)

    def handle_micro_slice_tensor(self, inst: "Instruction") -> None:
        src = inst.kwargs.get("src")
        out = inst.kwargs.get("out")
        offset = inst.kwargs.get("offset")
        if not isinstance(src, Tensor):
            raise TypeError(f"micro_slice_tensor requires Tensor src, got: {type(src)}")
        if not isinstance(out, Tensor):
            raise TypeError(f"micro_slice_tensor requires Tensor out, got: {type(out)}")
        src_view = self.lookup_tensor_view(src)
        src_flat = self._flat_view(src_view, "micro_slice_tensor src")
        linear_offset = self._resolve_linear_offset(
            getattr(src, "shape", None),
            offset,
            "micro_slice_tensor",
        )
        if linear_offset < 0 or linear_offset > int(src_flat.numel()):
            raise ValueError(
                "micro_slice_tensor linear offset out of range: "
                f"offset={linear_offset}, src_numel={int(src_flat.numel())}"
            )
        self._vec.buffer_views[out.name] = src_flat[linear_offset:]

    def _c0_block_copy_indices(
        self,
        lane_indices: torch.Tensor,
        dtype,
        blk_stride: int,
        label: str,
    ) -> torch.Tensor:
        if not isinstance(lane_indices, torch.Tensor):
            raise TypeError(f"{label} lane_indices must be torch.Tensor, got: {type(lane_indices)}")
        if lane_indices.dim() != 1:
            raise ValueError(f"{label} lane_indices must be 1D tensor, got dim={lane_indices.dim()}")
        if blk_stride <= 0:
            raise ValueError(f"{label} blk_stride must be positive, got: {blk_stride}")
        indices = lane_indices
        if indices.dtype != torch.long:
            indices = indices.to(dtype=torch.long)
        c0 = self._c0_lane_count(dtype)
        block_indices = indices // c0
        inner_indices = indices % c0
        return block_indices * (blk_stride * c0) + inner_indices

    def handle_micro_ub2reg(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mask = inst.kwargs.get("mask")
        blk_stride = self._vec._resolve_int(inst.kwargs.get("blk_stride"), "micro_ub2reg blk_stride")
        if not isinstance(dst, Reg):
            raise TypeError(f"micro_ub2reg requires Reg dst, got: {type(dst)}")
        if not isinstance(src, Tensor):
            raise TypeError(f"micro_ub2reg requires Tensor src, got: {type(src)}")
        if blk_stride <= 0:
            raise ValueError(f"micro_ub2reg blk_stride must be positive, got: {blk_stride}")
        src_flat = self._flat_view(self.lookup_tensor_view(src), "micro_ub2reg src")
        reg_view = self._ensure_reg_value(dst)
        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, "micro_ub2reg")
        mask_bits = self._align_mask_device(mask_bits, src_flat)
        lane_count = int(reg_view.numel())
        if blk_stride == 1 and bool(mask_bits.all().item()):
            if lane_count > int(src_flat.numel()):
                raise ValueError(
                    "micro_ub2reg source view too small for full-mask contiguous copy: "
                    f"need={lane_count}, src_numel={int(src_flat.numel())}"
                )
            values = src_flat[:lane_count]
            if values.dtype != reg_view.dtype:
                values = values.to(reg_view.dtype)
            reg_view.copy_(values)
            return
        mask_bits = self._expand_mask_bits_c0(mask_bits, dst.dtype, "micro_ub2reg")
        active_idx = torch.nonzero(mask_bits, as_tuple=False).view(-1)
        reg_view.zero_()
        if int(active_idx.numel()) == 0:
            return
        src_indices = self._c0_block_copy_indices(
            active_idx, dst.dtype, blk_stride, "micro_ub2reg"
        )
        max_index = int(src_indices.max().item())
        if max_index >= int(src_flat.numel()):
            raise ValueError(
                "micro_ub2reg source view too small: "
                f"need_index={max_index}, src_numel={int(src_flat.numel())}"
            )
        values = self._gather_1d(src_flat, src_indices)
        if values.dtype != reg_view.dtype:
            values = values.to(reg_view.dtype)
        self._scatter_1d(reg_view, active_idx, values)

    def handle_micro_datacopygather(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        index = inst.kwargs.get("index")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, Reg):
            raise TypeError(f"micro_datacopygather requires Reg dst, got: {type(dst)}")
        if not isinstance(src, Tensor):
            raise TypeError(f"micro_datacopygather requires Tensor src, got: {type(src)}")
        if not isinstance(index, Reg):
            raise TypeError(f"micro_datacopygather requires Reg index, got: {type(index)}")

        src_flat = self._flat_view(self.lookup_tensor_view(src), "micro_datacopygather src")
        dst_view = self._ensure_reg_value(dst)
        index_view = self._ensure_reg_value(index)

        lane_count = int(dst_view.numel())
        index_lane_count = int(index_view.numel())
        if index_lane_count != lane_count:
            raise ValueError(
                "micro_datacopygather index lane count mismatch: "
                f"dst_lanes={lane_count}, index_lanes={index_lane_count}"
            )
        if index_view.dtype == torch.bool or torch.is_floating_point(index_view):
            raise TypeError(
                "micro_datacopygather index Reg must have integer dtype, "
                f"got: {index_view.dtype}"
            )

        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, "micro_datacopygather")
        mask_bits = self._align_mask_device(mask_bits, dst_view)
        active_idx = torch.nonzero(mask_bits, as_tuple=False).view(-1)

        dst_view.zero_()
        if int(active_idx.numel()) == 0:
            return

        src_select = active_idx
        if src_select.device != index_view.device:
            src_select = src_select.to(device=index_view.device)
        gathered_indices = index_view[src_select].to(dtype=torch.long)

        min_index = int(gathered_indices.min().item())
        max_index = int(gathered_indices.max().item())
        src_numel = int(src_flat.numel())
        if min_index < 0 or max_index >= src_numel:
            raise ValueError(
                "micro_datacopygather index out of range: "
                f"min_index={min_index}, max_index={max_index}, src_numel={src_numel}"
            )

        gather_idx = gathered_indices
        if gather_idx.device != src_flat.device:
            gather_idx = gather_idx.to(device=src_flat.device)
        values = self._gather_1d(src_flat, gather_idx)
        if values.dtype != dst_view.dtype or values.device != dst_view.device:
            values = values.to(dtype=dst_view.dtype, device=dst_view.device)

        dst_select = active_idx
        if dst_select.device != dst_view.device:
            dst_select = dst_select.to(device=dst_view.device)
        self._scatter_1d(dst_view, dst_select, values)

    def handle_micro_datacopyscatter(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        index = inst.kwargs.get("index")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, Tensor):
            raise TypeError(f"micro_datacopyscatter requires Tensor dst, got: {type(dst)}")
        if not isinstance(src, Reg):
            raise TypeError(f"micro_datacopyscatter requires Reg src, got: {type(src)}")
        if not isinstance(index, Reg):
            raise TypeError(f"micro_datacopyscatter requires Reg index, got: {type(index)}")

        dst_flat = self._flat_view(self.lookup_tensor_view(dst), "micro_datacopyscatter dst")
        src_view = self._ensure_reg_value(src)
        index_view = self._ensure_reg_value(index)

        lane_count = int(src_view.numel())
        index_lane_count = int(index_view.numel())
        if index_lane_count != lane_count:
            raise ValueError(
                "micro_datacopyscatter index lane count mismatch: "
                f"src_lanes={lane_count}, index_lanes={index_lane_count}"
            )
        if index_view.dtype == torch.bool or torch.is_floating_point(index_view):
            raise TypeError(
                "micro_datacopyscatter index Reg must have integer dtype, "
                f"got: {index_view.dtype}"
            )

        mask_bits = self._resolve_micro_mask_bits(mask, src.dtype, "micro_datacopyscatter")
        mask_bits = self._align_mask_device(mask_bits, src_view)
        active_idx = torch.nonzero(mask_bits, as_tuple=False).view(-1)
        if int(active_idx.numel()) == 0:
            return

        src_select = active_idx
        if src_select.device != src_view.device:
            src_select = src_select.to(device=src_view.device)
        src_values = self._gather_1d(src_view, src_select)

        index_select = active_idx
        if index_select.device != index_view.device:
            index_select = index_select.to(device=index_view.device)
        scatter_indices = index_view[index_select].to(dtype=torch.long)

        min_index = int(scatter_indices.min().item())
        max_index = int(scatter_indices.max().item())
        dst_numel = int(dst_flat.numel())
        if min_index < 0 or max_index >= dst_numel:
            raise ValueError(
                "micro_datacopyscatter index out of range: "
                f"min_index={min_index}, max_index={max_index}, dst_numel={dst_numel}"
            )

        if src_values.dtype != dst_flat.dtype or src_values.device != dst_flat.device:
            src_values = src_values.to(dtype=dst_flat.dtype, device=dst_flat.device)
        if scatter_indices.device != dst_flat.device:
            scatter_indices = scatter_indices.to(device=dst_flat.device)

        # Keep deterministic lane-order writes when indices are duplicated.
        for lane in range(int(scatter_indices.numel())):
            dst_idx = int(scatter_indices[lane].item())
            self._scatter_1d(
                dst_flat,
                torch.tensor([dst_idx], dtype=torch.long, device=dst_flat.device),
                src_values[lane : lane + 1],
            )

    def handle_micro_gather(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        index = inst.kwargs.get("index")
        if not isinstance(dst, Reg):
            raise TypeError(f"micro_gather requires Reg dst, got: {type(dst)}")
        if not isinstance(src, Reg):
            raise TypeError(f"micro_gather requires Reg src, got: {type(src)}")
        if not isinstance(index, Reg):
            raise TypeError(f"micro_gather requires Reg index, got: {type(index)}")
        if dst.dtype != src.dtype:
            raise TypeError("micro_gather requires matching dst/src dtypes")

        dst_view = self._ensure_reg_value(dst)
        src_view = self._ensure_reg_value(src)
        index_view = self._ensure_reg_value(index)

        lane_count = int(dst_view.numel())
        src_lane_count = int(src_view.numel())
        index_lane_count = int(index_view.numel())
        if src_lane_count != lane_count or index_lane_count != lane_count:
            raise ValueError(
                "micro_gather lane count mismatch: "
                f"dst_lanes={lane_count}, src_lanes={src_lane_count}, index_lanes={index_lane_count}"
            )
        if index_view.dtype == torch.bool or torch.is_floating_point(index_view):
            raise TypeError(
                "micro_gather index Reg must have integer dtype, "
                f"got: {index_view.dtype}"
            )

        gather_indices = index_view.to(dtype=torch.long)
        min_index = int(gather_indices.min().item())
        max_index = int(gather_indices.max().item())
        if min_index < 0 or max_index >= lane_count:
            raise ValueError(
                "micro_gather index out of range: "
                f"min_index={min_index}, max_index={max_index}, lane_count={lane_count}"
            )

        # Snapshot source first so dst==src alias keeps gather semantics.
        src_snapshot = src_view.clone()
        gather_idx = gather_indices
        if gather_idx.device != src_snapshot.device:
            gather_idx = gather_idx.to(device=src_snapshot.device)
        values = self._gather_1d(src_snapshot, gather_idx)
        if values.dtype != dst_view.dtype or values.device != dst_view.device:
            values = values.to(dtype=dst_view.dtype, device=dst_view.device)
        dst_view.copy_(values)

    def handle_micro_gathermask(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mask = inst.kwargs.get("mask")
        if not isinstance(dst, Reg):
            raise TypeError(f"micro_gathermask requires Reg dst, got: {type(dst)}")
        if not isinstance(src, Reg):
            raise TypeError(f"micro_gathermask requires Reg src, got: {type(src)}")
        if dst.dtype != src.dtype:
            raise TypeError("micro_gathermask requires matching dst/src dtypes")

        dst_view = self._ensure_reg_value(dst)
        src_view = self._ensure_reg_value(src)
        lane_count = int(dst_view.numel())
        src_lane_count = int(src_view.numel())
        if src_lane_count != lane_count:
            raise ValueError(
                "micro_gathermask lane count mismatch: "
                f"dst_lanes={lane_count}, src_lanes={src_lane_count}"
            )

        mask_bits = self._resolve_micro_mask_bits(mask, dst.dtype, "micro_gathermask")
        mask_bits = self._align_mask_device(mask_bits, src_view)

        # Snapshot source first so dst==src alias keeps gathermask semantics.
        src_snapshot = src_view.clone()
        selected = self._mask_select_1d(src_snapshot, mask_bits)
        if selected.dtype != dst_view.dtype or selected.device != dst_view.device:
            selected = selected.to(dtype=dst_view.dtype, device=dst_view.device)

        dst_view.zero_()
        selected_count = int(selected.numel())
        if selected_count == 0:
            return
        dst_view[:selected_count].copy_(selected)

    def handle_micro_ub2regcont(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mode = inst.kwargs.get("mode")
        if not isinstance(dst, Reg):
            raise TypeError(f"micro_ub2regcont requires Reg dst, got: {type(dst)}")
        if not isinstance(src, Tensor):
            raise TypeError(f"micro_ub2regcont requires Tensor src, got: {type(src)}")
        if not isinstance(mode, str):
            raise TypeError(f"micro_ub2regcont requires str mode, got: {type(mode)}")
        mode_name = mode.strip().upper()
        src_flat = self._flat_view(self.lookup_tensor_view(src), "micro_ub2regcont src")
        reg_view = self._ensure_reg_value(dst)
        reg_view.zero_()
        lane_count = int(reg_view.numel())
        elem_size = int(self._vec._dtype_size(dst.dtype))

        supported_mode_elem_size = {
            "DIST_DS_B8": 1,
            "DIST_DS_B16": 2,
            "DIST_US_B8": 1,
            "DIST_US_B16": 2,
            "DIST_BRC_B8": 1,
            "DIST_BRC_B16": 2,
            "DIST_BRC_B32": 4,
            "DIST_E2B_B16": 2,
            "DIST_E2B_B32": 4,
            "DIST_UNPACK_B8": 1,
            "DIST_UNPACK_B16": 2,
            "DIST_UNPACK_B32": 4,
            "DIST_UNPACK4_B8": 1,
        }
        expected_elem_size = supported_mode_elem_size.get(mode_name)
        if expected_elem_size is None:
            raise NotImplementedError(f"micro_ub2regcont mode is not supported yet: {mode}")
        if elem_size != expected_elem_size:
            raise ValueError(
                f"micro_ub2regcont mode/dtype mismatch: "
                f"mode={mode_name}, expected_elem_size={expected_elem_size}, actual_elem_size={elem_size}"
            )

        def _require_source_elements(required: int) -> None:
            actual = int(src_flat.numel())
            if actual < required:
                raise ValueError(
                    "micro_ub2regcont source view too small: "
                    f"mode={mode_name}, required={required}, actual={actual}"
                )

        def _to_reg_dtype_and_device(values: torch.Tensor) -> torch.Tensor:
            out = values
            if out.dtype != reg_view.dtype:
                out = out.to(dtype=reg_view.dtype)
            if out.device != reg_view.device:
                out = out.to(device=reg_view.device)
            return out

        if mode_name.startswith("DIST_BRC_"):
            _require_source_elements(1)
            fill = _to_reg_dtype_and_device(src_flat[:1]).repeat(lane_count)
            reg_view.copy_(fill)
            return

        if mode_name.startswith("DIST_DS_"):
            _require_source_elements(lane_count * 2)
            src_idx = torch.arange(lane_count, device=src_flat.device, dtype=torch.long) * 2
            values = _to_reg_dtype_and_device(self._gather_1d(src_flat, src_idx))
            reg_view.copy_(values)
            return

        if mode_name.startswith("DIST_US_"):
            if lane_count % 2 != 0:
                raise ValueError(
                    f"micro_ub2regcont {mode_name} requires even lane count, got: {lane_count}"
                )
            required = lane_count // 2
            _require_source_elements(required)
            values = _to_reg_dtype_and_device(src_flat[:required])
            reg_view.copy_(values.repeat_interleave(2))
            return

        if mode_name.startswith("DIST_UNPACK4_"):
            if lane_count % 4 != 0:
                raise ValueError(
                    f"micro_ub2regcont {mode_name} requires lane count divisible by 4, got: {lane_count}"
                )
            required = lane_count // 4
            _require_source_elements(required)
            values = _to_reg_dtype_and_device(src_flat[:required])
            self._scatter_1d(
                reg_view,
                torch.arange(0, lane_count, 4, device=reg_view.device, dtype=torch.long),
                values,
            )
            return

        if mode_name.startswith("DIST_UNPACK_"):
            if lane_count % 2 != 0:
                raise ValueError(
                    f"micro_ub2regcont {mode_name} requires even lane count, got: {lane_count}"
                )
            required = lane_count // 2
            _require_source_elements(required)
            values = _to_reg_dtype_and_device(src_flat[:required])
            self._scatter_1d(
                reg_view,
                torch.arange(0, lane_count, 2, device=reg_view.device, dtype=torch.long),
                values,
            )
            return

        if mode_name.startswith("DIST_E2B_"):
            c0 = self._c0_lane_count(dst.dtype)
            if lane_count % c0 != 0:
                raise ValueError(
                    f"micro_ub2regcont {mode_name} requires lane count divisible by c0, "
                    f"got lanes={lane_count}, c0={c0}"
                )
            block_count = lane_count // c0
            _require_source_elements(block_count)
            values = _to_reg_dtype_and_device(src_flat[:block_count])
            reg_view.copy_(values.view(block_count, 1).expand(block_count, c0).reshape(-1))
            return

        raise NotImplementedError(f"micro_ub2regcont mode is not supported yet: {mode}")

    def handle_micro_reg2ub(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mask = inst.kwargs.get("mask")
        blk_stride = self._vec._resolve_int(inst.kwargs.get("blk_stride"), "micro_reg2ub blk_stride")
        if not isinstance(dst, Tensor):
            raise TypeError(f"micro_reg2ub requires Tensor dst, got: {type(dst)}")
        if not isinstance(src, Reg):
            raise TypeError(f"micro_reg2ub requires Reg src, got: {type(src)}")
        if blk_stride <= 0:
            raise ValueError(f"micro_reg2ub blk_stride must be positive, got: {blk_stride}")
        dst_flat = self._flat_view(self.lookup_tensor_view(dst), "micro_reg2ub dst")
        reg_view = self._ensure_reg_value(src)
        mask_bits = self._resolve_micro_mask_bits(mask, src.dtype, "micro_reg2ub")
        mask_bits = self._align_mask_device(mask_bits, dst_flat)
        lane_count = int(reg_view.numel())
        if blk_stride == 1 and bool(mask_bits.all().item()):
            if lane_count > int(dst_flat.numel()):
                raise ValueError(
                    "micro_reg2ub destination view too small for full-mask contiguous store: "
                    f"need={lane_count}, dst_numel={int(dst_flat.numel())}"
                )
            values = reg_view
            if values.dtype != dst_flat.dtype:
                values = values.to(dst_flat.dtype)
            dst_flat[:lane_count].copy_(values)
            return
        mask_bits = self._expand_mask_bits_c0(mask_bits, src.dtype, "micro_reg2ub")
        active_idx = torch.nonzero(mask_bits, as_tuple=False).view(-1)
        if int(active_idx.numel()) == 0:
            return
        dst_indices = self._c0_block_copy_indices(
            active_idx, src.dtype, blk_stride, "micro_reg2ub"
        )
        max_index = int(dst_indices.max().item())
        if max_index >= int(dst_flat.numel()):
            raise ValueError(
                "micro_reg2ub destination view too small: "
                f"need_index={max_index}, dst_numel={int(dst_flat.numel())}"
            )
        reg_indices = active_idx
        if reg_indices.device != reg_view.device:
            reg_indices = reg_indices.to(device=reg_view.device)
        values = self._gather_1d(reg_view, reg_indices)
        if values.dtype != dst_flat.dtype:
            values = values.to(dst_flat.dtype)
        self._scatter_1d(dst_flat, dst_indices, values)

    def handle_micro_reg2ubcont(self, inst: "Instruction") -> None:
        dst = inst.kwargs.get("dst")
        src = inst.kwargs.get("src")
        mask = inst.kwargs.get("mask")
        mode = inst.kwargs.get("mode")
        if not isinstance(dst, Tensor):
            raise TypeError(f"micro_reg2ubcont requires Tensor dst, got: {type(dst)}")
        if not isinstance(src, Reg):
            raise TypeError(f"micro_reg2ubcont requires Reg src, got: {type(src)}")
        if not isinstance(mode, str):
            raise TypeError(f"micro_reg2ubcont requires str mode, got: {type(mode)}")

        mode_name = mode.strip().upper()
        dst_flat = self._flat_view(self.lookup_tensor_view(dst), "micro_reg2ubcont dst")
        reg_view = self._ensure_reg_value(src)
        lane_count = int(reg_view.numel())
        elem_size = int(self._vec._dtype_size(src.dtype))

        supported_mode_elem_size = {
            "DIST_PACK_B16": 1,
            "DIST_PACK_B32": 2,
            "DIST_PACK_B64": 4,
            "DIST_PACK4_B32": 1,
            "DIST_FIRST_ELEMENT_B8": 1,
            "DIST_FIRST_ELEMENT_B16": 2,
            "DIST_FIRST_ELEMENT_B32": 4,
            "DIST_NORM_B8": 1,
            "DIST_NORM_B16": 2,
            "DIST_NORM_B32": 4,
        }
        expected_elem_size = supported_mode_elem_size.get(mode_name)
        if expected_elem_size is None:
            raise NotImplementedError(f"micro_reg2ubcont mode is not supported yet: {mode}")
        if elem_size != expected_elem_size:
            raise ValueError(
                f"micro_reg2ubcont mode/dtype mismatch: "
                f"mode={mode_name}, expected_elem_size={expected_elem_size}, actual_elem_size={elem_size}"
            )

        mask_bits = self._resolve_micro_mask_bits(mask, src.dtype, "micro_reg2ubcont")
        mask_bits = self._expand_mask_bits_c0(mask_bits, src.dtype, "micro_reg2ubcont")
        mask_bits = self._align_mask_device(mask_bits, reg_view)

        if mode_name.startswith("DIST_NORM_"):
            src_indices = torch.arange(lane_count, device=reg_view.device, dtype=torch.long)
            dst_indices = src_indices.clone()
        elif mode_name.startswith("DIST_PACK4_"):
            if lane_count % 4 != 0:
                raise ValueError(
                    f"micro_reg2ubcont {mode_name} requires lane count divisible by 4, got: {lane_count}"
                )
            out_count = lane_count // 4
            dst_indices = torch.arange(out_count, device=reg_view.device, dtype=torch.long)
            src_indices = dst_indices * 4
        elif mode_name.startswith("DIST_PACK_"):
            if lane_count % 2 != 0:
                raise ValueError(
                    f"micro_reg2ubcont {mode_name} requires even lane count, got: {lane_count}"
                )
            out_count = lane_count // 2
            dst_indices = torch.arange(out_count, device=reg_view.device, dtype=torch.long)
            src_indices = dst_indices * 2
        elif mode_name.startswith("DIST_FIRST_ELEMENT_"):
            src_indices = torch.zeros((1,), device=reg_view.device, dtype=torch.long)
            dst_indices = torch.zeros((1,), device=reg_view.device, dtype=torch.long)
        else:
            raise NotImplementedError(f"micro_reg2ubcont mode is not supported yet: {mode}")

        selected = mask_bits[src_indices]
        selected_src = src_indices[selected]
        selected_dst = dst_indices[selected]
        if int(selected_dst.numel()) == 0:
            return

        max_dst = int(selected_dst.max().item())
        if max_dst >= int(dst_flat.numel()):
            raise ValueError(
                "micro_reg2ubcont destination view too small: "
                f"mode={mode_name}, need_index={max_dst}, dst_numel={int(dst_flat.numel())}"
            )

        reg_indices = selected_src
        if reg_indices.device != reg_view.device:
            reg_indices = reg_indices.to(device=reg_view.device)
        values = self._gather_1d(reg_view, reg_indices)

        dst_work = dst_flat
        dst_is_float8 = self._is_float8_dtype(dst_flat.dtype)
        if dst_is_float8:
            dst_work = dst_flat.to(dtype=torch.float32)

        if values.dtype != dst_work.dtype or values.device != dst_work.device:
            values = values.to(dtype=dst_work.dtype, device=dst_work.device)

        out_indices = selected_dst
        if out_indices.device != dst_work.device:
            out_indices = out_indices.to(device=dst_work.device)
        dst_work[out_indices] = values
        if dst_is_float8:
            casted = dst_work.to(dtype=dst_flat.dtype)
            if casted.device != dst_flat.device:
                casted = casted.to(device=dst_flat.device)
            dst_flat.copy_(casted)
