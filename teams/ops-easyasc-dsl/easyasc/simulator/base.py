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
from typing import TYPE_CHECKING, Any, List, Optional

from .shared.runtime_helpers import resolve_simulator_core_num

if TYPE_CHECKING:
    from ..kernelbase.kernelbase import KernelBase
    from ..utils.instruction import Instruction
    from .core import Core
    from .trace import TraceRecorder


class SimulatorBase:
    def __init__(self, kernel: "KernelBase", trace: Optional[str] = None) -> None:
        from ..kernelbase.kernelbase import KernelBase
        from .allcore_sync import AllCoreSyncState
        from .core import Core
        from .trace import TraceRecorder
        from .. import globvars

        if not isinstance(kernel, KernelBase):
            raise TypeError(f"kernel must be KernelBase, got: {type(kernel)}")
        self.kernel = kernel
        if trace is not None and not isinstance(trace, str):
            raise TypeError(f"trace must be str or None, got: {type(trace)}")
        self.device_type = str(getattr(globvars, "device_type", "")).lower()
        self.core_num = self._resolve_core_num(
            getattr(globvars, "core_num", None),
            self.device_type,
        )
        self.workspace_views = {}
        self.workspace_specs = {}
        self.workspace_lock = threading.Lock()
        self.atomic_lock = threading.Lock()
        self.allcore_sync = AllCoreSyncState(
            cube_core_count=self.core_num,
            vec_lane_count=self.core_num * 2,
        )
        self.trace_recorder: Optional["TraceRecorder"] = None
        if trace is not None:
            self.trace_recorder = TraceRecorder(
                trace_path=trace,
                kernel_name=self.kernel.name,
                core_num=self.core_num,
                vec_lane_count=self.core_num * 2,
            )
        self.cores: List[Core] = [
            Core(
                core_idx,
                core_num=self.core_num,
                workspace_views=self.workspace_views,
                workspace_specs=self.workspace_specs,
                workspace_lock=self.workspace_lock,
                atomic_lock=self.atomic_lock,
                allcore_sync=self.allcore_sync,
                trace_recorder=self.trace_recorder,
            )
            for core_idx in range(self.core_num)
        ]

    @staticmethod
    def _resolve_core_num(core_num: Any, device_type: str) -> int:
        return resolve_simulator_core_num(core_num, device_type)

    def run(self) -> None:
        from ..parser.asc import analyze_usage, split_instructions
        from ..parser.asc_autosync import insert_auto_sync

        try:
            self.workspace_views.clear()
            self.workspace_specs.clear()
            self.allcore_sync.reset()
            instructions: List["Instruction"] = self.kernel.instructions
            micro_defs = {}
            for micro in getattr(self.kernel, "used_micros", []):
                name = getattr(micro, "name", None)
                if isinstance(name, str):
                    micro_defs[name] = micro
            cube_insts, vec_insts = split_instructions(list(instructions))
            vec_inst_ids = {id(inst) for inst in vec_insts}
            cube_inst_ids = {id(inst) for inst in cube_insts}
            run_cube = any(id(inst) not in vec_inst_ids for inst in cube_insts)
            has_vec_only_ops = any(id(inst) not in cube_inst_ids for inst in vec_insts)
            cube_insts = insert_auto_sync(cube_insts, mode="cube")
            vec_insts = insert_auto_sync(vec_insts, mode="vec")
            analyze_usage(cube_insts, f"{self.kernel.name}_cube")
            analyze_usage(vec_insts, f"{self.kernel.name}_vec")
            bound_args = getattr(self.kernel, "_last_bound_args", None)
            allcore_ops = {"allcube_ready", "allcube_wait", "allvec_ready", "allvec_wait"}
            needs_allcore_parallel = any(inst.opname in allcore_ops for inst in instructions)
            has_allcube_ops = any(inst.opname in {"allcube_ready", "allcube_wait"} for inst in instructions)
            has_allvec_ops = any(inst.opname in {"allvec_ready", "allvec_wait"} for inst in instructions)
            run_vec = has_vec_only_ops or has_allvec_ops
            if needs_allcore_parallel and has_allcube_ops and not has_allvec_ops and run_cube:
                if not has_vec_only_ops:
                    run_vec = False

            if not needs_allcore_parallel:
                for core in self.cores:
                    core.run(
                        cube_insts,
                        bound_args=bound_args,
                        vec_instructions=vec_insts,
                        run_cube=run_cube,
                        run_vec=run_vec,
                        micro_defs=micro_defs,
                    )
                return

            errors: List[BaseException] = []
            errors_lock = threading.Lock()

            def _run_core(core: "Core") -> None:
                try:
                    core.run(
                        cube_insts,
                        bound_args=bound_args,
                        vec_instructions=vec_insts,
                        run_cube=run_cube,
                        run_vec=run_vec,
                        micro_defs=micro_defs,
                    )
                except BaseException as exc:  # pragma: no cover - surfaced via main thread raise
                    with errors_lock:
                        errors.append(exc)

            threads: List[threading.Thread] = []
            for core in self.cores:
                thread = threading.Thread(target=_run_core, args=(core,), daemon=True)
                thread.start()
                threads.append(thread)
            for thread in threads:
                thread.join()
            if errors:
                raise errors[0]
        finally:
            if self.trace_recorder is not None:
                self.trace_recorder.dump()
