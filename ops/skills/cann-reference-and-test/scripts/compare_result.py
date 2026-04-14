#!/usr/bin/env python3
# coding: utf-8
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
# Reference 对拍脚本.
#
# 严格按照 ops-precision-standard 精度标准实现。
# 使用 MERE/MARE 指标，不是 allclose.
#
# 阈值来源：
# - community: ops-precision-standard/reference/float_compute_community.md
# - enterprise: ops-precision-standard/reference/float_compute.md

# 标准库导入
import argparse
import json
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional

# 第三方库导入
import numpy as np

# 导入精度标准加载模块
from precision_loader import (
    get_community_tolerance,
    get_enterprise_ratio_thresholds,
    get_threshold,
    PrecisionStandard,
    PrecisionLevel,
    get_dtype_from_string,
)


# ─────────────────────────────────────────────
# 兼容性接口（保持向后兼容）
# ─────────────────────────────────────────────

def get_threshold_by_dtype(
    dtype: np.dtype,
    standard: str = "community"
) -> float:
    """根据 dtype 和标准获取 Threshold（兼容接口）.

    Args:
        dtype: 数据类型（np.dtype）
        standard: 精度标准类型（community/enterprise）

    Returns:
        Threshold 值，INT 类型返回 0（精确匹配）

    Note:
        阈值来源：ops-precision-standard/reference/
        - community: float_compute_community.md
        - enterprise: float_compute.md
    """
    std = PrecisionStandard.COMMUNITY if standard == "community" else PrecisionStandard.ENTERPRISE
    threshold, _ = get_threshold(dtype, std)
    return threshold


def get_tolerance_by_dtype(
    dtype: np.dtype,
    standard: str = "community"
) -> Tuple[float, float]:
    """获取 MERE/MARE 阈值（兼容接口）.

    Args:
        dtype: 数据类型
        standard: 精度标准类型（community/enterprise）

    Returns:
        (threshold, mare_threshold) 元组
        - threshold: MERE 判定阈值
        - mare_threshold: MARE 判定阈值（10 * threshold）
    """
    std = PrecisionStandard.COMMUNITY if standard == "community" else PrecisionStandard.ENTERPRISE
    return get_threshold(dtype, std)


# ─────────────────────────────────────────────
# MERE/MARE 指标计算
# ─────────────────────────────────────────────

def compute_mere(actual: np.ndarray, expected: np.ndarray) -> float:
    """计算平均相对误差（MERE）.

    MERE = avg(|actual - expected| / (|expected| + 1e-7))

    Args:
        actual: NPU 输出
        expected: Reference 输出

    Returns:
        MERE 值
    """
    relative_error = np.abs(actual - expected) / (np.abs(expected) + 1e-7)
    return float(np.mean(relative_error))


def compute_mare(actual: np.ndarray, expected: np.ndarray) -> float:
    """计算最大相对误差（MARE）.

    MARE = max(|actual - expected| / (|expected| + 1e-7))

    Args:
        actual: NPU 输出
        expected: Reference 输出

    Returns:
        MARE 值
    """
    relative_error = np.abs(actual - expected) / (np.abs(expected) + 1e-7)
    return float(np.max(relative_error))


# ─────────────────────────────────────────────
# 对拍结果比较（严格按照精度标准）
# ─────────────────────────────────────────────

def compare_results(
    actual: np.ndarray,
    expected: np.ndarray,
    dtype: np.dtype,
    standard: str = "community",
) -> Dict[str, Any]:
    """对拍结果比较（使用 MERE/MARE 指标）.

    判定标准：
        1. MERE < Threshold
        2. MARE < 10 * Threshold

    Threshold 值根据 standard 参数从 ops-precision-standard 获取。

    Args:
        actual: NPU 输出
        expected: Reference 输出
        dtype: 数据类型
        standard: 精度标准类型（community/enterprise）

    Returns:
        对拍结果字典
    """
    # shape 检查
    if actual.shape != expected.shape:
        return {
            "pass": False,
            "error": "shape_mismatch",
            "actual_shape": list(actual.shape),
            "expected_shape": list(expected.shape),
        }

    # 获取阈值
    threshold, mare_threshold = get_tolerance_by_dtype(dtype, standard)

    # 计算 MERE/MARE
    mere = compute_mere(actual, expected)
    mare = compute_mare(actual, expected)

    # 判定
    mere_pass = mere < threshold
    mare_pass = mare < mare_threshold
    is_pass = mere_pass and mare_pass

    return {
        "pass": is_pass,
        "mere": mere,
        "mare": mare,
        "threshold": threshold,
        "mare_threshold": mare_threshold,
        "mere_pass": mere_pass,
        "mare_pass": mare_pass,
        "dtype": str(dtype),
    }


