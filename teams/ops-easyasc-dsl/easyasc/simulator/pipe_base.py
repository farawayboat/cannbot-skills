# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import torch

from ._core_utils import validate_core_idx


@dataclass
class SimInstruction:
    opname: str
    args: Dict[str, Any] = field(default_factory=dict)
    tensors: Dict[str, Any] = field(default_factory=dict)
    tensor_names: Dict[str, str] = field(default_factory=dict)
    tensor_dtypes: Dict[str, str] = field(default_factory=dict)
    atomic_enabled: Optional[bool] = None
    atomic_dtype: Optional[str] = None
    atomic_mode: Optional[str] = None
    seq: int = -1
    issue_time: float = 0.0


_SIM_LOGGER = logging.getLogger("easyasc.simulator.cube")
if not _SIM_LOGGER.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _SIM_LOGGER.addHandler(_handler)
_SIM_LOGGER.setLevel(logging.INFO)
_SIM_LOGGER.propagate = False


class PipeBase:
    pipe_name = ""

    def __init__(self, core_idx: int) -> None:
        self.core_idx = validate_core_idx(core_idx)
        self.instructions: List[SimInstruction] = []

    def issue(self, instruction: SimInstruction) -> None:
        if not isinstance(instruction, SimInstruction):
            raise TypeError(f"instruction must be SimInstruction, got: {type(instruction)}")
        self.instructions.append(instruction)

    @staticmethod
    def _zero_tensor_storage(tensor: torch.Tensor) -> None:
        if not isinstance(tensor, torch.Tensor):
            raise TypeError(f"tensor must be torch.Tensor, got: {type(tensor)}")
        tensor.reshape(-1).view(torch.uint8).zero_()

    def execute_instruction(self, instruction: SimInstruction) -> None:
        if instruction.opname == "sim_dump_tensor":
            tensor = instruction.tensors.get("tensor")
            filename = instruction.args.get("filename")
            if not isinstance(tensor, torch.Tensor):
                raise TypeError(
                    f"sim_dump_tensor requires tensor runtime view, got: {type(tensor)}"
                )
            if not isinstance(filename, str):
                raise TypeError(f"sim_dump_tensor requires filename str, got: {type(filename)}")
            torch.save(tensor.detach().clone(), filename)
            return
        if instruction.opname != "sim_print":
            return
        payload = instruction.args.get("payload", [])
        if not isinstance(payload, (list, tuple)):
            raise TypeError(f"sim_print payload must be list/tuple, got: {type(payload)}")
        message = " ".join(str(item) for item in payload)
        _SIM_LOGGER.info(f"[cube][core={self.core_idx}][pipe={self.pipe_name}] {message}")

    def execute_all(self) -> None:
        for instruction in self.instructions:
            self.execute_instruction(instruction)

    def clear(self) -> None:
        self.instructions = []
