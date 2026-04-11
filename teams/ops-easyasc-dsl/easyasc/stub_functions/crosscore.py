# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from ..utils.instruction import Instruction
from ..utils.pipe import PipeType, Pipe
from .. import globvars


def _validate_crosscore_flag_id(flag_id: int) -> None:
    if not isinstance(flag_id, int):
        raise TypeError(f"flag_id must be inttype, current type: {type(flag_id)}")
    if flag_id < 0 or flag_id > 7:
        raise ValueError(f"flag_id must be in range [0, 7], current value: {flag_id}")


def cube_ready(flag_id: int = 0, pipe: PipeType = Pipe.FIX) -> None:
    _validate_crosscore_flag_id(flag_id)
    if not isinstance(pipe, PipeType):
        raise TypeError(f"pipe must be PipeType type, current type: {type(pipe)}")
    if globvars.active_kernel is not None:
        globvars.active_kernel.instructions.append(
            Instruction("cube_ready", flag_id=flag_id, pipe=pipe)
        )


def vec_ready(flag_id: int = 0, pipe: PipeType = Pipe.MTE3) -> None:
    _validate_crosscore_flag_id(flag_id)
    if not isinstance(pipe, PipeType):
        raise TypeError(f"pipe must be PipeType type, current type: {type(pipe)}")
    if globvars.active_kernel is not None:
        globvars.active_kernel.instructions.append(
            Instruction("vec_ready", flag_id=flag_id, pipe=pipe)
        )


def wait_cube(flag_id: int = 0, pipe: PipeType = Pipe.S) -> None:
    _validate_crosscore_flag_id(flag_id)
    if not isinstance(pipe, PipeType):
        raise TypeError(f"pipe must be PipeType type, current type: {type(pipe)}")
    if globvars.active_kernel is not None:
        globvars.active_kernel.instructions.append(
            Instruction("wait_cube", flag_id=flag_id, pipe=pipe)
        )


def wait_vec(flag_id: int = 0, pipe: PipeType = Pipe.S) -> None:
    _validate_crosscore_flag_id(flag_id)
    if not isinstance(pipe, PipeType):
        raise TypeError(f"pipe must be PipeType type, current type: {type(pipe)}")
    if globvars.active_kernel is not None:
        globvars.active_kernel.instructions.append(
            Instruction("wait_vec", flag_id=flag_id, pipe=pipe)
        )


def allcube_ready(flag_id: int = 0, pipe: PipeType = Pipe.FIX) -> None:
    _validate_crosscore_flag_id(flag_id)
    if not isinstance(pipe, PipeType):
        raise TypeError(f"pipe must be PipeType type, current type: {type(pipe)}")
    if globvars.active_kernel is not None:
        globvars.active_kernel.instructions.append(
            Instruction("allcube_ready", flag_id=flag_id, pipe=pipe)
        )


def allvec_ready(flag_id: int = 0, pipe: PipeType = Pipe.MTE3) -> None:
    _validate_crosscore_flag_id(flag_id)
    if not isinstance(pipe, PipeType):
        raise TypeError(f"pipe must be PipeType type, current type: {type(pipe)}")
    if globvars.active_kernel is not None:
        globvars.active_kernel.instructions.append(
            Instruction("allvec_ready", flag_id=flag_id, pipe=pipe)
        )


def allcube_wait(flag_id: int = 0, pipe: PipeType = Pipe.S) -> None:
    _validate_crosscore_flag_id(flag_id)
    if not isinstance(pipe, PipeType):
        raise TypeError(f"pipe must be PipeType type, current type: {type(pipe)}")
    if globvars.active_kernel is not None:
        globvars.active_kernel.instructions.append(
            Instruction("allcube_wait", flag_id=flag_id, pipe=pipe)
        )


def allvec_wait(flag_id: int = 0, pipe: PipeType = Pipe.S) -> None:
    _validate_crosscore_flag_id(flag_id)
    if not isinstance(pipe, PipeType):
        raise TypeError(f"pipe must be PipeType type, current type: {type(pipe)}")
    if globvars.active_kernel is not None:
        globvars.active_kernel.instructions.append(
            Instruction("allvec_wait", flag_id=flag_id, pipe=pipe)
        )
