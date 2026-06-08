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
精度比对模块 - matmul_bf16

精度标准来源 (spec.yaml numerical_tolerance.per_dtype):
  - bfloat16: rtol=2.0e-2 (0.02), atol=2.0e-2 (0.02), metric=max_relative

比对公式 (TEST.md §6):
  max_relative_diff = max(|npu - golden| / (|golden| + eps))
  pass_condition: max_relative_diff < rtol  OR  |npu - golden| < atol

社区标准 (额外报告):
  - BF16 Threshold = 2^-7 ≈ 0.00781
  - MERE < 0.00781 (平均相对误差)
  - MARE < 0.0781 (最大相对误差, 10 × Threshold)
"""

import torch
import math


# ============================================================================
# 浮点精度阈值
# ============================================================================

# spec.yaml numerical_tolerance.per_dtype (唯一真值源)
SPEC_RTOL = {
    torch.bfloat16: 0.02,
    torch.float16: 0.02,
    torch.float32: 1e-5,
}

SPEC_ATOL = {
    torch.bfloat16: 0.02,
    torch.float16: 0.02,
    torch.float32: 1e-8,
}

# 社区标准 MERE/MARE Threshold (额外报告指标, 不作为通过判定)
COMMUNITY_THRESHOLD = {
    torch.bfloat16: 2 ** (-7),       # ~0.00781
    torch.float16: 2 ** (-10),       # ~0.000977
    torch.float32: 2 ** (-13),       # ~0.000122
}


def _get_spec_rtol(dtype: torch.dtype) -> float:
    """根据 dtype 获取 spec.yaml rtol"""
    return SPEC_RTOL.get(dtype, 1e-5)


def _get_spec_atol(dtype: torch.dtype) -> float:
    """根据 dtype 获取 spec.yaml atol"""
    return SPEC_ATOL.get(dtype, 1e-8)


def _get_community_threshold(dtype: torch.dtype) -> float:
    """根据 dtype 获取社区 MERE 阈值"""
    return COMMUNITY_THRESHOLD.get(dtype, 2 ** (-13))


# ============================================================================
# 浮点比对: max_relative + MERE/MARE
# ============================================================================

def _compare_float(golden: torch.Tensor, actual: torch.Tensor,
                   rtol: float = None, atol: float = None) -> dict:
    """
    浮点精度比对

    通过条件 (spec.yaml):
      max_relative_diff < rtol  OR  |npu - golden| < atol

    额外报告社区标准:
      MERE < community_threshold
      MARE < 10 * community_threshold

    返回:
      dict with keys: passed, max_relative, mere, mare, max_absolute, fail_count, details
    """
    rtol = rtol or _get_spec_rtol(golden.dtype)
    atol = atol or _get_spec_atol(golden.dtype)

    golden_f = golden.flatten().float()
    actual_f = actual.flatten().float()

    # 处理 NaN: 如果 golden 有 NaN, actual 也应该有 NaN
    golden_nan_mask = golden_f.isnan()
    actual_nan_mask = actual_f.isnan()

    # NaN 比对: NaN 位置应一致
    nan_match = torch.equal(golden_nan_mask, actual_nan_mask)
    if not nan_match:
        nan_diff = (golden_nan_mask != actual_nan_mask).sum().item()
        return {
            "passed": False,
            "max_relative": float('inf'),
            "mere": float('inf'),
            "mare": float('inf'),
            "max_absolute": float('inf'),
            "fail_count": nan_diff,
            "details": f"NaN 位置不匹配: {nan_diff} 个元素"
        }

    # 处理 Inf: 如果 golden 有 Inf, actual 也应该有 Inf (或 overflow)
    golden_inf_mask = golden_f.isinf()
    actual_inf_mask = actual_f.isinf()
    inf_positions = golden_inf_mask | actual_inf_mask

    # 排除 NaN 和 Inf 位置进行数值比对
    valid_mask = ~(golden_nan_mask | golden_inf_mask | actual_inf_mask)
    golden_valid = golden_f[valid_mask]
    actual_valid = actual_f[valid_mask]

    if golden_valid.numel() == 0:
        # 所有元素都是 NaN/Inf, 仅检查 NaN/Inf 一致性
        inf_match = torch.equal(golden_inf_mask, actual_inf_mask)
        return {
            "passed": inf_match,
            "max_relative": 0.0,
            "mere": 0.0,
            "mare": 0.0,
            "max_absolute": 0.0,
            "fail_count": 0 if inf_match else golden_inf_mask.sum().item(),
            "details": "所有元素为 NaN/Inf"
        }

    eps = 1e-7
    abs_diff = (golden_valid - actual_valid).abs()
    relative_errors = abs_diff / (golden_valid.abs() + eps)

    max_relative = relative_errors.max().item()
    mere = relative_errors.mean().item()  # MERE (Mean Error Relative)
    mare = max_relative                    # MARE (Max Error Relative)
    max_absolute = abs_diff.max().item()

    # spec.yaml 通过条件: max_relative < rtol OR abs_diff < atol
    element_pass = (relative_errors < rtol) | (abs_diff < atol)
    fail_count = (~element_pass).sum().item()
    passed = (fail_count == 0)

    # 社区标准额外报告
    community_threshold = _get_community_threshold(golden.dtype)
    mere_pass = mere < community_threshold
    mare_pass = mare < 10 * community_threshold

    # Inf 比对: Inf 位置应一致
    inf_match = torch.equal(golden_inf_mask, actual_inf_mask)
    if not inf_match:
        passed = False
        fail_count += (~inf_match).sum().item()

    details = ""
    if not passed:
        details = f"fail_count={fail_count}"
        if fail_count > 0 and fail_count <= 5:
            # 打印前5个不匹配位置
            fail_indices = (~element_pass).nonzero(as_tuple=True)[0][:5]
            for idx in fail_indices:
                g_val = golden_valid[idx].item()
                a_val = actual_valid[idx].item()
                rel = relative_errors[idx].item()
                abs_d = abs_diff[idx].item()
                details += f"\n    [{idx.item()}] golden={g_val:.6f}, actual={a_val:.6f}, "
                details += f"rel={rel:.2e}, abs={abs_d:.2e}"

    # 报告格式
    report_lines = []
    if passed:
        report_lines.append(
            f"  [PASS] max_rel={max_relative:.2e}, MERE={mere:.2e}, "
            f"max_abs={max_absolute:.2e} ({golden_valid.numel()} elems, "
            f"spec rtol={rtol} atol={atol})"
        )
    else:
        report_lines.append(
            f"  [FAIL] max_rel={max_relative:.2e} (>= {rtol} for {fail_count} elems), "
            f"MERE={mere:.2e}, max_abs={max_absolute:.2e}"
        )

    report_lines.append(
        f"  社区标准: MERE={mere:.2e} ({'<' if mere_pass else '>='} "
        f"{community_threshold:.2e}), MARE={mare:.2e} ({'<' if mare_pass else '>='} "
        f"{10*community_threshold:.2e})"
    )

    for line in report_lines:
        print(line)

    return {
        "passed": passed,
        "max_relative": max_relative,
        "mere": mere,
        "mare": mare,
        "max_absolute": max_absolute,
        "fail_count": fail_count,
        "details": details
    }


# ============================================================================
# 整型比对: 精确匹配
# ============================================================================

def _compare_integer(golden: torch.Tensor, actual: torch.Tensor) -> dict:
    """整数精度比对 (二进制一致)"""
    passed = torch.equal(golden, actual)
    if not passed:
        mask = golden != actual
        mismatch = mask.sum().item()
        first_idx = mask.flatten().nonzero()[0].item()
        print(f"    不匹配元素数: {mismatch} (首个位置: {first_idx})")
    return {
        "passed": passed,
        "max_relative": 0.0,
        "mere": 0.0,
        "mare": 0.0,
        "max_absolute": 0.0,
        "fail_count": 0 if passed else mismatch,
        "details": ""
    }


# ============================================================================
# 统一入口
# ============================================================================

def compare_results(golden: torch.Tensor, actual: torch.Tensor,
                    rtol: float = None, atol: float = None) -> dict:
    """
    比对 golden 与实际结果, 失败时打印差异详情

    返回:
      dict with keys: passed, max_relative, mere, mare, max_absolute, fail_count, details
    """
    if golden.dtype.is_floating_point:
        return _compare_float(golden, actual, rtol, atol)
    else:
        return _compare_integer(golden, actual)


def compare_nan_propagation(golden: torch.Tensor, actual: torch.Tensor) -> dict:
    """
    NaN 传播验证: golden 含 NaN → actual 应含 NaN (整张量)

    spec.yaml extreme_inputs: "含 NaN → produces_nan (整张量)"

    通过条件:
      - golden 中任意元素为 NaN → actual 中所有元素应为 NaN (整张量传播)
      - golden 中无 NaN → 使用标准精度比对
    """
    golden_f = golden.flatten().float()

    if golden_f.isnan().any():
        # NaN 传播验证: actual 应全为 NaN
        actual_f = actual.flatten().float()
        all_nan = actual_f.isnan().all().item()
        nan_ratio = actual_f.isnan().sum().item() / actual_f.numel()

        print(f"  NaN传播: golden含NaN, actual NaN比例={nan_ratio:.2%}")
        if all_nan:
            print(f"  [PASS] 整张量NaN传播 (produces_nan)")
        else:
            non_nan_count = (~actual_f.isnan()).sum().item()
            print(f"  [FAIL] 非整张量NaN传播, {non_nan_count}个非NaN元素")

        return {
            "passed": all_nan,
            "max_relative": float('nan'),
            "mere": float('nan'),
            "mare": float('nan'),
            "max_absolute": float('nan'),
            "fail_count": 0 if all_nan else non_nan_count,
            "details": "NaN propagation check"
        }
    else:
        # 无 NaN, 使用标准精度比对
        return compare_results(golden, actual)


def compare_zero_propagation(golden: torch.Tensor, actual: torch.Tensor) -> dict:
    """
    零传播验证: 全零输入 → 输出应全零

    spec.yaml extreme_inputs: "全零 → zero_propagation invariant → 输出全零"
    """
    all_zero = (actual == 0).all().item()
    if all_zero:
        print(f"  [PASS] zero_propagation invariant (输出全零)")
    else:
        non_zero_count = (actual != 0).sum().item()
        max_val = actual.abs().max().item()
        print(f"  [FAIL] 非全零输出, {non_zero_count}个非零元素, max={max_val:.6e}")

    return {
        "passed": all_zero,
        "max_relative": 0.0,
        "mere": 0.0,
        "mare": 0.0,
        "max_absolute": actual.abs().max().item(),
        "fail_count": 0 if all_zero else non_zero_count,
        "details": "zero_propagation check"
    }