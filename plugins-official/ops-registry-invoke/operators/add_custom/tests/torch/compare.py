# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
"""
精度比对模块 - add_custom 算子

精度标准来源：
  spec.yaml numerical_tolerance.per_dtype:
    float16:  rtol=1e-3, atol=1e-3
    bfloat16: rtol=1e-2, atol=1e-2
    float32:  rtol=1e-4, atol=1e-4

比对方式：allclose (|actual - golden| <= atol + rtol * |golden|)
对于 NaN/Inf 特殊值，使用独立比对逻辑。
"""

import torch
import math

# ============================================================================
# 精度阈值（来源：spec.yaml numerical_tolerance.per_dtype）
# ============================================================================

TOLERANCE = {
    torch.float16: {"rtol": 1e-3, "atol": 1e-3},
    torch.bfloat16: {"rtol": 1e-2, "atol": 1e-2},
    torch.float32: {"rtol": 1e-4, "atol": 1e-4},
}


def get_tolerance(dtype: torch.dtype):
    """获取指定 dtype 的精度阈值"""
    return TOLERANCE.get(dtype, {"rtol": 1e-4, "atol": 1e-4})


# ============================================================================
# 浮点比对：allclose 风格
# ============================================================================

def _compare_float(golden: torch.Tensor, actual: torch.Tensor) -> bool:
    """allclose 风格浮点比对"""
    tol = get_tolerance(golden.dtype)
    rtol = tol["rtol"]
    atol = tol["atol"]

    golden_f = golden.flatten().float()
    actual_f = actual.flatten().float()

    # 检查 NaN/Inf 位置是否一致
    golden_nan = torch.isnan(golden_f)
    actual_nan = torch.isnan(actual_f)
    golden_inf = torch.isinf(golden_f)
    actual_inf = torch.isinf(actual_f)

    nan_mismatch = not torch.equal(golden_nan, actual_nan)
    inf_mismatch = not torch.equal(golden_inf, actual_inf)

    if nan_mismatch:
        print(f"    NaN 位置不匹配: golden_nan={golden_nan.sum().item()}, "
              f"actual_nan={actual_nan.sum().item()}")
        return False

    if inf_mismatch:
        print(f"    Inf 位置不匹配: golden_inf={golden_inf.sum().item()}, "
              f"actual_inf={actual_inf.sum().item()}")
        return False

    # 跳过 NaN/Inf 位置的常规比对
    mask = ~(golden_nan | golden_inf)
    if mask.sum() == 0:
        return True

    diff = (golden_f[mask] - actual_f[mask]).abs()
    max_abs_err = diff.max().item()
    rel_err = diff / (golden_f[mask].abs() + 1e-12)
    max_rel_err = rel_err.max().item()

    # allclose: |actual - golden| <= atol + rtol * |golden|
    allclose_mask = diff <= (atol + rtol * golden_f[mask].abs())
    mismatch_count = (~allclose_mask).sum().item()

    passed = (mismatch_count == 0)

    print(f"    MaxAbsErr={max_abs_err:.4e}, MaxRelErr={max_rel_err:.4e}, "
          f"rtol={rtol:.1e}, atol={atol:.1e}, elements={mask.sum().item()}, "
          f"mismatch={mismatch_count}")

    if not passed:
        # 打印最大差异位置
        max_idx = diff.argmax().item()
        orig_idx = torch.where(mask)[0][max_idx].item()
        print(f"    最大差异位置: [{orig_idx}] Golden={golden_f[orig_idx].item():.6f}, "
              f"Actual={actual_f[orig_idx].item():.6f}")

    return passed


# ============================================================================
# 统一入口
# ============================================================================

def compare_results(golden: torch.Tensor, actual: torch.Tensor) -> bool:
    """比对 golden 与实际结果"""
    if golden.shape != actual.shape:
        print(f"    Shape 不匹配: golden={list(golden.shape)}, actual={list(actual.shape)}")
        return False

    if golden.dtype != actual.dtype:
        print(f"    Dtype 不匹配: golden={golden.dtype}, actual={actual.dtype}")
        return False

    return _compare_float(golden, actual)
