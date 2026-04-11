# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import DEvent, SEvent


def handle_create_devent(inst, helper, expr_map) -> None:
    val = inst.kwargs.get("val", None)
    if not isinstance(val, DEvent):
        raise TypeError(f"create_devent requires DEventtype, current type: {type(val)}")
    src_pipe = f"PIPE_{val.src_pipe}"
    dst_pipe = f"PIPE_{val.dst_pipe}"
    preset = "true" if getattr(val, "preset", False) else "false"
    helper(f"DEvent<{src_pipe}, {dst_pipe}, {preset}> {val.name};")


def handle_create_sevent(inst, helper, expr_map) -> None:
    val = inst.kwargs.get("val", None)
    if not isinstance(val, SEvent):
        raise TypeError(f"create_sevent requires SEventtype, current type: {type(val)}")
    src_pipe = f"PIPE_{val.src_pipe}"
    dst_pipe = f"PIPE_{val.dst_pipe}"
    preset = "true" if getattr(val, "preset", False) else "false"
    helper(f"SEvent<{src_pipe}, {dst_pipe}, {preset}> {val.name};")


def handle_event_set(inst, helper, expr_map) -> None:
    event = inst.kwargs.get("event", None)
    if not isinstance(event, (SEvent, DEvent)):
        raise TypeError(f"event_set requires eventtype, current type: {type(event)}")
    helper(f"{event.name}.set();")


def handle_event_wait(inst, helper, expr_map) -> None:
    event = inst.kwargs.get("event", None)
    if not isinstance(event, (SEvent, DEvent)):
        raise TypeError(f"event_wait requires eventtype, current type: {type(event)}")
    helper(f"{event.name}.wait();")


def handle_event_setall(inst, helper, expr_map) -> None:
    event = inst.kwargs.get("event", None)
    if not isinstance(event, (SEvent, DEvent)):
        raise TypeError(f"event_setall requires eventtype, current type: {type(event)}")
    helper(f"{event.name}.setall();")


def handle_event_release(inst, helper, expr_map) -> None:
    event = inst.kwargs.get("event", None)
    if not isinstance(event, (SEvent, DEvent)):
        raise TypeError(f"event_release requires eventtype, current type: {type(event)}")
    helper(f"{event.name}.release();")
