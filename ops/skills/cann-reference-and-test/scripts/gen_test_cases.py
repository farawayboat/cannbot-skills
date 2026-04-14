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
# 测试用例生成脚本.
#
# 根据 REQUIREMENTS.md 生成四类测试用例：
# - random: 随机测试用例
# - boundary: 边界测试用例
# - extreme: 极值测试用例
# - dynamic_shape: 动态 shape 测试用例
#
# 精度标准来源：ops-precision-standard/reference/float_compute_community.md

# 标准库导入
import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

# 导入精度标准加载模块
from precision_loader import (
    get_community_tolerance,
    get_dtype_from_string,
)


# 添加 skills 路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))


@dataclass
class TestCaseCollection:
    """测试用例集合封装."""
    random: List[Dict[str, Any]]
    boundary: List[Dict[str, Any]]
    extreme: List[Dict[str, Any]]
    dynamic_shape: List[Dict[str, Any]]


def load_requirements(requirements_path: str) -> Dict[str, Any]:
    """加载 REQUIREMENTS.md 文件."""
    # 这里简化处理，实际应解析 markdown
    # 返回算子规格信息
    return {
        "operator_name": "example",
        "math_formula": "y = x + 1",
        "inputs": [{"name": "x", "shape": ["B", "M", "N"], "dtype": ["float16", "float32"]}],
        "outputs": [{"name": "y", "shape": ["B", "M", "N"], "dtype": "same_as_input"}],
        "supported_dtypes": ["float16", "float32"],
        "precision": {
            "float16": {"rtol": 1e-3, "atol": 1e-4},
            "float32": {"rtol": 1e-5, "atol": 1e-6},
        },
        "boundary_conditions": [],
        "dynamic_axes": ["B", "M"],
    }


def generate_random_cases(
    dtypes: List[str],
    shape_patterns: List[List[int]],
    value_ranges: List[tuple],
    count: int = 50,
    seed: int = 42,
) -> List[Dict[str, Any]]:
    """生成 random 测试用例."""
    import numpy as np

    np.random.seed(seed)
    cases = []

    for i in range(count):
        dtype_str = np.random.choice(dtypes)
        shape = shape_patterns[i % len(shape_patterns)]
        value_range = value_ranges[i % len(value_ranges)]

        # 从 ops-precision-standard 获取阈值
        dtype = get_dtype_from_string(dtype_str)
        threshold, mare_threshold = get_community_tolerance(dtype)

        cases.append({
            "case_id": f"R{i:03d}",
            "category": "random",
            "inputs": {
                "x": {
                    "shape": shape,
                    "dtype": dtype_str,
                    "value_range": list(value_range),
                }
            },
            "expected": {
                "shape": shape,
                "dtype": dtype_str,
            },
            "precision": {
                "threshold": threshold,
                "mare_threshold": mare_threshold,
                "threshold_source": "ops-precision-standard/reference/float_compute_community.md",
            },
        })

    return cases


def generate_boundary_cases(
    dtypes: List[str],
    count: int = 30,
) -> List[Dict[str, Any]]:
    """生成 boundary 测试用例."""
    cases = []

    # 边界 shape 模式
    boundary_shapes = [
        [1],                    # 最小
        [1, 1],
        [1, 1, 1],
        [2],                    # 非对齐
        [3],
        [5],
        [16],                   # 对齐
        [32],
        [64],
        [1, 1024],              # 单维度
        [1024, 1],
        [1, 1, 256],
        [256, 1, 1],
    ]

    for i, shape in enumerate(boundary_shapes[:count]):
        dtype = dtypes[i % len(dtypes)]

        cases.append({
            "case_id": f"B{i:03d}",
            "category": "boundary",
            "inputs": {
                "x": {
                    "shape": shape,
                    "dtype": dtype,
                    "value": 0.5,  # 固定值
                }
            },
            "expected": {
                "shape": shape,
                "dtype": dtype,
            },
            "description": f"boundary shape: {shape}",
        })

    return cases


def generate_extreme_cases(
    dtypes: List[str],
    count: int = 20,
) -> List[Dict[str, Any]]:
    """生成 extreme 测试用例."""
    import numpy as np

    cases = []

    extreme_types = [
        ("all_zeros", lambda s, dt: np.zeros(s, dtype=dt)),
        ("all_ones", lambda s, dt: np.ones(s, dtype=dt) * 0.5),
        ("all_same", lambda s, dt: np.full(s, 0.25, dtype=dt)),
        ("max_value", lambda s, dt: (
            np.full(s, np.finfo(dt).max, dtype=dt) if dt.startswith("float")
            else np.full(s, 127, dtype=dt)
        )),
        ("min_value", lambda s, dt: (
            np.full(s, np.finfo(dt).min, dtype=dt) if dt.startswith("float")
            else np.full(s, -128, dtype=dt)
        )),
        ("tiny_value", lambda s, dt: np.full(s, 1e-6, dtype=dt)),
    ]

    for i, (desc, generator) in enumerate(extreme_types):
        if i >= count:
            break

        dtype = dtypes[i % len(dtypes)]
        shape = [4, 4]  # 固定 shape

        value = generator(shape, dtype).tolist()

        cases.append({
            "case_id": f"E{i:03d}",
            "category": "extreme",
            "inputs": {
                "x": {
                    "shape": shape,
                    "dtype": dtype,
                    "value": value,
                }
            },
            "expected": {
                "shape": shape,
                "dtype": dtype,
            },
            "description": f"extreme: {desc}",
        })

    return cases


