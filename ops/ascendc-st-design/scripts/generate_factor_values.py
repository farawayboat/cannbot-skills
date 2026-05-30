#!/usr/bin/env python3
#
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
#
"""
约束校验与拓扑可视化工具

基于 @solves 装饰器的约束求解引擎，提供校验模式和拓扑生成。

用法:
    # 校验模式：少量样本试探性求解，输出约束满足率报告和告警
    python generate_factor_values.py <02_test_factors.yaml> --validate --constraints <04_constraints.py>

    # 仅生成拓扑可视化
    python generate_factor_values.py <02_test_factors.yaml> --topology-only --topology-out <05_topology.md>

示例:
    python generate_factor_values.py 02_test_factors.yaml --validate --constraints 04_constraints.py --sample-size 100
    python generate_factor_values.py 02_test_factors.yaml --topology-only --topology-out 05_topology.md
"""

import sys
from typing import Dict, List, Any
from pathlib import Path

try:
    from utils import (
        normalize_dtype,
        generate_random_shape,
        generate_random_value_by_dtype,
        FLOAT_DTYPES,
        INTEGER_DTYPES,
        generate_broadcast_shapes,
        generate_unidirectional_broadcast_shapes,
        get_broadcast_result,
        MAX_SHAPE_PRODUCT,
        get_default_value_range,
    )
except ImportError:
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from utils import (
        normalize_dtype,
        generate_random_shape,
        generate_random_value_by_dtype,
        FLOAT_DTYPES,
        INTEGER_DTYPES,
        generate_broadcast_shapes,
        generate_unidirectional_broadcast_shapes,
        get_broadcast_result,
        MAX_SHAPE_PRODUCT,
        get_default_value_range,
    )


def print_summary(cases: List[Dict[str, Any]]):
    print("\n" + "=" * 70)
    print("约束校验摘要")
    print("=" * 70)

    print(f"\n校验样本数: {len(cases)}")

    if cases:
        all_factors = set()
        for case in cases:
            all_factors.update(case.keys())

        print(f"因子总数: {len(all_factors)}")

        dtype_factors = [f for f in all_factors if '.dtype' in f]
        shape_factors = [f for f in all_factors if '.shape' in f]
        exist_factors = [f for f in all_factors if '.exist' in f]
        value_range_factors = [f for f in all_factors if '.value_range' in f]

        print(f"\n因子类型分布:")
        print(f"  - dtype 因子: {len(dtype_factors)}个")
        print(f"  - shape 因子: {len(shape_factors)}个")
        print(f"  - exist 因子: {len(exist_factors)}个")
        print(f"  - value_range 因子: {len(value_range_factors)}个")

    print("\n" + "=" * 70)


def _parse_args(argv):
    factors_path = None
    constraints_path = None
    seed = None
    topology_out = None
    topology_only = False
    validate = False
    sample_size = 100
    deprecated_output = None

    positional = []
    i = 1
    while i < len(argv):
        arg = argv[i]
        if arg == "--constraints":
            i += 1
            if i < len(argv):
                constraints_path = argv[i]
        elif arg == "--seed":
            i += 1
            if i < len(argv):
                seed = int(argv[i])
        elif arg == "--topology-out":
            i += 1
            if i < len(argv):
                topology_out = argv[i]
        elif arg == "--topology-only":
            topology_only = True
        elif arg == "--validate":
            validate = True
        elif arg == "--sample-size":
            i += 1
            if i < len(argv):
                sample_size = int(argv[i])
        elif arg == "--max-cases":
            i += 1
        elif not arg.startswith("--"):
            positional.append(arg)
        i += 1

    if len(positional) >= 1:
        factors_path = positional[0]
    if len(positional) >= 2:
        deprecated_output = positional[1]

    return {
        "factors_path": factors_path,
        "constraints_path": constraints_path,
        "seed": seed,
        "topology_out": topology_out,
        "topology_only": topology_only,
        "validate": validate,
        "sample_size": sample_size,
        "deprecated_output": deprecated_output,
    }


def _run_validate(engine, sample_size, topology_out):
    print(f"\nValidating constraints (sample_size={sample_size})...")
    cases = engine.solve(max_cases=sample_size)

    if topology_out:
        engine.generate_topology_report(topology_out)
        print(f"\nTopology report saved to: {topology_out}")

    print_summary(cases)

    has_contract = bool(engine._solve_failures)
    if has_contract:
        print("\n[ERROR] 约束校验未通过，存在 solve 失败或契约违反，请修复约束模块后重试")
        sys.exit(1)
    else:
        print("\n[INFO] 约束校验通过，可进行用例生成（步骤 4 阶段B）")


def main():
    if len(sys.argv) < 2:
        print("Usage: python generate_factor_values.py <factors.yaml> --validate --constraints <constraints.py>")
        print("       python generate_factor_values.py <factors.yaml> --topology-only --topology-out <file>")
        sys.exit(1)

    args = _parse_args(sys.argv)

    if not args["factors_path"]:
        print("Error: factors YAML path required")
        sys.exit(1)
    if not Path(args["factors_path"]).exists():
        print(f"Error: file not found: {args['factors_path']}")
        sys.exit(1)
    if args["constraints_path"] and not Path(args["constraints_path"]).exists():
        print(f"Error: constraints file not found: {args['constraints_path']}")
        sys.exit(1)

    if not args["validate"] and not args["topology_only"]:
        if args["deprecated_output"]:
            print("[WARN] 全量求解 + CSV 模式已废弃，请使用 --validate 或 --topology-only", file=sys.stderr)
            print("[WARN] 忽略输出路径参数，切换为 --validate 模式", file=sys.stderr)
            args["validate"] = True
        else:
            print("Error: 请指定 --validate 或 --topology-only 模式")
            print("  --validate       校验模式：少量样本试探性求解，输出满足率报告")
            print("  --topology-only  仅生成拓扑可视化文件")
            sys.exit(1)

    from solver.engine import FactorValueEngine

    print("Loading factors and constraints...")
    print(f"  - Test factors: {args['factors_path']}")
    if args["constraints_path"]:
        print(f"  - Constraints: {args['constraints_path']}")

    engine = FactorValueEngine(
        max_expansion=128,
        max_total=100000,
        seed=args["seed"],
    )
    engine.load(args["factors_path"], args["constraints_path"])

    print(f"\nAnchors: {len(engine.anchors)}")
    print(f"Explicit constraints: {len(engine.constraints)}")
    print(f"Built-in rules: {len(engine.builtin_rules)}")

    if args["topology_only"]:
        topo_path = args["topology_out"] or args["factors_path"].replace(".yaml", "_topology.md")
        engine.generate_topology_report(topo_path)
        print(f"\nTopology report saved to: {topo_path}")
        return

    if args["validate"]:
        _run_validate(
            engine,
            sample_size=args["sample_size"],
            topology_out=args["topology_out"],
        )


if __name__ == "__main__":
    main()
