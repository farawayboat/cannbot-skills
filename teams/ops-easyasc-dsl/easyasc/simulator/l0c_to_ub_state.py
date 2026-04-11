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
from typing import Dict, List, Tuple

import torch


class L0CToUBState:
    """Shared cube-to-vec UB transfer state for one simulated core."""

    def __init__(self, lane_count: int = 2) -> None:
        if not isinstance(lane_count, int):
            raise TypeError(f"lane_count must be int, got: {type(lane_count)}")
        if lane_count <= 0:
            raise ValueError(f"lane_count must be positive, got: {lane_count}")
        self._lane_count = lane_count
        self._lock = threading.Lock()
        self._views: Dict[Tuple[str, int, int], torch.Tensor] = {}
        self._pending: Dict[Tuple[str, int, int], List[torch.Tensor]] = {}

    def reset(self) -> None:
        with self._lock:
            self._views = {}
            self._pending = {}

    def register_view(
        self,
        tensor_name: str,
        lane: int,
        view: torch.Tensor,
        slot_idx: int = -1,
    ) -> None:
        if not isinstance(tensor_name, str) or tensor_name == "":
            raise TypeError(f"tensor_name must be non-empty str, got: {type(tensor_name)}")
        if not isinstance(lane, int):
            raise TypeError(f"lane must be int, got: {type(lane)}")
        if lane < 0 or lane >= self._lane_count:
            raise ValueError(f"lane must be in range [0, {self._lane_count - 1}], got: {lane}")
        if not isinstance(slot_idx, int):
            raise TypeError(f"slot_idx must be int, got: {type(slot_idx)}")
        if not isinstance(view, torch.Tensor):
            raise TypeError(f"view must be torch.Tensor, got: {type(view)}")
        key = (tensor_name, slot_idx, lane)
        with self._lock:
            self._views[key] = view
            pending = self._pending.pop(key, [])
            for payload in pending:
                self._copy_payload_to_view(view, payload, tensor_name, slot_idx, lane)

    def publish(
        self,
        tensor_name: str,
        lane: int,
        payload: torch.Tensor,
        slot_idx: int = -1,
    ) -> None:
        if not isinstance(tensor_name, str) or tensor_name == "":
            raise TypeError(f"tensor_name must be non-empty str, got: {type(tensor_name)}")
        if not isinstance(lane, int):
            raise TypeError(f"lane must be int, got: {type(lane)}")
        if lane < 0 or lane >= self._lane_count:
            raise ValueError(f"lane must be in range [0, {self._lane_count - 1}], got: {lane}")
        if not isinstance(slot_idx, int):
            raise TypeError(f"slot_idx must be int, got: {type(slot_idx)}")
        if not isinstance(payload, torch.Tensor):
            raise TypeError(f"payload must be torch.Tensor, got: {type(payload)}")
        key = (tensor_name, slot_idx, lane)
        with self._lock:
            dst_view = self._views.get(key)
            if isinstance(dst_view, torch.Tensor):
                self._copy_payload_to_view(dst_view, payload, tensor_name, slot_idx, lane)
            else:
                self._pending.setdefault(key, []).append(payload.clone())

    @staticmethod
    def _copy_payload_to_view(
        dst_view: torch.Tensor,
        payload: torch.Tensor,
        tensor_name: str,
        slot_idx: int,
        lane: int,
    ) -> None:
        dst_flat = dst_view.view(-1)
        payload_flat = payload.view(-1)
        if int(payload_flat.numel()) > int(dst_flat.numel()):
            raise ValueError(
                "l0c_to_ub payload is larger than destination pointer region: "
                f"tensor={tensor_name}, slot_idx={slot_idx}, lane={lane}, "
                f"dst_numel={int(dst_flat.numel())}, payload_numel={int(payload_flat.numel())}"
            )
        if dst_view.dtype == payload.dtype:
            dst_flat[: int(payload_flat.numel())].copy_(payload_flat)
            return
        dst_flat[: int(payload_flat.numel())].copy_(payload_flat.to(dst_view.dtype))
