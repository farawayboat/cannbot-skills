# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import Any, DataTypeValue, MaskReg, Optional, Reg, torch


class RuntimeMaskRegMixin:
    def _micro_lane_count(self, dtype: DataTypeValue) -> int:
        elem_size = self._vec._dtype_size(dtype)
        if elem_size <= 0:
            raise ValueError(f"Invalid dtype element size for micro register: {elem_size}")
        lanes = 256 // elem_size
        if lanes <= 0:
            raise ValueError(f"Invalid lane count for dtype {dtype}")
        return lanes

    def _c0_lane_count(self, dtype: DataTypeValue) -> int:
        elem_size = self._vec._dtype_size(dtype)
        if elem_size <= 0:
            raise ValueError(f"Invalid dtype element size for C0: {elem_size}")
        if (32 % elem_size) != 0:
            raise ValueError(
                f"Unsupported dtype element size for 32-byte C0 unit: {elem_size}"
            )
        return 32 // elem_size

    def _mask_bits_from_mode(self, mask: MaskReg) -> torch.Tensor:
        lanes = self._micro_lane_count(mask.dtype)
        out = torch.zeros((lanes,), dtype=torch.bool)
        mode = str(getattr(mask, "init_mode", "ALL"))
        if mode == "ALL":
            out.fill_(True)
            return out
        if mode == "ALLF":
            return out
        if mode.startswith("VL") and mode[2:].isdigit():
            count = min(max(int(mode[2:]), 0), lanes)
            if count > 0:
                out[:count] = True
            return out
        if mode == "H":
            count = lanes // 2
            if count > 0:
                out[:count] = True
            return out
        if mode == "Q":
            count = lanes // 4
            if count > 0:
                out[:count] = True
            return out
        if mode == "M3":
            out[::3] = True
            return out
        if mode == "M4":
            out[::4] = True
            return out
        out.fill_(True)
        return out

    def _resolve_micro_mask_bits(
        self,
        mask: Any,
        dtype: DataTypeValue,
        label: str,
    ) -> torch.Tensor:
        lanes = self._micro_lane_count(dtype)
        if mask is None:
            return torch.ones((lanes,), dtype=torch.bool)
        if not isinstance(mask, MaskReg):
            raise TypeError(f"{label} mask must be MaskReg, got: {type(mask)}")
        if mask.name in self.mask_values:
            bits = self.mask_values[mask.name]
        else:
            bits = self._mask_bits_from_mode(mask)
        if not isinstance(bits, torch.Tensor):
            raise TypeError(f"{label} resolved mask must be torch.Tensor, got: {type(bits)}")
        if bits.dtype != torch.bool:
            raise TypeError(f"{label} resolved mask must be bool tensor, got: {bits.dtype}")
        if bits.dim() != 1:
            raise ValueError(f"{label} resolved mask must be 1D tensor, got dim={bits.dim()}")
        if int(bits.numel()) != lanes:
            raise ValueError(
                f"{label} resolved mask lane count mismatch: "
                f"expected={lanes}, actual={int(bits.numel())}"
            )
        return bits

    def _expand_mask_bits_c0(
        self,
        mask_bits: torch.Tensor,
        dtype: DataTypeValue,
        label: str,
    ) -> torch.Tensor:
        if not isinstance(mask_bits, torch.Tensor):
            raise TypeError(f"{label} mask_bits must be torch.Tensor, got: {type(mask_bits)}")
        if mask_bits.dtype != torch.bool:
            raise TypeError(f"{label} mask_bits must be bool tensor, got: {mask_bits.dtype}")
        if mask_bits.dim() != 1:
            raise ValueError(f"{label} mask_bits must be 1D tensor, got dim={mask_bits.dim()}")
        lanes = int(mask_bits.numel())
        c0 = self._c0_lane_count(dtype)
        if lanes % c0 != 0:
            raise ValueError(
                f"{label} lane count must be divisible by C0, got lanes={lanes}, c0={c0}"
            )
        blocks = mask_bits.view(lanes // c0, c0)
        enabled_blocks = blocks.any(dim=1, keepdim=True)
        return enabled_blocks.expand(-1, c0).reshape(-1)

    @staticmethod
    def _align_mask_device(mask_bits: torch.Tensor, tensor: torch.Tensor) -> torch.Tensor:
        if mask_bits.device == tensor.device:
            return mask_bits
        return mask_bits.to(device=tensor.device)

    def _ensure_reg_value(self, reg: Reg) -> torch.Tensor:
        if not isinstance(reg, Reg):
            raise TypeError(f"reg must be Reg, got: {type(reg)}")
        expected_dtype = self._vec._to_torch_dtype(reg.dtype)
        expected_len = self._micro_lane_count(reg.dtype)
        out = self.reg_values.get(reg.name)
        if out is None:
            out = torch.zeros((expected_len,), dtype=expected_dtype)
            self.reg_values[reg.name] = out
            return out
        if out.dtype != expected_dtype:
            raise TypeError(
                f"Reg {reg.name} dtype mismatch in vec simulator: "
                f"expected={expected_dtype}, actual={out.dtype}"
            )
        if int(out.numel()) != expected_len:
            raise ValueError(
                f"Reg {reg.name} lane count mismatch in vec simulator: "
                f"expected={expected_len}, actual={int(out.numel())}"
            )
        return out

    def _ensure_mask_value(self, reg: MaskReg) -> torch.Tensor:
        if not isinstance(reg, MaskReg):
            raise TypeError(f"reg must be MaskReg, got: {type(reg)}")
        expected_len = self._micro_lane_count(reg.dtype)
        out = self.mask_values.get(reg.name)
        if out is None:
            out = self._mask_bits_from_mode(reg)
            self.mask_values[reg.name] = out
        if not isinstance(out, torch.Tensor):
            raise TypeError(
                f"MaskReg {reg.name} value must be torch.Tensor, got: {type(out)}"
            )
        if out.dtype != torch.bool:
            raise TypeError(
                f"MaskReg {reg.name} value must be bool tensor, got: {out.dtype}"
            )
        if out.dim() != 1:
            raise ValueError(
                f"MaskReg {reg.name} value must be 1D tensor, got dim={out.dim()}"
            )
        if int(out.numel()) != expected_len:
            raise ValueError(
                f"MaskReg {reg.name} lane count mismatch in vec simulator: "
                f"expected={expected_len}, actual={int(out.numel())}"
            )
        return out
