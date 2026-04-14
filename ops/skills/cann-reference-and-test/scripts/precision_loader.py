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
# 精度标准加载模块.
#
# 从 ops-precision-standard skill 动态加载精度阈值。
# 严格按照 ops-precision-standard/reference/ 中的标准定义。
#
# Threshold 来源：
# - community: float_compute_community.md
# - enterprise: float_compute.md

# 标准库导入
import re
from enum import Enum
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np


class PrecisionStandard(Enum):
    """精度标准类型."""
    COMMUNITY = "community"      # 社区标准（单标杆 Threshold）
    ENTERPRISE = "enterprise"    # 商用标准（双标杆 Ratio）


class PrecisionLevel(Enum):
    """商用标准精度等级."""
    L0 = "L0"    # 常规算子
    L1 = "L1"    # 重要算子
    L2 = "L2"    # 关键算子


# ─────────────────────────────────────────────
# 社区标准阈值（来自 float_compute_community.md）
# ─────────────────────────────────────────────

# 从 ops-precision-standard/reference/float_compute_community.md 提取的阈值
# | 数据类型 | Threshold | 数值 |
# | **FLOAT16** | 2^-10 | 约0.000977 |
# | **BFLOAT16** | 2^-7 | 约0.00781 |
# | **FLOAT32** | 2^-13 | 约0.000122 |
# | **HiFLOAT32** | 2^-11 | 约0.000488 |
# | **FLOAT8 E4M3** | 2^-3 | 约0.125 |
# | **FLOAT8 E5M2** | 2^-2 | 约0.25 |

COMMUNITY_THRESHOLDS: Dict[str, float] = {
    # 浮点类型
    "float16": 2 ** -10,       # ≈ 0.000977
    "float32": 2 ** -13,       # ≈ 0.000122
    "bfloat16": 2 ** -7,       # ≈ 0.00781
    "hifloat32": 2 ** -11,     # ≈ 0.000488
    "float8_e4m3": 2 ** -3,    # ≈ 0.125
    "float8_e5m2": 2 ** -2,    # ≈ 0.25

    # NumPy dtype 别名
    "float16": 2 ** -10,
    "float32": 2 ** -13,

    # 整型精确匹配
    "int8": 0.0,
    "int16": 0.0,
    "int32": 0.0,
    "int64": 0.0,
    "uint8": 0.0,
    "uint16": 0.0,
    "uint32": 0.0,
    "uint64": 0.0,
}


# ─────────────────────────────────────────────
# 商用标准 Ratio 阈值（来自 float_compute.md）
# ─────────────────────────────────────────────

# | 精度等级 | MARE Ratio | MERE Ratio | RMSE Ratio |
# | **L0** | ≤10 | ≤2 | ≤2 |
# | **L1** | ≤5 | ≤1.5 | ≤1.5 |
# | **L2** | ≤2 | ≤1.2 | ≤1.2 |

ENTERPRISE_RATIO_THRESHOLDS: Dict[str, Dict[str, float]] = {
    "L0": {"mare": 10, "mere": 2, "rmse": 2},
    "L1": {"mare": 5, "mere": 1.5, "rmse": 1.5},
    "L2": {"mare": 2, "mere": 1.2, "rmse": 1.2},
}


# ─────────────────────────────────────────────
# 公共接口
# ─────────────────────────────────────────────

def get_community_threshold(dtype: np.dtype) -> float:
    """获取社区标准阈值.

    Args:
        dtype: 数据类型（np.dtype）

    Returns:
        Threshold 值，INT 类型返回 0（精确匹配）

    Note:
        阈值来源：ops-precision-standard/reference/float_compute_community.md
    """
    # INT 类型精确匹配
    if dtype.kind in ('i', 'u'):
        return 0.0

    dtype_str = str(dtype).lower().replace("numpy.", "")

    # 直接匹配
    if dtype_str in COMMUNITY_THRESHOLDS:
        return COMMUNITY_THRESHOLDS[dtype_str]

    # 尝试别名匹配
    dtype_str = dtype_str.replace("float16", "float16")
    dtype_str = dtype_str.replace("float32", "float32")

    if dtype_str in COMMUNITY_THRESHOLDS:
        return COMMUNITY_THRESHOLDS[dtype_str]

    # 默认返回 float16 阈值（最严格）
    return COMMUNITY_THRESHOLDS["float16"]


def get_community_tolerance(dtype: np.dtype) -> Tuple[float, float]:
    """获取社区标准容差.

    Args:
        dtype: 数据类型

    Returns:
        (threshold, mare_threshold) 元组
        - threshold: MERE 判定阈值
        - mare_threshold: MARE 判定阈值（10 * threshold）
    """
    threshold = get_community_threshold(dtype)
    mare_threshold = 10 * threshold
    return (threshold, mare_threshold)


def get_enterprise_ratio_thresholds(level: PrecisionLevel = PrecisionLevel.L1) -> Dict[str, float]:
    """获取商用标准 Ratio 阈值.

    Args:
        level: 精度等级（L0/L1/L2）

    Returns:
        包含 mare, mere, rmse ratio 阈值的字典

    Note:
        阈值来源：ops-precision-standard/reference/float_compute.md
    """
    return ENTERPRISE_RATIO_THRESHOLDS[level.value].copy()


