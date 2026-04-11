# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from ...utils.reg import Reg
from ...utils.instruction import Instruction
from .microutils import require_micro


def deinterleave(dst0: Reg, dst1: Reg, src0: Reg, src1: Reg) -> None:
    micro = require_micro()
    for name, reg in ("dst0", dst0), ("dst1", dst1), ("src0", src0), ("src1", src1):
        if not isinstance(reg, Reg):
            raise TypeError(f"{name} must be Reg type, current type: {type(reg)}")
    if dst0.dtype != dst1.dtype or src0.dtype != src1.dtype or dst0.dtype != src0.dtype:
        raise ValueError("dst/src data types must match")
    micro.instructions.append(
        Instruction("micro_dinterleave", dst0=dst0, dst1=dst1, src0=src0, src1=src1)
    )


def interleave(dst0: Reg, dst1: Reg, src0: Reg, src1: Reg) -> None:
    micro = require_micro()
    for name, reg in ("dst0", dst0), ("dst1", dst1), ("src0", src0), ("src1", src1):
        if not isinstance(reg, Reg):
            raise TypeError(f"{name} must be Reg type, current type: {type(reg)}")
    if dst0.dtype != dst1.dtype or src0.dtype != src1.dtype or dst0.dtype != src0.dtype:
        raise ValueError("dst/src data types must match")
    micro.instructions.append(
        Instruction("micro_interleave", dst0=dst0, dst1=dst1, src0=src0, src1=src1)
    )
