# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import Tensor, value_to_cpp


def handle_vec_gather(inst, helper, expr_map) -> None:
    dst = inst.kwargs.get("dst", None)
    if not isinstance(dst, Tensor):
        raise TypeError(f"Gather requires Tensor type, current type: {type(dst)}")
    src = inst.kwargs.get("src", None)
    if not isinstance(src, Tensor):
        raise TypeError(f"Gather requires Tensor type, current type: {type(src)}")
    offset = inst.kwargs.get("offset", None)
    dst_expr = value_to_cpp(dst, expr_map)
    src_expr = value_to_cpp(src, expr_map)
    offset_expr = value_to_cpp(offset, expr_map)
    start_idx_expr = value_to_cpp(inst.kwargs.get("start_idx", None), expr_map)
    repeat = value_to_cpp(inst.kwargs.get("repeat", None), expr_map)
    dst_rep_stride = value_to_cpp(inst.kwargs.get("dst_rep_stride", None), expr_map)
    helper(
        f"Gather({dst_expr}, {src_expr}, {offset_expr}, {start_idx_expr}, "
        f"VECTORFULLMASK, {repeat}, {dst_rep_stride});"
    )


def handle_vec_scatter(inst, helper, expr_map) -> None:
    dst = inst.kwargs.get("dst", None)
    if not isinstance(dst, Tensor):
        raise TypeError(f"Scatter requires Tensor type, current type: {type(dst)}")
    src = inst.kwargs.get("src", None)
    if not isinstance(src, Tensor):
        raise TypeError(f"Scatter requires Tensor type, current type: {type(src)}")
    offset = inst.kwargs.get("offset", None)
    dst_expr = value_to_cpp(dst, expr_map)
    src_expr = value_to_cpp(src, expr_map)
    offset_expr = value_to_cpp(offset, expr_map)
    start_idx_expr = value_to_cpp(inst.kwargs.get("start_idx", None), expr_map)
    repeat = value_to_cpp(inst.kwargs.get("repeat", None), expr_map)
    src_rep_stride = value_to_cpp(inst.kwargs.get("src_rep_stride", None), expr_map)
    helper(
        f"Scatter({dst_expr}, {src_expr}, {offset_expr}, {start_idx_expr}, "
        f"VECTORFULLMASK, {repeat}, {src_rep_stride});"
    )