def get_threshold(
    dtype: np.dtype,
    standard: PrecisionStandard = PrecisionStandard.COMMUNITY,
    **kwargs
) -> Tuple[float, float]:
    """统一的阈值获取接口.

    Args:
        dtype: 数据类型
        standard: 精度标准类型（community/enterprise）
        **kwargs:
            - precision_level: L0/L1/L2 (enterprise 时必需)

    Returns:
        (threshold, mare_threshold) 元组
        - community: (threshold, 10*threshold)
        - enterprise: (mere_ratio, mare_ratio) 根据 precision_level
    """
    if standard == PrecisionStandard.COMMUNITY:
        return get_community_tolerance(dtype)
    else:  # ENTERPRISE
        level = kwargs.get("precision_level", PrecisionLevel.L1)
        if isinstance(level, str):
            level = PrecisionLevel(level)
        thresholds = get_enterprise_ratio_thresholds(level)
        return (thresholds["mere"], thresholds["mare"])


def get_dtype_from_string(dtype_str: str) -> np.dtype:
    """从字符串获取 np.dtype.

    Args:
        dtype_str: 数据类型字符串（如 "float16", "fp16", "FP16"）

    Returns:
        np.dtype 对象
    """
    dtype_map = {
        "fp16": "float16",
        "float16": "float16",
        "f16": "float16",

        "fp32": "float32",
        "float32": "float32",
        "f32": "float32",

        "bf16": "bfloat16",
        "bfloat16": "bfloat16",

        "hifp32": "float32",  # HiFP32 使用 FP32 阈值

        "int8": "int8",
        "int16": "int16",
        "int32": "int32",
        "int64": "int64",
    }

    dtype_str_lower = dtype_str.lower().replace(" ", "")

    if dtype_str_lower in dtype_map:
        return np.dtype(dtype_map[dtype_str_lower])

    # 直接尝试转换
    try:
        return np.dtype(dtype_str_lower)
    except TypeError:
        # 默认返回 float16
        return np.dtype("float16")


# ─────────────────────────────────────────────
# 从 Markdown 文件动态加载（可选实现）
# ─────────────────────────────────────────────

def load_thresholds_from_md(md_path: Path) -> Dict[str, float]:
    """从 Markdown 文件动态加载阈值.

    Args:
        md_path: ops-precision-standard/reference/ 下的 .md 文件路径

    Returns:
        dtype -> threshold 的字典
    """
    if not md_path.exists():
        # 文件不存在时返回硬编码的默认值
        return COMMUNITY_THRESHOLDS.copy()

    content = md_path.read_text()

    thresholds = {}

    # 解析表格中的阈值，如 | **FLOAT16** | 2^-10 | 约0.000977 |
    pattern = r'\*\*(FLOAT\d+|BFLOAT\d+|HIFLOAT\d+|FLOAT8\s*\w+)\*\*\s*\|\s*2\^-(\d+)'

    for match in re.finditer(pattern, content, re.IGNORECASE):
        dtype = match.group(1).lower().replace(" ", "_")
        exp = int(match.group(2))
        thresholds[dtype] = 2 ** -exp

    return thresholds if thresholds else COMMUNITY_THRESHOLDS.copy()


# ─────────────────────────────────────────────
# 验证和调试
# ─────────────────────────────────────────────

def _validate_thresholds():
    """验证阈值是否正确设置."""
    print("=== 精度标准验证 ===\n")

    print("社区标准阈值（来自 float_compute_community.md）:")
    print(f"  {'数据类型':<15} {'Threshold':<15} {'数值'}")
    print(f"  {'-'*15} {'-'*15} {'-'*15}")
    for dtype_str, threshold in sorted(COMMUNITY_THRESHOLDS.items()):
        if dtype_str.startswith("float") or dtype_str.startswith("bfloat"):
            print(f"  {dtype_str:<15} 2^{int(np.log2(threshold)):<15} {threshold:.6f}")

    print("\n商用标准 Ratio 阈值（来自 float_compute.md）:")
    print(f"  {'等级':<5} {'MARE Ratio':<12} {'MERE Ratio':<12} {'RMSE Ratio':<12}")
    print(f"  {'-'*5} {'-'*12} {'-'*12} {'-'*12}")
    for level, thresholds in ENTERPRISE_RATIO_THRESHOLDS.items():
        print(f"  {level:<5} ≤{thresholds['mare']:<11} ≤{thresholds['mere']:<11} ≤{thresholds['rmse']:<11}")


if __name__ == "__main__":
    _validate_thresholds()

    # 示例用法
    print("\n=== 示例用法 ===\n")

    for dtype_str in ["float16", "float32", "int32"]:
        dtype = np.dtype(dtype_str)
        threshold, mare_threshold = get_community_tolerance(dtype)
        print(f"{dtype_str:>8}: threshold={threshold:.6f}, mare_threshold={mare_threshold:.6f}")

    # bfloat16 特殊处理
    print(f"{'bfloat16':>8}: threshold={COMMUNITY_THRESHOLDS['bfloat16']:.6f}, mare_threshold={10 * COMMUNITY_THRESHOLDS['bfloat16']:.6f}")
