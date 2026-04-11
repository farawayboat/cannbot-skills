# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from typing import Dict


_OP_HANDLER_MAP: Dict[str, str] = {
    "create_reg": "handle_create_reg",
    "create_reglist": "handle_create_reglist",
    "create_maskreg": "handle_create_maskreg",
    "micro_slice_tensor": "handle_micro_slice_tensor",
    "micro_ub2reg": "handle_micro_ub2reg",
    "micro_datacopygather": "handle_micro_datacopygather",
    "micro_datacopyscatter": "handle_micro_datacopyscatter",
    "micro_gather": "handle_micro_gather",
    "micro_gathermask": "handle_micro_gathermask",
    "micro_ub2regcont": "handle_micro_ub2regcont",
    "micro_reg2ub": "handle_micro_reg2ub",
    "micro_reg2ubcont": "handle_micro_reg2ubcont",
    "micro_compare": "handle_micro_compare",
    "micro_compares": "handle_micro_compare",
    "micro_select": "handle_micro_select",
    "micro_vdup": "handle_micro_dup",
    "micro_interleave": "handle_micro_interleave",
    "micro_dinterleave": "handle_micro_interleave",
    "micro_cast": "handle_micro_cast",
    "micro_arange": "handle_micro_arange",
    "micro_updatemask": "handle_micro_updatemask",
    "micro_movemaskspr": "handle_micro_movemaskspr",
}

for _op in (
    "micro_vexp",
    "micro_vabs",
    "micro_vrelu",
    "micro_vsqrt",
    "micro_vln",
    "micro_vlog",
    "micro_vlog2",
    "micro_vlog10",
    "micro_vneg",
    "micro_vnot",
    "micro_vcopy",
):
    _OP_HANDLER_MAP[_op] = "handle_micro_unary"

for _op in (
    "micro_vmax",
    "micro_vmin",
    "micro_vadd",
    "micro_vsub",
    "micro_vmul",
    "micro_vdiv",
    "micro_vand",
    "micro_vor",
    "micro_vxor",
    "micro_vprelu",
):
    _OP_HANDLER_MAP[_op] = "handle_micro_binary"

for _op in (
    "micro_vmaxs",
    "micro_vmins",
    "micro_vadds",
    "micro_vmuls",
    "micro_vlrelu",
    "micro_shiftls",
    "micro_shiftrs",
    "micro_vaxpy",
):
    _OP_HANDLER_MAP[_op] = "handle_micro_unaryscalar"

for _op in (
    "micro_vcadd",
    "micro_vcmax",
    "micro_vcmin",
    "micro_vcgadd",
    "micro_vcgmax",
    "micro_vcgmin",
    "micro_vcpadd",
):
    _OP_HANDLER_MAP[_op] = "handle_micro_group"

for _op in ("micro_masknot", "micro_maskmov"):
    _OP_HANDLER_MAP[_op] = "handle_micro_mask_unary"

for _op in ("micro_maskand", "micro_maskor", "micro_maskxor", "micro_masksel"):
    _OP_HANDLER_MAP[_op] = "handle_micro_mask_binary"

for _op in ("micro_maskinterl", "micro_maskdeinterl"):
    _OP_HANDLER_MAP[_op] = "handle_micro_mask_interleave"

for _op in ("micro_maskpack", "micro_maskunpack"):
    _OP_HANDLER_MAP[_op] = "handle_micro_mask_pack_unpack"


class RuntimeDispatchMixin:
    def handle_inst(self, inst: "Instruction") -> bool:
        opname = inst.opname
        if opname == "call_micro":
            if self.active_context() is None:
                return False
            self.execute_call_micro_payload(self.build_call_micro_payload(inst))
            return True

        handler_name = _OP_HANDLER_MAP.get(opname)
        if isinstance(handler_name, str):
            getattr(self, handler_name)(inst)
            return True

        if opname.startswith("micro_"):
            raise NotImplementedError(f"Unsupported micro op in vec simulator: {opname}")
        return False

