# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .common import Tensor, dtype_to_cpp, value_to_cpp

_select_cnt = 0


def handle_vec_select(inst, helper, expr_map) -> None:
    global _select_cnt
    dst = inst.kwargs.get("dst", None)
    if not isinstance(dst, Tensor):
        raise TypeError(f"select requires Tensor type, current type: {type(dst)}")
    selmask = inst.kwargs.get("selmask", None)
    if not isinstance(selmask, Tensor):
        raise TypeError(f"select requires Tensor type for selmask, current type: {type(selmask)}")
    src1 = inst.kwargs.get("src1", None)
    if not isinstance(src1, Tensor):
        raise TypeError(f"select requires Tensor type, current type: {type(src1)}")
    src2 = inst.kwargs.get("src2", None)

    selmask_dtype = dtype_to_cpp(selmask.dtype)

    dst_expr = value_to_cpp(dst, expr_map)
    selmask_expr = value_to_cpp(selmask, expr_map)
    src1_expr = value_to_cpp(src1, expr_map)
    src2_expr = value_to_cpp(src2, expr_map)
    mode = inst.kwargs.get("mode", None)
    if mode is None:
        mode_name = "TENSOR_TENSOR" if isinstance(src2, Tensor) else "TENSOR_SCALAR"
    else:
        mode_name = value_to_cpp(mode, expr_map)
    repeat = value_to_cpp(inst.kwargs.get("repeat", None), expr_map)
    dst_blk_stride = value_to_cpp(inst.kwargs.get("dst_blk_stride", None), expr_map)
    src1_blk_stride = value_to_cpp(inst.kwargs.get("src1_blk_stride", None), expr_map)
    src2_blk_stride = value_to_cpp(inst.kwargs.get("src2_blk_stride", None), expr_map)
    dst_rep_stride = value_to_cpp(inst.kwargs.get("dst_rep_stride", None), expr_map)
    src1_rep_stride = value_to_cpp(inst.kwargs.get("src1_rep_stride", None), expr_map)
    src2_rep_stride = value_to_cpp(inst.kwargs.get("src2_rep_stride", None), expr_map)
    dst_dtype = dtype_to_cpp(dst.dtype)
    src1_dtype = dtype_to_cpp(src1.dtype)

    helper(f"uint64_t maskfull_{_select_cnt}[2] = {{(uint64_t)-1, (uint64_t)-1}};")
    if isinstance(src2, Tensor):
        helper(
            f"Select<{dst_dtype}, {selmask_dtype}, false>({dst_expr}, {selmask_expr}, {src1_expr}, {src2_expr}, "
            f"SELMODE::VSEL_{mode_name}_MODE, maskfull_{_select_cnt}, {repeat}, "
            f"{{(uint8_t){dst_blk_stride}, (uint8_t){src1_blk_stride}, (uint8_t){src2_blk_stride}, "
            f"(uint8_t){dst_rep_stride}, (uint8_t){src1_rep_stride}, (uint8_t){src2_rep_stride}}});"
        )
    else:
        helper(
            f"Select<{dst_dtype}, {selmask_dtype}, false>({dst_expr}, {selmask_expr}, {src1_expr}, "
            f"({src1_dtype}){src2_expr}, SELMODE::VSEL_{mode_name}_MODE, maskfull_{_select_cnt}, {repeat}, "
            f"{{(uint8_t){dst_blk_stride}, (uint8_t){src1_blk_stride}, (uint8_t){src2_blk_stride}, "
            f"(uint8_t){dst_rep_stride}, (uint8_t){src1_rep_stride}, (uint8_t){src2_rep_stride}}});"
        )
    _select_cnt += 1