def generate_dynamic_shape_cases(
    dtypes: List[str],
    dynamic_axes: List[str],
    count: int = 20,
) -> List[Dict[str, Any]]:
    """生成 dynamic_shape 测试用例."""
    import itertools

    cases = []

    # 动态轴采样
    axis_samples = {
        "B": [1, 4, 16, 32],
        "M": [64, 128, 256, 512, 1024],
        "N": [64, 128, 256, 512, 1024],
        "H": [8, 16, 32],
        "W": [8, 16, 32],
    }

    # 生成组合
    combinations = []
    for axes in dynamic_axes[:3]:  # 最多3个动态轴
        samples = axis_samples.get(axes, [64])
        for val in samples:
            combinations.append((axes, val))

    for i, (axis, val) in enumerate(combinations[:count]):
        dtype = dtypes[i % len(dtypes)]

        # 构造 shape
        shape = [val, 64, 64] if axis == "B" else [4, val, 64]

        cases.append({
            "case_id": f"D{i:03d}",
            "category": "dynamic_shape",
            "inputs": {
                "x": {
                    "shape": shape,
                    "dtype": dtype,
                    "value_range": [-1, 1],
                }
            },
            "expected": {
                "shape": shape,
                "dtype": dtype,
            },
            "dynamic_axes": [axis],
            "description": f"dynamic: {axis}={val}",
        })

    return cases


def parse_arguments():
    """解析命令行参数."""
    parser = argparse.ArgumentParser(description="生成测试用例")
    parser.add_argument("--operator", required=True, help="算子名称")
    parser.add_argument("--requirements", help="REQUIREMENTS.md 路径")
    parser.add_argument("--output", default="test_cases.yaml", help="输出文件路径")
    parser.add_argument("--random-count", type=int, default=50, help="random 用例数量")
    parser.add_argument("--boundary-count", type=int, default=30, help="boundary 用例数量")
    parser.add_argument("--extreme-count", type=int, default=20, help="extreme 用例数量")
    parser.add_argument("--dynamic-count", type=int, default=20, help="dynamic_shape 用例数量")
    parser.add_argument("--seed", type=int, default=42, help="随机种子")
    return parser.parse_args()


def load_spec(requirements_path, operator_name):
    """加载需求规格或使用默认值."""
    if requirements_path:
        return load_requirements(requirements_path)
    return {
        "operator_name": operator_name,
        "supported_dtypes": ["float16", "float32"],
        "dynamic_axes": ["B", "M"],
    }


def build_precision_config(dtypes):
    """构建精度配置字典."""
    config = {}
    for dtype_str in dtypes:
        if dtype_str in ["float16", "float32", "bfloat16"]:
            threshold, mare_threshold = get_community_tolerance(np.dtype(dtype_str))
            config[dtype_str] = {
                "threshold": float(threshold),
                "mare_threshold": float(mare_threshold),
            }
    return config


def build_output_structure(spec, test_cases: TestCaseCollection, seed):
    """构建输出数据结构.

    Args:
        spec: 算子规格
        test_cases: 测试用例集合（dataclass封装）
        seed: 随机种子
    """
    return {
        "operator_name": spec["operator_name"],
        "config": {
            "random_seed": seed,
            "precision_standard": "community",
            "threshold_source": "ops-precision-standard/reference/float_compute_community.md",
            "default_precision": build_precision_config(
                spec.get("supported_dtypes", ["float16", "float32"])
            ),
        },
        "test_categories": {
            "random": {
                "description": "随机测试用例",
                "count": len(test_cases.random),
                "cases": test_cases.random,
            },
            "boundary": {
                "description": "边界测试用例",
                "count": len(test_cases.boundary),
                "cases": test_cases.boundary,
            },
            "extreme": {
                "description": "极值测试用例",
                "count": len(test_cases.extreme),
                "cases": test_cases.extreme,
            },
            "dynamic_shape": {
                "description": "动态 shape 测试用例",
                "count": len(test_cases.dynamic_shape),
                "cases": test_cases.dynamic_shape,
            },
        },
        "summary": {
            "total": (len(test_cases.random) + len(test_cases.boundary) +
                    len(test_cases.extreme) + len(test_cases.dynamic_shape)),
        },
    }


def save_test_cases(output_data, output_path):
    """保存测试用例到 YAML 文件并打印摘要."""
    import yaml

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w") as f:
        yaml.dump(output_data, f, default_flow_style=False, allow_unicode=True)

    print(f"测试用例已生成: {output_path}")
    categories = output_data["test_categories"]
    print(f"  Random: {categories['random']['count']}")
    print(f"  Boundary: {categories['boundary']['count']}")
    print(f"  Extreme: {categories['extreme']['count']}")
    print(f"  Dynamic Shape: {categories['dynamic_shape']['count']}")
    print(f"  Total: {output_data['summary']['total']}")


def main():
    """主函数：生成测试用例."""
    args = parse_arguments()
    spec = load_spec(args.requirements, args.operator)
    dtypes = spec.get("supported_dtypes", ["float16", "float32"])
    dynamic_axes = spec.get("dynamic_axes", [])

    # 生成各类用例
    random_cases = generate_random_cases(
        dtypes, [[8, 16], [16, 32], [64, 128], [128, 256]],
        [(-1, 1), (0, 1)], args.random_count, args.seed,
    )
    boundary_cases = generate_boundary_cases(dtypes, args.boundary_count)
    extreme_cases = generate_extreme_cases(dtypes, args.extreme_count)
    dynamic_cases = generate_dynamic_shape_cases(dtypes, dynamic_axes, args.dynamic_count)

    # 构建并保存输出
    test_cases = TestCaseCollection(
        random=random_cases,
        boundary=boundary_cases,
        extreme=extreme_cases,
        dynamic_shape=dynamic_cases,
    )
    all_cases = build_output_structure(spec, test_cases, args.seed)
    save_test_cases(all_cases, args.output)


if __name__ == "__main__":
    main()
