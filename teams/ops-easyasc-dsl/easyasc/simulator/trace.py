# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

import json
import os
import threading
from typing import Any, Dict, List, Optional, Tuple

from .pipe_base import SimInstruction
from .shared.runtime_helpers import event_sync_key, flag_sync_key, resolve_flag_id


class TraceRecorder:
    _PID = 1

    def __init__(self, trace_path: str, kernel_name: str, core_num: int, vec_lane_count: int) -> None:
        if not isinstance(trace_path, str):
            raise TypeError(f"trace_path must be str, got: {type(trace_path)}")
        if trace_path == "":
            raise ValueError("trace_path must be non-empty when tracing is enabled")
        if not isinstance(kernel_name, str):
            raise TypeError(f"kernel_name must be str, got: {type(kernel_name)}")
        if not isinstance(core_num, int):
            raise TypeError(f"core_num must be int, got: {type(core_num)}")
        if not isinstance(vec_lane_count, int):
            raise TypeError(f"vec_lane_count must be int, got: {type(vec_lane_count)}")
        self.trace_path = os.path.abspath(trace_path)
        self.kernel_name = kernel_name
        self.core_num = core_num
        self.vec_lane_count = vec_lane_count
        self._lock = threading.Lock()
        self._events: List[Dict[str, Any]] = [
            {
                "name": "process_name",
                "ph": "M",
                "pid": self._PID,
                "tid": 0,
                "args": {"name": f"easyasc:{self.kernel_name}"},
            }
        ]
        self._next_tid = 1
        self._next_flow_id = 1
        self._tid_by_track: Dict[Tuple[str, int, int, str], int] = {}
        self._track_time: Dict[Tuple[str, int, int, str], float] = {}
        self._control_time: Dict[Tuple[str, int, int], float] = {}
        self._local_ready_times: Dict[Tuple[str, int, int, str, str, str, str], List[float]] = {}
        self._local_ready_occurrences: Dict[Tuple[str, int, int, str, str, str, str], List[Dict[str, Any]]] = {}
        self._local_wait_phase: Dict[Tuple[str, int, int, str, str, str, str], int] = {}
        self._cube_to_vec_ready_times: Dict[Tuple[int, int, int], List[float]] = {}
        self._cube_to_vec_ready_occurrences: Dict[Tuple[int, int, int], List[Dict[str, Any]]] = {}
        self._cube_to_vec_wait_phase: Dict[Tuple[int, int, int], int] = {}
        self._vec_to_cube_ready_times: Dict[Tuple[int, int, int], List[float]] = {}
        self._vec_to_cube_ready_occurrences: Dict[Tuple[int, int, int], List[Dict[str, Any]]] = {}
        self._vec_to_cube_wait_phase: Dict[Tuple[int, int], int] = {}
        self._allcube_ready_times: Dict[Tuple[int, int], List[float]] = {}
        self._allcube_ready_occurrences: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
        self._allcube_wait_phase: Dict[Tuple[int, int], int] = {}
        self._allvec_ready_times: Dict[Tuple[int, int], List[float]] = {}
        self._allvec_ready_occurrences: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
        self._allvec_wait_phase: Dict[Tuple[int, int], int] = {}

    @staticmethod
    def _json_value(value: Any) -> Any:
        if value is None or isinstance(value, (bool, int, float, str)):
            return value
        if isinstance(value, dict):
            out: Dict[str, Any] = {}
            for key, item in value.items():
                out[str(key)] = TraceRecorder._json_value(item)
            return out
        if isinstance(value, (list, tuple, set)):
            return [TraceRecorder._json_value(item) for item in value]
        shape = getattr(value, "shape", None)
        dtype = getattr(value, "dtype", None)
        if shape is not None and dtype is not None:
            return {
                "type": type(value).__name__,
                "shape": TraceRecorder._json_value(list(shape)),
                "dtype": str(dtype),
            }
        return str(value)

    @staticmethod
    def _local_scope(entity: str, core_idx: int, sub_block_idx: Optional[int]) -> Tuple[str, int, int]:
        return (entity, core_idx, -1 if sub_block_idx is None else sub_block_idx)

    @staticmethod
    def _pipe_sort_offset(entity: str, sub_block_idx: Optional[int], pipe_name: str) -> int:
        if entity == "cube":
            order = {
                "S": 0,
                "MTE2": 1,
                "MTE1": 2,
                "M": 3,
                "FIX": 4,
            }
            return order.get(pipe_name, 99)
        lane = -1 if sub_block_idx is None else sub_block_idx
        if lane == 0:
            order = {
                "S": 5,
                "MTE2": 6,
                "V": 7,
                "MTE3": 8,
            }
            return order.get(pipe_name, 199)
        if lane == 1:
            order = {
                "S": 9,
                "MTE2": 10,
                "V": 11,
                "MTE3": 12,
            }
            return order.get(pipe_name, 299)
        return 399

    @staticmethod
    def _local_sync_store_key(
        entity: str,
        core_idx: int,
        sub_block_idx: Optional[int],
        sync_key: Tuple[str, str, str, str],
    ) -> Tuple[str, int, int, str, str, str, str]:
        scope = TraceRecorder._local_scope(entity, core_idx, sub_block_idx)
        return scope + sync_key

    def _ensure_track(self, entity: str, core_idx: int, sub_block_idx: Optional[int], pipe_name: str) -> int:
        track_key = (entity, core_idx, -1 if sub_block_idx is None else sub_block_idx, pipe_name)
        tid = self._tid_by_track.get(track_key)
        if tid is not None:
            return tid
        tid = self._next_tid
        self._next_tid += 1
        self._tid_by_track[track_key] = tid
        if entity == "cube":
            label = f"core{core_idx}.cube.{pipe_name}"
        else:
            label = f"core{core_idx}.vec{sub_block_idx}.{pipe_name}"
        sort_index = core_idx * 100 + self._pipe_sort_offset(entity, sub_block_idx, pipe_name)
        self._events.append(
            {
                "name": "thread_name",
                "ph": "M",
                "pid": self._PID,
                "tid": tid,
                "args": {"name": label},
            }
        )
        self._events.append(
            {
                "name": "thread_sort_index",
                "ph": "M",
                "pid": self._PID,
                "tid": tid,
                "args": {"sort_index": sort_index},
            }
        )
        return tid

    def current_control_time(
        self,
        entity: str,
        core_idx: int,
        sub_block_idx: Optional[int],
    ) -> float:
        scope = self._local_scope(entity, core_idx, sub_block_idx)
        with self._lock:
            return self._control_time.get(scope, 0)

    @staticmethod
    def _append_ready_time(store: Dict[Any, List[float]], key: Any, ready_time: float) -> None:
        store.setdefault(key, []).append(TraceRecorder._round_time(ready_time))

    @staticmethod
    def _append_occurrence(
        store: Dict[Any, List[Dict[str, Any]]],
        key: Any,
        occurrence: Dict[str, Any],
    ) -> None:
        store.setdefault(key, []).append(dict(occurrence))

    @staticmethod
    def _consume_phase_time(
        ready_store: Dict[Any, List[float]],
        phase_store: Dict[Any, int],
        key: Any,
    ) -> float:
        phase = phase_store.get(key, 0)
        ready_times = ready_store.get(key, [])
        phase_store[key] = phase + 1
        if phase >= len(ready_times):
            return 0
        return ready_times[phase]

    @staticmethod
    def _latency(inst: SimInstruction) -> float:
        if inst.opname in (
            "event_set",
            "event_setall",
            "event_wait",
            "cube_ready",
            "wait_cube",
            "vec_ready",
            "wait_vec",
            "allcube_ready",
            "allcube_wait",
            "allvec_ready",
            "allvec_wait",
        ):
            return 0.2
        return 1.0

    @staticmethod
    def _round_time(value: float) -> float:
        return round(float(value), 6)

    def seed_local_preset_event(
        self,
        entity: str,
        core_idx: int,
        sub_block_idx: Optional[int],
        event_info: Dict[str, Any],
        token_count: int = 1,
    ) -> None:
        if not isinstance(token_count, int):
            raise TypeError(f"token_count must be int, got: {type(token_count)}")
        if token_count <= 0:
            raise ValueError(f"token_count must be positive, got: {token_count}")
        key = self._local_sync_store_key(
            entity,
            core_idx,
            sub_block_idx,
            event_sync_key(event_info),
        )
        with self._lock:
            ready_times = self._local_ready_times.setdefault(key, [])
            while len(ready_times) < token_count:
                ready_times.append(0.0)

    def _consume_dependency(
        self,
        entity: str,
        core_idx: int,
        sub_block_idx: Optional[int],
        inst: SimInstruction,
    ) -> Tuple[float, List[Dict[str, Any]]]:
        opname = inst.opname
        args = inst.args
        if opname == "waitflag":
            key = self._local_sync_store_key(
                entity,
                core_idx,
                sub_block_idx,
                flag_sync_key(
                    str(args.get("src", "")),
                    str(args.get("dst", "")),
                    args.get("event_id", None),
                ),
            )
            phase = self._local_wait_phase.get(key, 0)
            ready_time = self._consume_phase_time(self._local_ready_times, self._local_wait_phase, key)
            occurrences = self._local_ready_occurrences.get(key, [])
            if phase < len(occurrences):
                return ready_time, [occurrences[phase]]
            return ready_time, []
        if opname == "event_wait":
            event_info = args.get("event", None)
            if isinstance(event_info, dict):
                key = self._local_sync_store_key(
                    entity,
                    core_idx,
                    sub_block_idx,
                    event_sync_key(event_info),
                )
                phase = self._local_wait_phase.get(key, 0)
                ready_time = self._consume_phase_time(self._local_ready_times, self._local_wait_phase, key)
                occurrences = self._local_ready_occurrences.get(key, [])
                if phase < len(occurrences):
                    return ready_time, [occurrences[phase]]
                return ready_time, []
            return 0, []
        if entity == "vec" and opname == "wait_cube" and sub_block_idx is not None:
            flag_id = resolve_flag_id(args.get("flag_id", 0), "wait_cube flag_id")
            key = (core_idx, flag_id, sub_block_idx)
            phase = self._cube_to_vec_wait_phase.get(key, 0)
            ready_time = self._consume_phase_time(
                self._cube_to_vec_ready_times,
                self._cube_to_vec_wait_phase,
                key,
            )
            occurrences = self._cube_to_vec_ready_occurrences.get(key, [])
            if phase < len(occurrences):
                return ready_time, [occurrences[phase]]
            return ready_time, []
        if entity == "cube" and opname == "wait_vec":
            flag_id = resolve_flag_id(args.get("flag_id", 0), "wait_vec flag_id")
            key_base = (core_idx, flag_id)
            phase = self._vec_to_cube_wait_phase.get(key_base, 0)
            self._vec_to_cube_wait_phase[key_base] = phase + 1
            wait_time = 0.0
            producers: List[Dict[str, Any]] = []
            lane_count = self.vec_lane_count // self.core_num if self.core_num > 0 else 0
            for lane in range(lane_count):
                ready_times = self._vec_to_cube_ready_times.get((core_idx, flag_id, lane), [])
                if phase < len(ready_times):
                    wait_time = max(wait_time, ready_times[phase])
                occurrences = self._vec_to_cube_ready_occurrences.get((core_idx, flag_id, lane), [])
                if phase < len(occurrences):
                    producers.append(occurrences[phase])
            return wait_time, producers
        if entity == "cube" and opname == "allcube_wait":
            flag_id = resolve_flag_id(args.get("flag_id", 0), "allcube_wait flag_id")
            key = (flag_id, core_idx)
            phase = self._allcube_wait_phase.get(key, 0)
            self._allcube_wait_phase[key] = phase + 1
            wait_time = 0.0
            producers: List[Dict[str, Any]] = []
            for other_core in range(self.core_num):
                ready_times = self._allcube_ready_times.get((flag_id, other_core), [])
                if phase < len(ready_times):
                    wait_time = max(wait_time, ready_times[phase])
                occurrences = self._allcube_ready_occurrences.get((flag_id, other_core), [])
                if phase < len(occurrences):
                    producers.append(occurrences[phase])
            return wait_time, producers
        if entity == "vec" and opname == "allvec_wait" and sub_block_idx is not None:
            flag_id = resolve_flag_id(args.get("flag_id", 0), "allvec_wait flag_id")
            global_lane = core_idx * (self.vec_lane_count // self.core_num) + sub_block_idx
            key = (flag_id, global_lane)
            phase = self._allvec_wait_phase.get(key, 0)
            self._allvec_wait_phase[key] = phase + 1
            wait_time = 0.0
            producers: List[Dict[str, Any]] = []
            for lane_idx in range(self.vec_lane_count):
                ready_times = self._allvec_ready_times.get((flag_id, lane_idx), [])
                if phase < len(ready_times):
                    wait_time = max(wait_time, ready_times[phase])
                occurrences = self._allvec_ready_occurrences.get((flag_id, lane_idx), [])
                if phase < len(occurrences):
                    producers.append(occurrences[phase])
            return wait_time, producers
        return 0, []

    def _publish_ready_time(
        self,
        entity: str,
        core_idx: int,
        sub_block_idx: Optional[int],
        inst: SimInstruction,
        producer_tid: int,
        producer_ts: float,
        ready_time: float,
    ) -> None:
        opname = inst.opname
        args = inst.args
        occurrence = {
            "tid": producer_tid,
            "ts": producer_ts,
            "ready_time": ready_time,
            "opname": opname,
        }
        if opname == "setflag":
            key = self._local_sync_store_key(
                entity,
                core_idx,
                sub_block_idx,
                flag_sync_key(
                    str(args.get("src", "")),
                    str(args.get("dst", "")),
                    args.get("event_id", None),
                ),
            )
            self._append_ready_time(self._local_ready_times, key, ready_time)
            self._append_occurrence(self._local_ready_occurrences, key, occurrence)
            return
        if opname in ("event_set", "event_setall"):
            event_info = args.get("event", None)
            if isinstance(event_info, dict):
                key = self._local_sync_store_key(
                    entity,
                    core_idx,
                    sub_block_idx,
                    event_sync_key(event_info),
                )
                self._append_ready_time(self._local_ready_times, key, ready_time)
                self._append_occurrence(self._local_ready_occurrences, key, occurrence)
            return
        if entity == "cube" and opname == "cube_ready":
            flag_id = resolve_flag_id(args.get("flag_id", 0), "cube_ready flag_id")
            lane_count = self.vec_lane_count // self.core_num if self.core_num > 0 else 0
            for lane in range(lane_count):
                self._append_ready_time(
                    self._cube_to_vec_ready_times,
                    (core_idx, flag_id, lane),
                    ready_time,
                )
                self._append_occurrence(
                    self._cube_to_vec_ready_occurrences,
                    (core_idx, flag_id, lane),
                    occurrence,
                )
            return
        if entity == "vec" and opname == "vec_ready" and sub_block_idx is not None:
            flag_id = resolve_flag_id(args.get("flag_id", 0), "vec_ready flag_id")
            self._append_ready_time(
                self._vec_to_cube_ready_times,
                (core_idx, flag_id, sub_block_idx),
                ready_time,
            )
            self._append_occurrence(
                self._vec_to_cube_ready_occurrences,
                (core_idx, flag_id, sub_block_idx),
                occurrence,
            )
            return
        if entity == "cube" and opname == "allcube_ready":
            flag_id = resolve_flag_id(args.get("flag_id", 0), "allcube_ready flag_id")
            self._append_ready_time(self._allcube_ready_times, (flag_id, core_idx), ready_time)
            self._append_occurrence(
                self._allcube_ready_occurrences,
                (flag_id, core_idx),
                occurrence,
            )
            return
        if entity == "vec" and opname == "allvec_ready" and sub_block_idx is not None:
            flag_id = resolve_flag_id(args.get("flag_id", 0), "allvec_ready flag_id")
            global_lane = core_idx * (self.vec_lane_count // self.core_num) + sub_block_idx
            self._append_ready_time(self._allvec_ready_times, (flag_id, global_lane), ready_time)
            self._append_occurrence(
                self._allvec_ready_occurrences,
                (flag_id, global_lane),
                occurrence,
            )

    def _append_flow_event(
        self,
        producer: Dict[str, Any],
        consumer_tid: int,
        consumer_ts: float,
        wait_name: str,
    ) -> None:
        flow_id = self._next_flow_id
        self._next_flow_id += 1
        producer_tid = int(producer.get("tid", 0))
        producer_ts = float(producer.get("ts", 0))
        producer_name = str(producer.get("opname", "set"))
        flow_name = f"{producer_name}->{wait_name}"
        producer_ts = self._round_time(producer_ts)
        consumer_ts = self._round_time(consumer_ts)
        self._events.append(
            {
                "name": flow_name,
                "cat": "sync_flow",
                "ph": "s",
                "pid": self._PID,
                "tid": producer_tid,
                "ts": producer_ts,
                "id": flow_id,
                "bp": "e",
            }
        )
        self._events.append(
            {
                "name": flow_name,
                "cat": "sync_flow",
                "ph": "f",
                "pid": self._PID,
                "tid": consumer_tid,
                "ts": consumer_ts,
                "id": flow_id,
                "bp": "e",
            }
        )

    def record_instruction(
        self,
        entity: str,
        core_idx: int,
        sub_block_idx: Optional[int],
        pipe_name: str,
        inst: SimInstruction,
    ) -> None:
        with self._lock:
            tid = self._ensure_track(entity, core_idx, sub_block_idx, pipe_name)
            track_key = (entity, core_idx, -1 if sub_block_idx is None else sub_block_idx, pipe_name)
            start = self._track_time.get(track_key, 0)
            start = max(start, float(getattr(inst, "issue_time", 0)))
            dependency_time, producers = self._consume_dependency(entity, core_idx, sub_block_idx, inst)
            start = max(start, dependency_time)
            start = self._round_time(start)
            end = self._round_time(start + self._latency(inst))
            args = {
                "core_idx": core_idx,
                "pipe": pipe_name,
                "seq": inst.seq,
                "tensor_names": self._json_value(getattr(inst, "tensor_names", {})),
                "args": self._json_value(inst.args),
            }
            if sub_block_idx is not None:
                args["sub_block_idx"] = sub_block_idx
            self._events.append(
                {
                    "name": inst.opname,
                    "cat": pipe_name,
                    "ph": "X",
                    "pid": self._PID,
                    "tid": tid,
                    "ts": start,
                    "dur": self._round_time(end - start),
                    "args": args,
                }
            )
            self._track_time[track_key] = end
            if pipe_name == "S":
                self._control_time[self._local_scope(entity, core_idx, sub_block_idx)] = end
            for producer in producers:
                self._append_flow_event(producer, tid, start, inst.opname)
            self._publish_ready_time(entity, core_idx, sub_block_idx, inst, tid, start, end)

    def dump(self) -> None:
        out_dir = os.path.dirname(self.trace_path)
        if out_dir != "":
            os.makedirs(out_dir, exist_ok=True)
        with open(self.trace_path, "w", encoding="utf-8") as f:
            json.dump({"traceEvents": self._events, "displayTimeUnit": "ns"}, f, indent=2)
            f.write("\n")
