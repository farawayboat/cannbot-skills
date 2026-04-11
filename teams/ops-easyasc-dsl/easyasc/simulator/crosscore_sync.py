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


class CrossCoreSyncState:
    """Shared cross-side sync token state for one simulated core."""

    def __init__(self, vec_lane_count: int = 2) -> None:
        if not isinstance(vec_lane_count, int):
            raise TypeError(f"vec_lane_count must be int, got: {type(vec_lane_count)}")
        if vec_lane_count <= 0:
            raise ValueError(f"vec_lane_count must be positive, got: {vec_lane_count}")
        self._vec_lane_count = vec_lane_count
        self._cv = threading.Condition()
        self._cube_to_vec: Dict[Tuple[int, int], int] = {}
        self._vec_to_cube: Dict[Tuple[int, int], int] = {}
        self._version = 0

    def reset(self) -> None:
        with self._cv:
            self._cube_to_vec = {}
            self._vec_to_cube = {}
            self._version += 1
            self._cv.notify_all()

    def cube_ready(self, flag_id: int) -> None:
        with self._cv:
            for lane in range(self._vec_lane_count):
                key = (flag_id, lane)
                self._cube_to_vec[key] = self._cube_to_vec.get(key, 0) + 1
            self._version += 1
            self._cv.notify_all()

    def vec_ready(self, flag_id: int, lane: int) -> None:
        with self._cv:
            key = (flag_id, lane)
            self._vec_to_cube[key] = self._vec_to_cube.get(key, 0) + 1
            self._version += 1
            self._cv.notify_all()

    def consume_wait_cube(self, flag_id: int, lane: int) -> bool:
        with self._cv:
            key = (flag_id, lane)
            count = self._cube_to_vec.get(key, 0)
            if count <= 0:
                return False
            self._cube_to_vec[key] = count - 1
            return True

    def can_wait_cube(self, flag_id: int, lane: int) -> bool:
        with self._cv:
            return self._cube_to_vec.get((flag_id, lane), 0) > 0

    def consume_wait_vec(self, flag_id: int) -> bool:
        with self._cv:
            for lane in range(self._vec_lane_count):
                if self._vec_to_cube.get((flag_id, lane), 0) <= 0:
                    return False
            for lane in range(self._vec_lane_count):
                key = (flag_id, lane)
                self._vec_to_cube[key] = self._vec_to_cube.get(key, 0) - 1
            return True

    def can_wait_vec(self, flag_id: int) -> bool:
        with self._cv:
            for lane in range(self._vec_lane_count):
                if self._vec_to_cube.get((flag_id, lane), 0) <= 0:
                    return False
            return True

    def version(self) -> int:
        with self._cv:
            return self._version

    def wait_for_change(self, version: int, timeout_s: float) -> bool:
        if timeout_s <= 0:
            return False
        with self._cv:
            return self._cv.wait_for(lambda: self._version != version, timeout=timeout_s)