def compare_results_ratio(
    actual: np.ndarray,
    expected: np.ndarray,
    benchmark: np.ndarray,
    dtype: np.dtype,
    precision_level: str = "L1",
) -> Dict[str, Any]:
    """对拍结果比较（商用标准，双标杆 Ratio）.

    判定标准（商用标准）：
        Ratio = NPU误差 / Benchmark误差

    Args:
        actual: NPU 输出
        expected: Reference 输出（高精度）
        benchmark: Benchmark 输出（三方芯片）
        dtype: 数据类型
        precision_level: 精度等级（L0/L1/L2）

    Returns:
        对拍结果字典

    Note:
        阈值来源：ops-precision-standard/reference/float_compute.md
    """
    # 从 precision_loader 获取阈值
    try:
        level = PrecisionLevel(precision_level)
    except ValueError:
        level = PrecisionLevel.L1

    thresholds = get_enterprise_ratio_thresholds(level)

    # 计算误差
    mare_npu = compute_mare(actual, expected)
    mare_bench = compute_mare(benchmark, expected)

    mere_npu = compute_mere(actual, expected)
    mere_bench = compute_mere(benchmark, expected)

    # 避免 benchmark 误差为 0
    mare_bench = max(mare_bench, 1e-10)
    mere_bench = max(mere_bench, 1e-10)

    # 计算 Ratio
    mare_ratio = mare_npu / mare_bench
    mere_ratio = mere_npu / mere_bench

    # 判定
    mare_pass = mare_ratio <= thresholds["mare"]
    mere_pass = mere_ratio <= thresholds["mere"]
    is_pass = mare_pass and mere_pass

    return {
        "pass": is_pass,
        "precision_level": precision_level,
        "mare_npu": mare_npu,
        "mare_bench": mare_bench,
        "mere_npu": mere_npu,
        "mere_bench": mere_bench,
        "mare_ratio": mare_ratio,
        "mere_ratio": mere_ratio,
        "thresholds": thresholds,
        "dtype": str(dtype),
    }


# ─────────────────────────────────────────────
# 批量验证
# ─────────────────────────────────────────────

def validate_operator(
    operator_name: str,
    reference_func: callable,
    npu_func: callable,
    test_cases: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """验证算子正确性（使用 MERE/MARE 指标）.

    Args:
        operator_name: 算子名称
        reference_func: Reference 函数
        npu_func: NPU 执行函数
        test_cases: 测试用例列表

    Returns:
        验证报告
    """
    results = {
        "operator_name": operator_name,
        "timestamp": None,
        "total_cases": len(test_cases),
        "passed": 0,
        "failed": 0,
        "details": [],
    }

    for i, case in enumerate(test_cases):
        # 准备输入
        inputs = case["inputs"]
        dtype = np.dtype(case.get("dtype", "float32"))

        # Reference 计算
        expected = reference_func(**inputs)

        # NPU 计算
        actual = npu_func(**inputs)

        # 对拍（使用 MERE/MARE）
        compare_result = compare_results(actual, expected, dtype)

        if compare_result["pass"]:
            results["passed"] += 1
        else:
            results["failed"] += 1

        results["details"].append({
            "case_id": case.get("case_id", f"{i:03d}"),
            "case_desc": case.get("desc", ""),
            "pass": compare_result["pass"],
            "mere": compare_result["mere"],
            "mare": compare_result["mare"],
            "threshold": compare_result["threshold"],
        })

    return results


# ─────────────────────────────────────────────
# 主程序
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="精度验证（MERE/MARE 指标）",
        epilog="阈值来源：ops-precision-standard/reference/"
    )
    parser.add_argument("--operator", required=True, help="算子名称")
    parser.add_argument("--actual", required=True, help="NPU 输出文件（.npy）")
    parser.add_argument("--expected", required=True, help="Reference 输出文件（.npy）")
    parser.add_argument("--dtype", default="float16",
                        help="数据类型（float16/float32/bfloat16/int32等）")
    parser.add_argument("--output", default="validation_report.json", help="输出报告")
    parser.add_argument("--standard", default="community", choices=["community", "enterprise"],
                        help="精度标准类型（从 REQUIREMENTS.md 获取）")
    parser.add_argument("--benchmark", help="Benchmark 输出文件（商用标准，可选）")
    parser.add_argument("--precision-level", default="L1", choices=["L0", "L1", "L2"],
                        help="商用标准精度等级")

    args = parser.parse_args()

    # 加载数据
    actual = np.load(args.actual)
    expected = np.load(args.expected)

    # 使用 precision_loader 解析 dtype
    dtype = get_dtype_from_string(args.dtype)

    # 对拍
    if args.benchmark:
        # 商用标准（双标杆）
        benchmark = np.load(args.benchmark)
        result = compare_results_ratio(actual, expected, benchmark, dtype, args.precision_level)
        result["operator_name"] = args.operator
        result["standard"] = "enterprise"
        result["precision_level"] = args.precision_level
        result["threshold_source"] = "ops-precision-standard/reference/float_compute.md"
    else:
        # 单标杆标准（community 或 enterprise）
        result = compare_results(actual, expected, dtype, args.standard)
        result["operator_name"] = args.operator
        result["standard"] = args.standard
        result["threshold_source"] = "ops-precision-standard/reference/float_compute_community.md"

    # 保存报告
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)

    # 输出结果
    if result["pass"]:
        print(f"✅ 验证通过")
        print(f"  MERE: {result.get('mere', 'N/A'):.6f} < {result.get('threshold', 'N/A'):.6f}")
        print(f"  MARE: {result.get('mare', 'N/A'):.6f} < {result.get('mare_threshold', 'N/A'):.6f}")
    else:
        print(f"❌ 验证失败")
        print(f"  MERE: {result.get('mere', 'N/A'):.6f}, threshold: {result.get('threshold', 'N/A'):.6f}")
        print(f"  MARE: {result.get('mare', 'N/A'):.6f}, threshold: {result.get('mare_threshold', 'N/A'):.6f}")

    print(f"\n阈值来源: {result.get('threshold_source', 'N/A')}")
    print(f"报告已保存: {output_path}")


if __name__ == "__main__":
    main()
