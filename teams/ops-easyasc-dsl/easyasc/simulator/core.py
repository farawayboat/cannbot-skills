# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

import threading
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

import torch

from .. import globvars
from ._core_utils import validate_core_idx
from .allcore_sync import AllCoreSyncState
from .crosscore_sync import CrossCoreSyncState
from .cube import Cube
from .l0c_to_ub_state import L0CToUBState
from .vec import Vec

if TYPE_CHECKING:
    from ..utils.instruction import Instruction
    from .trace import TraceRecorder


class Core:
    def __init__(
        self,
        core_idx: int,
        core_num: int,
        workspace_views: Optional[Dict[str, torch.Tensor]] = None,
        workspace_specs: Optional[Dict[str, Tuple[str, Tuple[int, ...]]]] = None,
        workspace_lock: Optional[Any] = None,
        atomic_lock: Optional[Any] = None,
        allcore_sync: Optional[AllCoreSyncState] = None,
        trace_recorder: Optional["TraceRecorder"] = None,
    ) -> None:
        self.core_idx = validate_core_idx(core_idx)
        self.core_id = self.core_idx
        if isinstance(core_num, bool) or not isinstance(core_num, int):
            raise TypeError(f"core_num must be int, got: {type(core_num)}")
        if core_num <= 0:
            raise ValueError(f"core_num must be > 0, got: {core_num}")
        self.core_num = core_num
        if workspace_views is None:
            workspace_views = {}
        if workspace_specs is None:
            workspace_specs = {}
        if workspace_lock is None:
            workspace_lock = threading.Lock()
        if atomic_lock is None:
            atomic_lock = threading.Lock()
        self.crosscore_sync = CrossCoreSyncState(vec_lane_count=2)
        self.l0c_to_ub_state = L0CToUBState(lane_count=2)
        if allcore_sync is None:
            self.allcore_sync = AllCoreSyncState(cube_core_count=1, vec_lane_count=2)
        elif isinstance(allcore_sync, AllCoreSyncState):
            self.allcore_sync = allcore_sync
        else:
            raise TypeError(f"allcore_sync must be AllCoreSyncState, got: {type(allcore_sync)}")
        l1 = self._alloc_memory("l1_cap")
        ub1 = self._alloc_memory("ub_cap")
        ub2 = self._alloc_memory("ub_cap")
        self.cube = Cube(
            core_idx=self.core_idx,
            core_num=self.core_num,
            l1=l1,
            l0a=self._alloc_memory("l0a_cap"),
            l0b=self._alloc_memory("l0b_cap"),
            l0c=self._alloc_memory("l0c_cap"),
            ub1=ub1,
            ub2=ub2,
            workspace_views=workspace_views,
            workspace_specs=workspace_specs,
            workspace_lock=workspace_lock,
            atomic_lock=atomic_lock,
            crosscore_sync=self.crosscore_sync,
            allcore_sync=self.allcore_sync,
            l0c_to_ub_state=self.l0c_to_ub_state,
            trace_recorder=trace_recorder,
        )
        self.vecs: List[Vec] = [
            Vec(
                core_idx=self.core_idx,
                core_num=self.core_num,
                sub_block_idx=0,
                l1=l1,
                ub=ub1,
                workspace_views=workspace_views,
                workspace_specs=workspace_specs,
                workspace_lock=workspace_lock,
                atomic_lock=atomic_lock,
                crosscore_sync=self.crosscore_sync,
                allcore_sync=self.allcore_sync,
                l0c_to_ub_state=self.l0c_to_ub_state,
                trace_recorder=trace_recorder,
            ),
            Vec(
                core_idx=self.core_idx,
                core_num=self.core_num,
                sub_block_idx=1,
                l1=l1,
                ub=ub2,
                workspace_views=workspace_views,
                workspace_specs=workspace_specs,
                workspace_lock=workspace_lock,
                atomic_lock=atomic_lock,
                crosscore_sync=self.crosscore_sync,
                allcore_sync=self.allcore_sync,
                l0c_to_ub_state=self.l0c_to_ub_state,
                trace_recorder=trace_recorder,
            ),
        ]
        self.vec0 = self.vecs[0]
        self.vec1 = self.vecs[1]

    @staticmethod
    def _alloc_memory(cap_name: str) -> torch.Tensor:
        cap_value = getattr(globvars, cap_name, None)
        if not isinstance(cap_value, int) or cap_value < 0:
            raise ValueError(
                f"globvars.{cap_name} must be a non-negative int, got: {cap_value}"
            )
        return torch.empty((cap_value * 1024,), dtype=torch.uint8)

    def run(
        self,
        instructions: List["Instruction"],
        bound_args: Optional[Dict[str, Any]] = None,
        vec_instructions: Optional[List["Instruction"]] = None,
        run_cube: bool = True,
        run_vec: bool = True,
        micro_defs: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.crosscore_sync.reset()
        self.l0c_to_ub_state.reset()
        vec_insts = instructions if vec_instructions is None else vec_instructions
        run_targets = []
        if run_cube:
            run_targets.append(("cube", self.cube))
        if run_vec:
            run_targets.extend((f"vec{sub_idx}", vec) for sub_idx, vec in enumerate(self.vecs))

        errors: List[BaseException] = []
        errors_lock = threading.Lock()

        def _run_target(name: str, target: Any) -> None:
            try:
                if name == "cube":
                    target.run(instructions, bound_args=bound_args)
                else:
                    target.run(vec_insts, bound_args=bound_args, micro_defs=micro_defs)
            except BaseException as exc:  # pragma: no cover - surfaced via main thread raise
                with errors_lock:
                    errors.append(exc)

        if len(run_targets) == 0:
            return
        if len(run_targets) == 1:
            name, target = run_targets[0]
            _run_target(name, target)
            if errors:
                raise errors[0]
            return

        threads: List[threading.Thread] = []
        for name, target in run_targets:
            thread = threading.Thread(target=_run_target, args=(name, target), daemon=True)
            thread.start()
            threads.append(thread)
        for thread in threads:
            thread.join()

        if errors:
            raise errors[0]
