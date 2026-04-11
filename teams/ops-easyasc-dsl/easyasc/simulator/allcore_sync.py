# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from __future__ import annotations

import threading
from typing import Dict, Tuple


class AllCoreSyncState:
    """Shared all-core/all-vec collective sync state for one simulator run."""

    def __init__(self, cube_core_count: int, vec_lane_count: int) -> None:
        if not isinstance(cube_core_count, int):
            raise TypeError(f"cube_core_count must be int, got: {type(cube_core_count)}")
        if not isinstance(vec_lane_count, int):
            raise TypeError(f"vec_lane_count must be int, got: {type(vec_lane_count)}")
        if cube_core_count <= 0:
            raise ValueError(f"cube_core_count must be positive, got: {cube_core_count}")
        if vec_lane_count <= 0:
            raise ValueError(f"vec_lane_count must be positive, got: {vec_lane_count}")
        self._cube_core_count = cube_core_count
        self._vec_lane_count = vec_lane_count
        self._cv = threading.Condition()
        self._allcube_ready: Dict[Tuple[int, int], int] = {}
        self._allcube_wait: Dict[Tuple[int, int], int] = {}
        self._allvec_ready: Dict[Tuple[int, int], int] = {}
        self._allvec_wait: Dict[Tuple[int, int], int] = {}
        self._version = 0

    def _check_cube_core_idx(self, core_idx: int) -> None:
        if not isinstance(core_idx, int):
            raise TypeError(f"core_idx must be int, got: {type(core_idx)}")
        if core_idx < 0 or core_idx >= self._cube_core_count:
            raise ValueError(
                f"core_idx out of range: {core_idx}, expected [0, {self._cube_core_count})"
            )

    def _check_vec_lane_idx(self, lane_idx: int) -> None:
        if not isinstance(lane_idx, int):
            raise TypeError(f"lane_idx must be int, got: {type(lane_idx)}")
        if lane_idx < 0 or lane_idx >= self._vec_lane_count:
            raise ValueError(
                f"lane_idx out of range: {lane_idx}, expected [0, {self._vec_lane_count})"
            )

    @staticmethod
    def _can_collective_wait(
        ready_counts: Dict[Tuple[int, int], int],
        wait_counts: Dict[Tuple[int, int], int],
        flag_id: int,
        participant_idx: int,
        participant_count: int,
    ) -> bool:
        phase = wait_counts.get((flag_id, participant_idx), 0)
        for idx in range(participant_count):
            if ready_counts.get((flag_id, idx), 0) <= phase:
                return False
        return True

    def reset(self) -> None:
        with self._cv:
            self._allcube_ready = {}
            self._allcube_wait = {}
            self._allvec_ready = {}
            self._allvec_wait = {}
            self._version += 1
            self._cv.notify_all()

    def allcube_ready(self, flag_id: int, core_idx: int) -> None:
        self._check_cube_core_idx(core_idx)
        with self._cv:
            key = (flag_id, core_idx)
            self._allcube_ready[key] = self._allcube_ready.get(key, 0) + 1
            self._version += 1
            self._cv.notify_all()

    def can_allcube_wait(self, flag_id: int, core_idx: int) -> bool:
        self._check_cube_core_idx(core_idx)
        with self._cv:
            return self._can_collective_wait(
                ready_counts=self._allcube_ready,
                wait_counts=self._allcube_wait,
                flag_id=flag_id,
                participant_idx=core_idx,
                participant_count=self._cube_core_count,
            )

    def consume_allcube_wait(self, flag_id: int, core_idx: int) -> bool:
        self._check_cube_core_idx(core_idx)
        with self._cv:
            if not self._can_collective_wait(
                ready_counts=self._allcube_ready,
                wait_counts=self._allcube_wait,
                flag_id=flag_id,
                participant_idx=core_idx,
                participant_count=self._cube_core_count,
            ):
                return False
            key = (flag_id, core_idx)
            self._allcube_wait[key] = self._allcube_wait.get(key, 0) + 1
            return True

    def allvec_ready(self, flag_id: int, lane_idx: int) -> None:
        self._check_vec_lane_idx(lane_idx)
        with self._cv:
            key = (flag_id, lane_idx)
            self._allvec_ready[key] = self._allvec_ready.get(key, 0) + 1
            self._version += 1
            self._cv.notify_all()

    def can_allvec_wait(self, flag_id: int, lane_idx: int) -> bool:
        self._check_vec_lane_idx(lane_idx)
        with self._cv:
            return self._can_collective_wait(
                ready_counts=self._allvec_ready,
                wait_counts=self._allvec_wait,
                flag_id=flag_id,
                participant_idx=lane_idx,
                participant_count=self._vec_lane_count,
            )

    def consume_allvec_wait(self, flag_id: int, lane_idx: int) -> bool:
        self._check_vec_lane_idx(lane_idx)
        with self._cv:
            if not self._can_collective_wait(
                ready_counts=self._allvec_ready,
                wait_counts=self._allvec_wait,
                flag_id=flag_id,
                participant_idx=lane_idx,
                participant_count=self._vec_lane_count,
            ):
                return False
            key = (flag_id, lane_idx)
            self._allvec_wait[key] = self._allvec_wait.get(key, 0) + 1
            return True

    def version(self) -> int:
        with self._cv:
            return self._version

    def wait_for_change(self, version: int, timeout_s: float) -> bool:
        if timeout_s <= 0:
            return False
        with self._cv:
            return self._cv.wait_for(lambda: self._version != version, timeout=timeout_s)
