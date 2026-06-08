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
测试用例生成脚本（直接生成架构）
支持 L0（单因子覆盖 ≤200）、L1（两两组合 500~700）、L2（异常用例 ≤50）
"""

import argparse
import sys
import os
import re
import inspect
import itertools
import math
import numpy as np
from typing import Dict, List, Set, Tuple, Any, Optional, Union
from dataclasses import dataclass
import yaml
import random
from pathlib import Path
import pandas as pd
from ast import literal_eval

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils import (
    normalize_dtype,
    get_dtype_category,
    get_default_value_range,
    generate_random_shape,
)
from solver.engine import FactorValueEngine

ARRAY_TYPES = ('aclIntArray', 'aclFloatArray', 'aclBoolArray', 'aclScalarList')
ENUM_SCALAR_TYPES = ('bool', 'aclDataType', 'string')

ALL_DTYPES = {
    'float32', 'float16', 'int8', 'int32', 'uint8', 'int16', 'uint16',
    'uint32', 'int64', 'uint64', 'float64', 'bool', 'string',
    'complex64', 'complex128', 'bfloat16', 'int4', 'uint1',
    'complex32', 'hifloat8', 'float8_e5m2', 'float8_e4m3fn',
    'float8_e8m0', 'float6_e3m2', 'float6_e2m3', 'float4_e2m1',
    'float4_e1m2',
}

ALL_FORMATS = {'ND', 'NCHW', 'NHWC', 'NC1HWC0', 'FRACTAL_Z', 'FRACTAL_NZ'}

ACL_DTYPE_ENUM_MAP = {
    "float32": 0, "float16": 1, "int8": 2, "int32": 3, "uint8": 4,
    "int16": 5, "uint16": 6, "uint32": 7, "int64": 8, "uint64": 9,
    "float64": 10, "bool": 11, "string": 12, "complex64": 13,
    "complex128": 14, "bfloat16": 27, "int4": 29, "uint1": 30,
    "complex32": 32, "hifloat8": 33, "float8_e5m2": 35,
    "float8_e4m3fn": 36, "float8_e8m0": 37, "float6_e3m2": 38,
    "float6_e2m3": 39, "float4_e2m1": 40, "float4_e1m2": 41,
}


@dataclass
class CoverageTarget:
    locked: Dict[str, Any]
    category: str
    label: str
    scenario_id: str = None


def main():
    args = parse_arguments()
    levels = parse_levels(args.level)

    engine = None
    if any(l in ('L0', 'L1') for l in levels):
        engine = FactorValueEngine(max_expansion=128, max_total=100000, seed=args.seed)
        engine.load(args.test_factors, args.constraints)
    elif 'L2' in levels:
        engine = FactorValueEngine(max_expansion=128, max_total=100000, seed=args.seed)
        if args.constraints and os.path.exists(args.constraints):
            engine.load(args.test_factors, args.constraints)
        else:
            engine.load(args.test_factors)

    factors = load_yaml(args.test_factors)
    param_def = _build_param_def_from_factors(factors)
    aclnn_name = extract_aclnn_name(args)

    for level in levels:
        if args.verbose:
            print(f"[INFO] {'='*10} 开始生成 {level} 用例 {'='*10}")

        if level == 'L0':
            cases = generate_L0(engine, factors, param_def, args, args.verbose)
        elif level == 'L1':
            cases = generate_L1(engine, factors, param_def, args)
        else:
            cases = generate_L2(engine, factors, param_def, args.verbose)

        case_df = _convert_cases_to_ttk(cases, param_def, aclnn_name, level)

        if level != 'L2' and engine is not None:
            original_count = len(case_df)
            case_df = ttk_self_check_and_repair(
                case_df, engine, factors, param_def,
                aclnn_name, level, seed=args.seed, verbose=args.verbose,
            )
            if args.verbose and len(case_df) != original_count:
                print(f"[INFO] 用例自检修复完成，原始 {original_count} 条 → 最终 {len(case_df)} 条")

        if level != 'L2':
            dedup_cols = ['tensor_view_shapes', 'tensor_dtypes', 'tensor_formats', 'attributes']
            dedup_cols = [c for c in dedup_cols if c in case_df.columns]
            before_dedup = len(case_df)
            case_df = case_df.drop_duplicates(subset=dedup_cols, keep='first').reset_index(drop=True)
            if args.verbose and len(case_df) < before_dedup:
                print(f"[INFO] CSV级别去重：{before_dedup} 条 → {len(case_df)} 条（移除 {before_dedup - len(case_df)} 条值重复）")

            if level == 'L1' and engine is not None and len(case_df) < args.target_count:
                deficit = args.target_count - len(case_df)
                case_df = _replenish_l1(case_df, engine, factors, param_def,
                                        aclnn_name, level, deficit, args, dedup_cols)

        case_df['testcase_name'] = [
            f"{aclnn_name}_{level}_{i+1:03d}" for i in range(len(case_df))
        ]

        save_output(case_df, args.output_dir, aclnn_name, level, args.verbose)

        if args.verbose:
            print(f"[INFO] {'='*10} {level} 用例生成完成 {'='*10}\n")


def parse_arguments():
    parser = argparse.ArgumentParser(description='测试用例生成脚本（直接生成，支持L0/L1/L2）')
    parser.add_argument('test_factors', help='测试因子YAML文件')
    parser.add_argument('output_dir', help='输出目录')
    parser.add_argument('--constraints', help='约束模块 04_constraints.py')
    parser.add_argument('--scenarios', help='场景枚举文件 03_scenario_enumeration.md')
    parser.add_argument('--level', nargs='+', required=True,
                        help='用例级别: L0 L1 L2')
    parser.add_argument('--aclnn-name', help='算子名称')
    parser.add_argument('--target-count', type=int, default=500, help='L1目标数量(默认500)')
    parser.add_argument('--seed', type=int, help='随机数种子')
    parser.add_argument('--verbose', action='store_true')
    return parser.parse_args()


def parse_levels(level_arg):
    levels = []
    for item in level_arg:
        if ',' in item:
            levels.extend(l.strip() for l in item.split(','))
        else:
            levels.append(item.strip())
    levels = sorted(set(levels), key=lambda x: (0 if x == 'L0' else (1 if x == 'L1' else 2)))
    valid = {'L0', 'L1', 'L2'}
    invalid = set(levels) - valid
    if invalid:
        print(f"[ERROR] 无效级别: {invalid}")
        sys.exit(1)
    return levels


def load_yaml(path):
    with open(path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def extract_aclnn_name(args):
    if args.aclnn_name:
        return args.aclnn_name
    data = load_yaml(args.test_factors)
    if data.get('aclnn_name'):
        return data['aclnn_name']
    for part in Path(args.test_factors).parts:
        if part.startswith('aclnn'):
            return part
    return 'UnknownOperator'


def _build_param_def_from_factors(factors_data):
    aclnn_name = factors_data.get('aclnn_name', '')
    result = {'aclnn_name': aclnn_name}
    params_list = []
    for param_name, param_info in factors_data.items():
        if not isinstance(param_info, dict) or 'factors' not in param_info:
            continue
        factors = param_info.get('factors', {})
        p = {
            'name': param_name,
            'type': param_info.get('type', ''),
            'io_type': param_info.get('io_type', 'input'),
        }
        dtype_values = factors.get(f"{param_name}.dtype", [])
        has_value = f"{param_name}.value" in factors
        if dtype_values and has_value:
            p['dtype_with_values'] = [{'dtype': d, 'value': factors.get(f"{param_name}.value", [])} for d in dtype_values]
            p['is_enum'] = True
        elif dtype_values:
            p['dtype_with_ranges'] = [{'dtype': d} for d in dtype_values]
        format_values = factors.get(f"{param_name}.format", [])
        if format_values:
            p['format'] = format_values
        dim_values = factors.get(f"{param_name}.dimensions", [])
        if dim_values:
            p['dimensions'] = dim_values
        result[param_name] = p
        params_list.append(p)
    result['parameters'] = params_list
    return result


def save_output(case_df, output_dir, aclnn_name, level, verbose=False):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    templates = {
        'L0': f'{aclnn_name}_l0_functional.csv',
        'L1': f'{aclnn_name}_l1_functional.csv',
        'L2': f'{aclnn_name}_l2_exception.csv',
    }
    filename = templates.get(level, f'{aclnn_name}_{level}_test_cases.csv')
    path = output_dir / filename
    case_df.to_csv(path, index=False)
    if verbose:
        print(f"[INFO] 保存用例: {path} ({len(case_df)}条)")


def _convert_cases_to_ttk(cases, param_def, aclnn_name, level):
    rows = []
    for case in cases:
        row = {k: v for k, v in case.items() if not k.startswith('_')}
        rows.append(row)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return convert_to_ttk_format(df, param_def, aclnn_name, level)


# ==================== 离散因子判定 ====================

def _is_discrete_factor(factor_name, values, param_type=None):
    if '.shape' in factor_name or '.value_range' in factor_name:
        return False
    if factor_name.endswith('.value'):
        if not _is_enum_value(values, param_type):
            return False
    if not isinstance(values, list) or len(values) <= 1:
        return False
    return True


def _is_enum_value(values, param_type=None):
    if param_type in ENUM_SCALAR_TYPES:
        return True
    if isinstance(values, list) and values:
        if isinstance(values[0], (bool, str)):
            return True
    return False


# ==================== 覆盖目标枚举器 ====================

def enumerate_factor_value_targets(factors, engine=None):
    solved_factors = set(engine.constraints.keys()) if engine else set()
    targets = []
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict) or 'factors' not in param_info:
            continue
        param_type = param_info.get('type', '')
        for factor_name, values in param_info['factors'].items():
            if factor_name in solved_factors:
                continue
            if not _is_discrete_factor(factor_name, values, param_type):
                continue
            for v in values:
                targets.append(CoverageTarget(
                    locked={factor_name: v},
                    category='factor_value',
                    label=f'{factor_name}={v}',
                ))
    return targets


def enumerate_infnan_targets(factors, engine=None):
    solved_factors = set(engine.constraints.keys()) if engine else set()
    targets = []
    infnan_ranges = [['inf', 'inf'], ['-inf', '-inf'], ['nan', 'nan']]
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict) or param_info.get('io_type') != 'input':
            continue
        dtype_key = f"{param_name}.dtype"
        if dtype_key in solved_factors:
            continue
        vr_key = f"{param_name}.value_range"
        if dtype_key not in param_info.get('factors', {}):
            continue
        float_dtypes = [d for d in param_info['factors'][dtype_key]
                        if get_dtype_category(d) == 'float']
        if not float_dtypes:
            continue
        first_float = float_dtypes[0]
        for rng in infnan_ranges:
            targets.append(CoverageTarget(
                locked={dtype_key: first_float, vr_key: rng},
                category='infnan',
                label=f'{param_name} dtype={first_float} range={rng}',
            ))
    return targets


def enumerate_boundary_targets(factors, engine):
    targets = []
    anchor_shapes = _identify_anchor_shape_factors(factors, engine)
    for param_name, dimensions_list in anchor_shapes.items():
        for d in dimensions_list:
            targets.append(CoverageTarget(
                locked={f'{param_name}.shape': [1] * d, f'{param_name}.dimensions': d},
                category='boundary',
                label=f'{param_name}.shape=[1]*{d}',
            ))
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict):
            continue
        ptype = param_info.get('type', '')
        if ptype in ARRAY_TYPES:
            targets.append(CoverageTarget(
                locked={f'{param_name}.value': []},
                category='boundary',
                label=f'{param_name}.value=[]',
            ))
    return targets


def enumerate_pairwise_targets(factors, engine=None):
    solved_factors = set(engine.constraints.keys()) if engine else set()
    targets = []
    discrete_factors = {}
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict) or 'factors' not in param_info:
            continue
        param_type = param_info.get('type', '')
        for factor_name, values in param_info['factors'].items():
            if factor_name in solved_factors:
                continue
            if _is_discrete_factor(factor_name, values, param_type) and len(values) > 1:
                discrete_factors[factor_name] = values
    factor_names = sorted(discrete_factors.keys())
    for i in range(len(factor_names)):
        for j in range(i + 1, len(factor_names)):
            f1, f2 = factor_names[i], factor_names[j]
            for v1 in discrete_factors[f1]:
                for v2 in discrete_factors[f2]:
                    targets.append(CoverageTarget(
                        locked={f1: v1, f2: v2},
                        category='pairwise',
                        label=f'{f1}={v1} x {f2}={v2}',
                    ))
    return targets


def enumerate_length_boundary_targets(factors):
    targets = []
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict):
            continue
        if param_info.get('type') not in ARRAY_TYPES:
            continue
        if param_info.get('io_type') != 'input':
            continue
        lr_key = f"{param_name}.length_ranges"
        lr_values = param_info.get('factors', {}).get(lr_key, [])
        if not isinstance(lr_values, list) or not lr_values:
            continue
        if isinstance(lr_values[0], list):
            lo, hi = int(lr_values[0][0]), int(lr_values[0][1])
        else:
            lo, hi = int(lr_values[0]), int(lr_values[1])
        targets.append(CoverageTarget(
            locked={f'{param_name}.length': 0},
            category='boundary', label=f'{param_name}.length=0',
        ))
        if hi > 0:
            targets.append(CoverageTarget(
                locked={f'{param_name}.length': hi},
                category='boundary', label=f'{param_name}.length={hi}',
            ))
    return targets


def enumerate_datarange_targets(factors, engine=None):
    targets = []
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict):
            continue
        if param_info.get('io_type') != 'input':
            continue
        dtype_key = f"{param_name}.dtype"
        vr_key = f"{param_name}.value_range"
        if dtype_key not in param_info.get('factors', {}):
            continue
        if engine and (vr_key in engine.constraints or vr_key in engine.builtin_rules):
            continue
        for dtype in param_info['factors'][dtype_key]:
            ranges = get_default_value_range(dtype)
            for rng in ranges:
                targets.append(CoverageTarget(
                    locked={dtype_key: dtype, vr_key: rng},
                    category='infnan' if _is_infnan_range(rng) else 'factor_value',
                    label=f'{param_name} dtype={dtype} range={rng}',
                ))
    return targets


def enumerate_scenario_pairwise_targets(factors, scenarios_file, engine=None):
    if not scenarios_file or not os.path.exists(scenarios_file):
        return []
    scenario_ids = _parse_scenario_ids(scenarios_file)
    if not scenario_ids:
        return []
    solved_factors = set(engine.constraints.keys()) if engine else set()
    discrete_factors = {}
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict) or 'factors' not in param_info:
            continue
        param_type = param_info.get('type', '')
        for factor_name, values in param_info['factors'].items():
            if factor_name in solved_factors:
                continue
            if _is_discrete_factor(factor_name, values, param_type) and len(values) > 1:
                discrete_factors[factor_name] = values
    targets = []
    key_factors = sorted(discrete_factors.keys())[:5]
    for sid in sorted(scenario_ids):
        for fn in key_factors:
            for v in discrete_factors[fn]:
                targets.append(CoverageTarget(
                    locked={fn: v}, category='pairwise',
                    label=f'scenario {sid} x {fn}={v}', scenario_id=sid,
                ))
    return targets


def _identify_anchor_shape_factors(factors, engine):
    anchors = {}
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict):
            continue
        if param_info.get('type') not in ('aclTensor', 'aclTensorList'):
            continue
        if param_info.get('io_type') != 'input':
            continue
        shape_key = f"{param_name}.shape"
        dim_key = f"{param_name}.dimensions"
        if shape_key in engine.constraints:
            continue
        dim_values = param_info.get('factors', {}).get(dim_key, [])
        if dim_values:
            anchors[param_name] = dim_values
    return anchors


def _is_infnan_range(rng):
    if isinstance(rng, (list, tuple)):
        s = str(rng).lower()
        return 'inf' in s or 'nan' in s
    return False


def _is_valid_value(value):
    if value is None:
        return False
    if isinstance(value, str) and value == '':
        return False
    if isinstance(value, float) and math.isnan(value):
        return True
    try:
        if not pd.notna(value):
            return False
    except (ValueError, TypeError):
        pass
    return True


# ==================== L0 生成 ====================

def generate_L0(engine, factors, param_def, args, verbose=False):
    cases = []
    seen = set()

    targets = []
    targets.extend(enumerate_factor_value_targets(factors, engine))
    targets.extend(enumerate_infnan_targets(factors, engine))
    targets.extend(_enumerate_l0_exist_targets(factors))
    targets.extend(_enumerate_l0_dimension_targets(factors))
    targets.extend(_enumerate_l0_format_cross_targets(factors))

    if verbose:
        print(f"[INFO] L0 覆盖目标: {len(targets)} 个")

    for target in targets:
        case = engine.solve_one(target.locked)
        if case is None:
            if verbose:
                print(f"[WARN] L0 未求解: {target.label}")
            continue
        key = _case_key(case)
        if key in seen:
            continue
        seen.add(key)
        case['_function'] = _determine_function(target, case)
        case['_category'] = target.category
        cases.append(case)

    scenarios_file = getattr(args, 'scenarios', None) or getattr(args, 'scenarios_file', None)
    if scenarios_file:
        cases = _verify_and_pad_scenarios(engine, cases, scenarios_file, factors, seen, verbose)

    if verbose:
        print(f"[INFO] L0 生成: {len(cases)} 条用例")

    return cases[:200]


def _enumerate_l0_exist_targets(factors):
    targets = []
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict):
            continue
        exist_key = f"{param_name}.exist"
        if exist_key not in param_info.get('factors', {}):
            continue
        exist_values = param_info['factors'][exist_key]
        if exist_values == [True]:
            continue
        targets.append(CoverageTarget(locked={exist_key: True}, category='factor_value', label=f'{param_name} exist=True'))
        targets.append(CoverageTarget(locked={exist_key: False}, category='factor_value', label=f'{param_name} exist=False'))
    return targets


def _enumerate_l0_dimension_targets(factors):
    targets = []
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict):
            continue
        if param_info.get('type') not in ('aclTensor', 'aclTensorList'):
            continue
        if param_info.get('io_type') != 'input':
            continue
        dim_key = f"{param_name}.dimensions"
        dim_values = param_info.get('factors', {}).get(dim_key, [])
        if isinstance(dim_values, list) and dim_values:
            dim_min, dim_max = min(dim_values), max(dim_values)
            targets.append(CoverageTarget(locked={dim_key: dim_min}, category='factor_value', label=f'{param_name} dim={dim_min}'))
            if dim_max != dim_min:
                targets.append(CoverageTarget(locked={dim_key: dim_max}, category='factor_value', label=f'{param_name} dim={dim_max}'))
    return targets


def _enumerate_l0_format_cross_targets(factors):
    targets = []
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict):
            continue
        if param_info.get('type') not in ('aclTensor', 'aclTensorList'):
            continue
        if param_info.get('io_type') != 'input':
            continue
        fmt_key = f"{param_name}.format"
        fmt_values = param_info.get('factors', {}).get(fmt_key, [])
        if isinstance(fmt_values, list) and len(fmt_values) > 1:
            for fv in fmt_values:
                targets.append(CoverageTarget(locked={fmt_key: fv}, category='factor_value', label=f'{param_name} format={fv}'))
    return targets


def _verify_and_pad_scenarios(engine, cases, scenario_file, factors, seen, verbose):
    scenario_ids = _parse_scenario_ids(scenario_file)
    if not scenario_ids:
        return cases
    covered = set()
    for case in cases:
        for k, v in case.items():
            if k.startswith('_tag_') and v is not None:
                for sid in scenario_ids:
                    if sid in str(v):
                        covered.add(sid)
    uncovered = scenario_ids - covered
    if not uncovered:
        if verbose:
            print(f"[INFO] L0 场景覆盖: 全部 {len(scenario_ids)} 个已覆盖")
        return cases
    if verbose:
        print(f"[WARN] L0 未覆盖场景: {sorted(uncovered)}")
    for sid in uncovered:
        targeted = _build_targeted_partial_for_scenario(sid, factors)
        if targeted:
            for _ in range(10):
                case = engine.solve_one(targeted)
                if case and _case_covers_scenario(case, sid):
                    key = _case_key(case)
                    if key not in seen:
                        seen.add(key)
                        case['_function'] = 'fuzz'
                        case['_category'] = 'scenario'
                        cases.append(case)
                        break
        if not _case_covers_any(cases, sid):
            for _ in range(20):
                case = engine.solve_one({})
                if case and _case_covers_scenario(case, sid):
                    key = _case_key(case)
                    if key not in seen:
                        seen.add(key)
                        case['_function'] = 'fuzz'
                        case['_category'] = 'scenario'
                        cases.append(case)
                        break
    return cases


def _build_targeted_partial_for_scenario(scenario_id, factors):
    partial = {}
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict):
            continue
        if param_info.get('type') not in ('aclTensor', 'aclTensorList'):
            continue
        if param_info.get('io_type') != 'input':
            continue
        dim_key = f"{param_name}.dimensions"
        dim_values = param_info.get('factors', {}).get(dim_key, [])
        if isinstance(dim_values, list) and len(dim_values) > 1:
            partial[dim_key] = random.choice(dim_values)
    return partial if partial else None


def _case_covers_scenario(case, sid):
    for k, v in case.items():
        if k.startswith('_tag_') and v is not None and sid in str(v):
            return True
    return False


def _case_covers_any(cases, sid):
    return any(_case_covers_scenario(c, sid) for c in cases)


def _parse_scenario_ids(scenario_file):
    ids = set()
    if not os.path.exists(scenario_file):
        return ids
    with open(scenario_file, 'r') as f:
        for line in f:
            for m in re.finditer(r'(C\d+-S\d+)', line):
                ids.add(m.group(1))
    return ids


_STATIC_ANCHOR_RE = re.compile(r'\.value_range_(?:int|uint|float|bfloat|bool|string)')

def _case_key(case):
    return tuple(sorted(
        (k, str(v)) for k, v in case.items()
        if not k.startswith('_') and not _STATIC_ANCHOR_RE.search(k)
    ))


# ==================== L1 生成 ====================

def generate_L1(engine, factors, param_def, args):
    cases = []
    seen = set()

    pw = enumerate_pairwise_targets(factors, engine)
    bd = enumerate_boundary_targets(factors, engine)
    lb = enumerate_length_boundary_targets(factors)
    dr = enumerate_datarange_targets(factors, engine)
    scenarios_file = getattr(args, 'scenarios', None)
    sp = enumerate_scenario_pairwise_targets(factors, scenarios_file, engine)

    all_targets = pw + bd + lb + dr + sp

    if args.verbose:
        print(f"[INFO] L1 目标: {len(all_targets)} (pw={len(pw)} bd={len(bd)} lb={len(lb)} dr={len(dr)} sp={len(sp)})")

    for target in all_targets:
        case = engine.solve_one(target.locked)
        if case is None:
            continue
        key = _case_key(case)
        if key in seen:
            continue
        seen.add(key)
        case['_function'] = _determine_function(target, case)
        case['_category'] = target.category
        cases.append(case)

    tc = args.target_count
    if len(cases) < tc:
        cases = _pad_with_random_cases(engine, cases, tc - len(cases), seen, args.seed)
    if len(cases) > tc:
        cases = cases[:tc]

    if args.verbose:
        print(f"[INFO] L1 生成: {len(cases)} 条")

    return cases


def _pad_with_random_cases(engine, existing, count, seen, seed):
    padded = list(existing)

    shape_factors = []
    for sf, ri in engine.builtin_rules.items():
        if ri.get('rule') == 'IMPL-SHAPE':
            dim_key = ri['sources'][0]
            shape_factors.append((sf, dim_key))

    key_anchors = {}
    for fn in engine.anchors:
        if _STATIC_ANCHOR_RE.search(fn):
            continue
        domain = engine.get_factor_domain(fn)
        if domain and len(domain) > 1:
            key_anchors[fn] = domain

    anchor_names = sorted(key_anchors.keys())
    anchor_domains = [key_anchors[n] for n in anchor_names]
    anchor_combos = list(itertools.product(*anchor_domains)) if anchor_domains else [()]

    shapes_per_combo = max(1, (count + len(anchor_combos) - 1) // len(anchor_combos))
    base_seed = (seed or 0) + 100000

    for combo_idx, combo_values in enumerate(anchor_combos):
        if len(padded) >= len(existing) + count:
            break

        anchor_partial = dict(zip(anchor_names, combo_values))

        for shape_idx in range(shapes_per_combo + 5):
            if len(padded) >= len(existing) + count:
                break

            partial = dict(anchor_partial)

            for sf, dim_key in shape_factors:
                dim_domain = engine.get_factor_domain(dim_key)
                dims = 1
                if dim_domain:
                    d = dim_domain[shape_idx % len(dim_domain)]
                    dims = int(d) if isinstance(d, int) else 1
                partial[dim_key] = dims
                partial[sf] = generate_random_shape(dims, seed=base_seed + combo_idx * 1000 + shape_idx)

            case = engine.solve_one(partial)
            if case is not None:
                key = _case_key(case)
                if key not in seen:
                    seen.add(key)
                    case['_function'] = 'fuzz'
                    case['_category'] = 'random'
                    padded.append(case)

    return padded


def _replenish_l1(case_df, engine, factors, param_def, aclnn_name, level,
                  deficit, args, dedup_cols):
    max_rounds = 3
    for round_idx in range(max_rounds):
        if len(case_df) >= args.target_count:
            break
        need = args.target_count - len(case_df)
        extra_raw = _pad_with_random_cases(engine, [], need, set(),
                                           (args.seed or 0) + round_idx * 10000)
        if not extra_raw:
            break
        extra_df = _convert_cases_to_ttk(extra_raw, param_def, aclnn_name, level)
        extra_df, invalid_count, _ = validate_ttk_cases(extra_df)
        if len(extra_df) == 0:
            continue
        case_df = pd.concat([case_df, extra_df], ignore_index=True)
        case_df = case_df.drop_duplicates(subset=dedup_cols, keep='first').reset_index(drop=True)
        if args.verbose:
            print(f"[INFO] L1 补充 round {round_idx+1}: +{len(extra_df)} 条"
                  f"（{invalid_count} 条无效），去重后共 {len(case_df)} 条")
    return case_df


# ==================== L2 生成 ====================

def generate_L2(engine, factors, param_def, verbose=False):
    cases = []
    cases.extend(_generate_out_of_domain_cases(factors))
    cases.extend(_generate_constraint_violation_cases(factors, engine))
    cases.extend(_generate_supplementary_exception_cases(factors))
    cases = _deduplicate(cases)
    cases = cases[:50]
    for case in cases:
        case['_function'] = 'exception'
        case['_category'] = 'exception'
    if verbose:
        print(f"[INFO] L2 生成: {len(cases)} 条异常用例")
    return cases


def _generate_out_of_domain_cases(factors):
    cases = []
    for param_name, param_info in factors.items():
        if not isinstance(param_info, dict) or 'factors' not in param_info:
            continue
        fs = param_info['factors']
        dtype_key = f"{param_name}.dtype"
        if dtype_key in fs:
            valid = set(fs[dtype_key])
            for inv in list(ALL_DTYPES - valid)[:2]:
                case = _build_exception_base(factors)
                case[dtype_key] = inv
                case['_expected_error'] = 'ACL_ERROR_DTYPES_NOT_MATCH'
                case['_exception_type'] = 'unsupported_dtype'
                cases.append(case)
        dim_key = f"{param_name}.dimensions"
        if dim_key in fs:
            case = _build_exception_base(factors)
            case[dim_key] = 9
            case['_expected_error'] = 'ACL_ERROR_INVALID_DIMENSION'
            case['_exception_type'] = 'dimension_overflow'
            cases.append(case)
        fmt_key = f"{param_name}.format"
        if fmt_key in fs:
            valid = set(fs[fmt_key])
            invalid = list(ALL_FORMATS - valid)
            if invalid:
                case = _build_exception_base(factors)
                case[fmt_key] = invalid[0]
                case['_expected_error'] = 'ACL_ERROR_FORMAT_NOT_SUPPORT'
                case['_exception_type'] = 'unsupported_format'
                cases.append(case)
    return cases


def _generate_constraint_violation_cases(factors, engine):
    cases = []
    input_tensors = []
    output_tensors = []
    for pn, pi in factors.items():
        if not isinstance(pi, dict):
            continue
        if pi.get('type') in ('aclTensor', 'aclTensorList'):
            if pi.get('io_type') == 'input':
                input_tensors.append(pn)
            elif pi.get('io_type') == 'output':
                output_tensors.append(pn)

    dtype_rel = _analyze_dtype_relations(engine)

    if len(input_tensors) >= 2:
        for i in range(len(input_tensors)):
            for j in range(i + 1, len(input_tensors)):
                if dtype_rel.get((input_tensors[i], input_tensors[j])) == 'equal':
                    _add_dtype_mismatch_case(cases, factors, input_tensors[i], input_tensors[j], 'dtype_mismatch')

    if input_tensors and output_tensors:
        for in_t in input_tensors[:2]:
            for out_t in output_tensors[:2]:
                rel = dtype_rel.get((in_t, out_t), 'independent')
                if rel == 'equal':
                    _add_io_dtype_mismatch_case(cases, factors, in_t, out_t)
                elif rel == 'convertible':
                    _add_unconvertible_dtype_case(cases, factors, engine, in_t, out_t)

    for pn, pi in factors.items():
        if not isinstance(pi, dict):
            continue
        if pi.get('type') == 'aclTensor' and pi.get('io_type') == 'output':
            dk = f"{pn}.dimensions"
            dims = pi.get('factors', {}).get(dk, [2])
            for d in dims[:2]:
                case = _build_exception_base(factors)
                case[f"{pn}.shape"] = [999] * d
                case[f"{pn}.dimensions"] = d
                case['_expected_error'] = 'ACL_ERROR_SHAPE_NOT_MATCH'
                case['_exception_type'] = 'output_shape_mismatch'
                cases.append(case)
        if pi.get('type') == 'aclIntArray':
            case = _build_exception_base(factors)
            case[f"{pn}.value"] = [0, 0]
            case['_expected_error'] = 'ACL_ERROR_INVALID_PARAM'
            case['_exception_type'] = 'array_duplicate_elements'
            cases.append(case)
    return cases


def _analyze_dtype_relations(engine):
    relations = {}
    if engine is None or not hasattr(engine, 'constraints'):
        return relations
    for target, func_info in engine.constraints.items():
        if not target.endswith('.dtype'):
            continue
        sources = func_info['sources']
        func = func_info['function']
        target_param = target.rsplit('.dtype', 1)[0]
        for source in sources:
            if not source.endswith('.dtype') and source != 'dtype.value':
                continue
            source_param = source.rsplit('.dtype', 1)[0] if source.endswith('.dtype') else 'dtype'
            rel = _classify_dtype_relation(func)
            if rel != 'independent':
                relations[(source_param, target_param)] = rel
                relations[(target_param, source_param)] = rel
    return relations


def _classify_dtype_relation(func):
    try:
        source_code = inspect.getsource(func)
    except (OSError, TypeError):
        return 'independent'
    if 'get_convertible_source_dtypes' in source_code or 'Candidates' in source_code:
        return 'convertible'
    for line in source_code.split('\n'):
        stripped = line.strip()
        if stripped.startswith('return ') and 'Candidates' not in stripped:
            ret = stripped.replace('return ', '').strip()
            if ret and not ret.startswith(('SKIP', 'NOT_APPLICABLE', 'None')):
                return 'equal'
    return 'independent'


def _add_dtype_mismatch_case(cases, factors, pa, pb, exc_type):
    dka, dkb = f"{pa}.dtype", f"{pb}.dtype"
    da = factors[pa].get('factors', {}).get(dka, [])
    db = factors[pb].get('factors', {}).get(dkb, [])
    if da and db:
        diff = set(da) - set(db)
        if diff:
            case = _build_exception_base(factors)
            case[dka] = list(diff)[0]
            case[dkb] = db[0]
            case['_expected_error'] = 'ACL_ERROR_DTYPES_NOT_MATCH'
            case['_exception_type'] = exc_type
            cases.append(case)


def _add_io_dtype_mismatch_case(cases, factors, in_p, out_p):
    idk, odk = f"{in_p}.dtype", f"{out_p}.dtype"
    idt = factors[in_p].get('factors', {}).get(idk, [])
    odt = factors[out_p].get('factors', {}).get(odk, [])
    if idt and odt:
        mismatch = list(set(idt) - set(odt))
        if mismatch:
            case = _build_exception_base(factors)
            case[idk] = mismatch[0]
            case[odk] = odt[0]
            case['_expected_error'] = 'ACL_ERROR_DTYPES_NOT_MATCH'
            case['_exception_type'] = 'io_dtype_mismatch'
            cases.append(case)


def _add_unconvertible_dtype_case(cases, factors, engine, in_p, out_p):
    idk, odk = f"{in_p}.dtype", f"{out_p}.dtype"
    idt = factors[in_p].get('factors', {}).get(idk, [])
    odt = factors[out_p].get('factors', {}).get(odk, [])
    if not idt or not odt:
        return
    constraint = engine.constraints.get(odk)
    if constraint is None:
        return
    func = constraint['function']
    convertible = set()
    for dt in idt:
        try:
            result = func(dt)
            if isinstance(result, list):
                for r in result:
                    convertible.add((dt, r))
            elif isinstance(result, str):
                convertible.add((dt, result))
        except Exception:
            pass
    for idt_v in idt:
        for odt_v in odt:
            if (idt_v, odt_v) not in convertible and idt_v != odt_v:
                case = _build_exception_base(factors)
                case[idk] = idt_v
                case[odk] = odt_v
                case['_expected_error'] = 'ACL_ERROR_DTYPES_NOT_MATCH'
                case['_exception_type'] = 'io_dtype_mismatch'
                cases.append(case)
                return


def _generate_supplementary_exception_cases(factors):
    cases = []
    for pn, pi in factors.items():
        if not isinstance(pi, dict):
            continue
        if pi.get('type') == 'aclTensor' and pi.get('io_type') == 'input':
            case = _build_exception_base(factors)
            case[f"{pn}.shape"] = [0]
            case['_expected_error'] = 'ACL_ERROR_INVALID_SHAPE'
            case['_exception_type'] = 'empty_tensor'
            cases.append(case)
            break

    for pn, pi in factors.items():
        if not isinstance(pi, dict):
            continue
        if pi.get('type') in ('aclIntArray',):
            vk = f"{pn}.value"
            if vk in pi.get('factors', {}):
                case = _build_exception_base(factors)
                case[vk] = [999]
                case['_expected_error'] = 'ACL_ERROR_INVALID_PARAM'
                case['_exception_type'] = 'dim_out_of_range'
                cases.append(case)

    for pn, pi in factors.items():
        if not isinstance(pi, dict):
            continue
        ek = f"{pn}.exist"
        ev = pi.get('factors', {}).get(ek, [])
        if ev == [True]:
            case = _build_exception_base(factors)
            case[ek] = False
            case['_expected_error'] = 'ACL_ERROR_INVALID_PARAM'
            case['_exception_type'] = 'required_param_missing'
            cases.append(case)
            break

    array_params = [pn for pn, pi in factors.items()
                    if isinstance(pi, dict) and pi.get('type') in ARRAY_TYPES and pi.get('io_type') == 'input']
    if len(array_params) >= 2:
        case = _build_exception_base(factors)
        case[f"{array_params[0]}.length"] = 2
        case[f"{array_params[1]}.length"] = 5
        case['_expected_error'] = 'ACL_ERROR_INVALID_PARAM'
        case['_exception_type'] = 'array_length_mismatch'
        cases.append(case)

    format_dim_map = {'NCHW': 4, 'NHWC': 4, 'NC1HWC0': 5}
    for pn, pi in factors.items():
        if not isinstance(pi, dict):
            continue
        if pi.get('type') not in ('aclTensor', 'aclTensorList'):
            continue
        if pi.get('io_type') != 'input':
            continue
        fk = f"{pn}.format"
        dk = f"{pn}.dimensions"
        fv = pi.get('factors', {}).get(fk, [])
        dv = pi.get('factors', {}).get(dk, [])
        for fmt in fv:
            if fmt in format_dim_map:
                req_dim = format_dim_map[fmt]
                if isinstance(dv, list):
                    mismatch = [d for d in dv if d != req_dim]
                    if mismatch:
                        case = _build_exception_base(factors)
                        case[fk] = fmt
                        case[dk] = mismatch[0]
                        case['_expected_error'] = 'ACL_ERROR_FORMAT_NOT_SUPPORT'
                        case['_exception_type'] = 'dtype_format_incompatible'
                        cases.append(case)
                break
    return cases


def _build_exception_base(factors):
    base = {}
    for pn, pi in factors.items():
        if not isinstance(pi, dict) or 'factors' not in pi:
            continue
        for fn, vals in pi['factors'].items():
            if isinstance(vals, list) and vals:
                base[fn] = vals[0]
    return base


def _deduplicate(cases):
    seen = set()
    unique = []
    for case in cases:
        key = tuple(sorted((k, str(v)) for k, v in case.items() if not k.startswith('_')))
        if key not in seen:
            seen.add(key)
            unique.append(case)
    return unique


# ==================== function 判定 ====================

def _determine_function(target, case):
    if target.category == 'exception':
        return 'exception'
    if target.category == 'boundary':
        return 'boundary'
    if target.category == 'infnan' or _has_infnan_in_case(case):
        return 'INFNAN'
    if _is_broadcast_case(case):
        return 'broadcast'
    return 'fuzz'


def _is_broadcast_case(case):
    shapes = {}
    for k, v in case.items():
        if not k.endswith('.shape') or v is None:
            continue
        if k.endswith('.shape_list'):
            continue
        pn = k.rsplit('.shape', 1)[0]
        ek = f"{pn}.exist"
        if ek in case and case[ek] is False:
            continue
        if isinstance(v, list):
            shapes[pn] = v
    vals = list(shapes.values())
    if len(vals) < 2:
        return False
    return not all(s == vals[0] for s in vals)


def _has_infnan_in_case(case):
    for k, v in case.items():
        if 'value_range' in k:
            s = str(v).lower()
            if 'inf' in s or 'nan' in s:
                return True
    return False



# ==================== TTK 格式转换（保留原有逻辑）====================

def _is_safe_na(val):
    if isinstance(val, (list, tuple, dict)):
        return False
    try:
        result = pd.isna(val)
        return bool(result) if not isinstance(result, (list, tuple, np.ndarray)) else False
    except (ValueError, TypeError):
        return False


def _parse_tensor_length(row, param_name):
    length_raw = row.get(f"{param_name}.length", 1)
    try:
        return int(float(str(length_raw))) if pd.notna(length_raw) else 1
    except (ValueError, TypeError):
        return 1


def _resolve_format(fmt_raw):
    if isinstance(fmt_raw, list):
        return random.choice(fmt_raw) if fmt_raw else fmt_raw
    return fmt_raw


def _is_attr_param(io_type, param_type):
    if io_type not in ['input', 'output']:
        return True
    if io_type == 'input' and param_type not in ['aclTensor', 'aclTensorList']:
        return True
    return False


def _process_attributes(row, param_def):
    _skip_keys = {'aclnn_name', 'parameters'}
    attrs = {}
    attr_idx = 0
    for param_name, param_info in param_def.items():
        if param_name in _skip_keys:
            continue
        param_type = param_info.get('type', '')
        io_type = param_info.get('io_type', '')
        if not _is_attr_param(io_type, param_type):
            continue
        exist_col = f"{param_name}.exist"
        if exist_col in row.index and row[exist_col] == False:
            continue
        attr_prefix = '' if attr_idx == 0 else f'.{attr_idx}'
        attrs[f'attr_name{attr_prefix}'] = param_name
        attrs[f'attr_type{attr_prefix}'] = get_attr_type(param_type)
        attrs[f'attr_dtype{attr_prefix}'] = get_attr_dtype(
            param_type, row.get(f"{param_name}.dtype", '')
        )
        attrs[f'attr_value{attr_prefix}'] = format_attr_value(
            row.get(f"{param_name}.value", '')
        )
        attr_idx += 1
    return attrs


def parse_list_value(value):
    """解析列表值"""
    if isinstance(value, str):
        try:
            return literal_eval(value)
        except (ValueError, SyntaxError):
            return value
    return value


def _pick_single_range(value_range):
    if not value_range:
        return [-2, 2]
    if isinstance(value_range, (list, tuple)) and len(value_range) > 0:
        if isinstance(value_range[0], (list, tuple)):
            return random.choice(value_range)
    return value_range


def parse_format_value(fmt_raw):
    if isinstance(fmt_raw, list):
        return fmt_raw
    if not isinstance(fmt_raw, str):
        return [str(fmt_raw)]
    try:
        parsed = literal_eval(fmt_raw)
        if isinstance(parsed, list):
            if parsed and all(isinstance(item, str) for item in parsed):
                return parsed
            if parsed and all(isinstance(item, list) for item in parsed):
                return parsed
            return [fmt_raw]
        return [fmt_raw]
    except (ValueError, SyntaxError):
        return [fmt_raw]


def expand_for_tensorlist(values, length):
    """将值列表扩展为指定长度（用于TensorList的format/range/dtype等字段）
    
    对于字符串元素（如format）：['ND'] -> ['ND', 'ND', ...]
    对于非字符串元素（如range/dtype）：[[min, max]] -> [[min, max], [min, max], ...]
    """
    if isinstance(values, list) and len(values) == 1 and isinstance(values[0], str):
        return values * length
    elif isinstance(values, list) and len(values) == 1 and isinstance(values[0], list):
        return [values[0] for _ in range(length)]
    elif isinstance(values, list):
        if len(values) >= length:
            return values[:length]
        else:
            return values * (length // len(values)) + values[:length % len(values)]
    else:
        return [values] * length


def expand_format_for_tensorlist(fmt, length):
    return expand_for_tensorlist(fmt, length)


def format_list(items):
    formatted = []
    for item in items:
        if isinstance(item, (list, tuple)):
            formatted.append(str(list(item)))
        else:
            formatted.append(str(item))
    return f'[{",".join(formatted)}]'


def format_quoted_list(items):
    if not items:
        return "[]"
    formatted = []
    for item in items:
        if isinstance(item, list):
            formatted.append(format_quoted_list(item))
        else:
            formatted.append(f"'{item}'")
    return f"[{','.join(formatted)}]"


def convert_dtype_format(dtype_str):
    """将数据类型从 float32/float16/bfloat16/float64 转换为 fp32/fp16/bf16/fp64"""
    dtype_mapping = {
        'float32': 'fp32',
        'float16': 'fp16',
        'bfloat16': 'bf16',
        'float64': 'fp64'
    }
    return dtype_mapping.get(dtype_str, dtype_str)


def get_attr_type(param_type):
    """获取属性类型"""
    type_mapping = {
        'aclScalar': 'scalar',
        'aclScalarList': 'scalar_list',
        'aclIntArray': 'int_array',
        'aclFloatArray': 'float_array',
        'aclBoolArray': 'bool_array',
        'aclDataType': 'acl_data_type',
        'int4_t': 'buildins',
        'int8_t': 'buildins',
        'int16_t': 'buildins',
        'int32_t': 'buildins',
        'int64_t': 'buildins',
        'uint1_t': 'buildins',
        'uint8_t': 'buildins',
        'uint16_t': 'buildins',
        'uint32_t': 'buildins',
        'uint64_t': 'buildins',
        'float': 'buildins',
        'double': 'buildins',
        'float16': 'buildins',
        'bfloat16': 'buildins',
        'float32': 'buildins',
        'bool': 'buildins',
        'char': 'buildins',
        'string': 'buildins',
    }
    return type_mapping.get(param_type, 'buildins')


def get_attr_dtype(param_type, dtype_value):
    """获取属性dtype"""
    type_dtype_map = {
        'int4_t': 'int4', 'int8_t': 'int8', 'int16_t': 'int16',
        'int32_t': 'int32', 'int64_t': 'int64', 'uint1_t': 'uint1',
        'uint8_t': 'uint8', 'uint16_t': 'uint16', 'uint32_t': 'uint32',
        'uint64_t': 'uint64', 'bool': 'bool', 'float': 'fp32',
        'float16': 'fp16', 'bfloat16': 'bf16', 'float32': 'fp32',
        'double': 'double', 'char': 'int8', 'string': 'string',
    }
    if param_type in ('aclIntArray', 'aclFloatArray', 'aclBoolArray', 'aclScalarList'):
        return 'list'
    if param_type == 'aclScalar':
        dtype = dtype_value if dtype_value else 'float32'
    elif param_type in type_dtype_map:
        dtype = type_dtype_map[param_type]
    else:
        dtype = param_type
    return convert_dtype_format(dtype)


def format_attr_value(value):
    """格式化属性值"""
    if pd.isna(value):
        return ''
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (list, tuple)):
        return str(list(value))
    return str(value)


def convert_to_ttk_format(df, param_def, aclnn_name, case_level):
    """
    转换为TTK用例CSV格式
    
    Args:
        df: 因子值 DataFrame
        param_def: 参数定义（由 _build_param_def_from_factors 构建）
        aclnn_name: 算子名称
        case_level: 用例级别（L0/L1）
    
    Returns:
        DataFrame: TTK格式的用例表
    """
    cases = []
    
    _skip_keys = {'aclnn_name', 'parameters'}
    param_names = [k for k in param_def.keys() if k not in _skip_keys]
    
    for idx, row in df.iterrows():
        case = {
            'testcase_name': f"{aclnn_name}_{case_level}_{idx+1:03d}",
            'api_name': aclnn_name,
            'tensor_view_shapes': '',
            'tensor_dtypes': '',
            'tensor_formats': '',
            'scalar_dtypes': '',
            'attributes': '',
            'output_tensor_indexes': '',
            'precision_tolerances': '',
            'absolute_precision': '',
            'input_data_ranges': '',
            'scalar_data_ranges': '',
        }
        
        input_shapes = []
        input_dtypes = []
        input_formats = []
        input_ranges = []
        output_shapes = []
        output_dtypes = []
        output_formats = []
        output_indexes = []
        scalar_dtypes_list = []
        scalar_ranges_list = []
        attrs_dict = {}
        
        for param_name, param_info in param_def.items():
            if param_name in _skip_keys or not isinstance(param_info, dict):
                continue
            io_type = param_info.get('io_type', 'input')
            param_type = param_info.get('type', '')
            exist_col = f"{param_name}.exist"
            is_absent = (exist_col in row.index and row[exist_col] == False)
            
            if param_type == 'aclTensor' and io_type == 'input':
                if is_absent:
                    input_shapes.append(None)
                    dtype = row.get(f"{param_name}.dtype", 'float32')
                    if pd.isna(dtype):
                        dtype = 'float32'
                    dtype = normalize_dtype(dtype) or dtype
                    value_range_raw = row.get(f"{param_name}.value_range", '[]')
                    if _is_safe_na(value_range_raw):
                        value_range = [[0, 1]]
                    else:
                        value_range = parse_list_value(value_range_raw)
                        if not isinstance(value_range, list):
                            value_range = [[0, 1]]
                    fmt = row.get(f"{param_name}.format", 'ND')
                    if pd.isna(fmt):
                        fmt = 'ND'
                    input_dtypes.append(dtype)
                    input_formats.append(fmt)
                    input_ranges.append(_pick_single_range(value_range))
                else:
                    shape = parse_list_value(row.get(f"{param_name}.shape", '[]'))
                    dtype = row.get(f"{param_name}.dtype", 'float32')
                    dtype = normalize_dtype(dtype) or dtype
                    value_range = parse_list_value(row.get(f"{param_name}.value_range", '[]'))
                    fmt = row.get(f"{param_name}.format", 'ND')
                    input_shapes.append(shape)
                    input_dtypes.append(dtype)
                    input_formats.append(fmt)
                    input_ranges.append(_pick_single_range(value_range))
            
            elif param_type == 'aclTensorList' and io_type == 'input':
                if is_absent:
                    input_shapes.append(None)
                    dtype = row.get(f"{param_name}.dtype", 'float32')
                    if pd.isna(dtype):
                        dtype = 'float32'
                    dtype = normalize_dtype(dtype) or dtype
                    value_range_raw = row.get(f"{param_name}.value_range", '[]')
                    if _is_safe_na(value_range_raw):
                        value_range = [[0, 1]]
                    else:
                        value_range = parse_list_value(value_range_raw)
                        if not isinstance(value_range, list):
                            value_range = [[0, 1]]
                    fmt = row.get(f"{param_name}.format", 'ND')
                    if pd.isna(fmt):
                        fmt = 'ND'
                    input_dtypes.append((dtype,))
                    input_formats.append((fmt,))
                    input_ranges.append((_pick_single_range(value_range),))
                else:
                    shape_list = parse_list_value(row.get(f"{param_name}.shape_list", '[]'))
                    dtype = row.get(f"{param_name}.dtype", 'float32')
                    dtype = normalize_dtype(dtype) or dtype
                    value_range = parse_list_value(row.get(f"{param_name}.value_range", '[]'))
                    fmt = row.get(f"{param_name}.format", 'ND')
                    
                    input_shapes.append(shape_list)
                    length = len(shape_list)
                    dtype_list = [dtype] * length
                    format_list = [fmt] * length
                    input_dtypes.append(tuple(dtype_list))
                    input_formats.append(tuple(format_list))
                    range_list = [_pick_single_range(value_range) for _ in range(length)]
                    input_ranges.append(tuple(range_list))
            
            elif param_type == 'aclTensor' and io_type == 'output':
                if is_absent:
                    output_shapes.append(None)
                    dtype = row.get(f"{param_name}.dtype", 'float32')
                    if pd.isna(dtype):
                        dtype = 'float32'
                    dtype = normalize_dtype(dtype) or dtype
                    fmt = row.get(f"{param_name}.format", 'ND')
                    if pd.isna(fmt):
                        fmt = 'ND'
                    output_dtypes.append(dtype)
                    output_formats.append(fmt)
                    output_indexes.append(param_names.index(param_name))
                else:
                    shape = parse_list_value(row.get(f"{param_name}.shape", '[]'))
                    dtype = row.get(f"{param_name}.dtype", 'float32')
                    dtype = normalize_dtype(dtype) or dtype
                    fmt = row.get(f"{param_name}.format", 'ND')
                    output_shapes.append(shape)
                    output_dtypes.append(dtype)
                    output_formats.append(fmt)
                    output_indexes.append(param_names.index(param_name))
            
            elif param_type == 'aclTensorList' and io_type == 'output':
                if is_absent:
                    output_shapes.append(None)
                    dtype = row.get(f"{param_name}.dtype", 'float32')
                    if pd.isna(dtype):
                        dtype = 'float32'
                    dtype = normalize_dtype(dtype) or dtype
                    fmt = row.get(f"{param_name}.format", 'ND')
                    if pd.isna(fmt):
                        fmt = 'ND'
                    output_dtypes.append((dtype,))
                    output_formats.append((fmt,))
                    output_indexes.append(param_names.index(param_name))
                else:
                    shape_list = parse_list_value(row.get(f"{param_name}.shape_list", '[]'))
                    dtype = row.get(f"{param_name}.dtype", 'float32')
                    dtype = normalize_dtype(dtype) or dtype
                    fmt = row.get(f"{param_name}.format", 'ND')
                    output_shapes.append(shape_list)
                    length = len(shape_list)
                    dtype_list = [dtype] * length
                    format_list = [fmt] * length
                    output_dtypes.append(tuple(dtype_list))
                    output_formats.append(tuple(format_list))
                    output_indexes.append(param_names.index(param_name))
            
            elif param_type == 'aclScalar':
                dtype = row.get(f"{param_name}.dtype", 'float')
                if is_absent:
                    scalar_dtypes_list.append(None)
                else:
                    scalar_dtypes_list.append(dtype)
                    value = row.get(f"{param_name}.value", '')
                    if _is_valid_value(value):
                        attrs_dict[param_name] = format_ttk_attr_value(value, param_type)
            
            elif param_type in ['aclIntArray', 'aclFloatArray', 'aclBoolArray', 'aclScalarList']:
                if not is_absent:
                    value = row.get(f"{param_name}.value", '')
                    if _is_valid_value(value):
                        attrs_dict[param_name] = format_ttk_attr_value(value, param_type)
            
            elif param_type in ['int4_t', 'int8_t', 'int16_t', 'int32_t', 'int64_t',
                                'uint1_t', 'uint8_t', 'uint16_t', 'uint32_t', 'uint64_t',
                                'float', 'double', 'float16', 'bfloat16', 'float32', 'bool', 'char', 'string']:
                if not is_absent:
                    value = row.get(f"{param_name}.value", '')
                    if _is_valid_value(value):
                        attrs_dict[param_name] = format_ttk_attr_value(value, param_type)
            
            elif param_type == 'aclDataType':
                if not is_absent:
                    value = row.get(f"{param_name}.value", '')
                    if _is_valid_value(value):
                        normalized = normalize_dtype(str(value))
                        if normalized and normalized in ACL_DTYPE_ENUM_MAP:
                            attrs_dict[param_name] = ACL_DTYPE_ENUM_MAP[normalized]
                        else:
                            attrs_dict[param_name] = format_ttk_attr_value(value, param_type)
        
        all_tensor_shapes = input_shapes + output_shapes
        all_tensor_dtypes = input_dtypes + output_dtypes
        all_tensor_formats = input_formats + output_formats
        case['tensor_view_shapes'] = format_ttk_tuple(all_tensor_shapes)
        case['tensor_dtypes'] = format_ttk_tuple_str(all_tensor_dtypes)
        case['tensor_formats'] = format_ttk_tuple_str(all_tensor_formats)
        
        if scalar_dtypes_list:
            case['scalar_dtypes'] = format_ttk_tuple_str(scalar_dtypes_list)
        
        if attrs_dict:
            case['attributes'] = format_ttk_dict(attrs_dict)
        
        if output_indexes:
            num_input_tensors = len(input_dtypes)
            output_positions = [num_input_tensors + i for i in range(len(output_indexes))]
            case['output_tensor_indexes'] = format_ttk_tuple(output_positions)
        
        if input_ranges:
            case['input_data_ranges'] = format_ttk_tuple(input_ranges)
        
        if scalar_ranges_list:
            case['scalar_data_ranges'] = format_ttk_tuple(scalar_ranges_list)
        
        cases.append(case)
    
    columns = [
        'testcase_name', 'api_name', 'tensor_view_shapes', 'tensor_dtypes',
        'tensor_formats',
        'scalar_dtypes', 'attributes', 'output_tensor_indexes',
        'precision_tolerances', 'absolute_precision', 'input_data_ranges',
        'scalar_data_ranges'
    ]
    
    return pd.DataFrame(cases)[columns]


# ==================== TTK 用例自检与修复 ====================

def _preprocess_ranges_for_eval(s):
    s = s.replace('float("inf")', '999.0')
    s = s.replace('float("-inf")', '-999.0')
    s = s.replace('float("nan")', '0.0')
    return s


def validate_ttk_cases(df, verbose=False):
    valid_mask = pd.Series([True] * len(df), index=df.index)
    detail_counts = {}

    checks = {
        'tensor_view_shapes': ['nan'],
        'tensor_dtypes': ['nan', 'None'],
        'tensor_formats': ['nan', 'None'],
    }

    for col, forbidden in checks.items():
        if col not in df.columns:
            continue
        for token in forbidden:
            if token == 'nan':
                match_str = "'nan'"
            else:
                match_str = token
            invalid = df[col].astype(str).str.contains(re.escape(match_str), regex=True, na=False)
            count = invalid.sum()
            if count > 0:
                detail_counts[f"{col}含{token}"] = int(count)
                valid_mask = valid_mask & ~invalid

    # 长度一致性校验: shapes/dtypes/formats 逐组对齐, data_ranges 与输入 shapes 对齐
    required_cols = ['tensor_view_shapes', 'tensor_dtypes', 'tensor_formats']
    if all(c in df.columns for c in required_cols):
        for row_idx, row in df.iterrows():
            if not valid_mask.loc[row_idx]:
                continue
            try:
                shapes_groups = literal_eval(str(row['tensor_view_shapes']))
                dtypes_groups = literal_eval(str(row['tensor_dtypes']))
                formats_groups = literal_eval(str(row['tensor_formats']))
            except Exception:
                detail_counts['tensor字段解析失败'] = detail_counts.get('tensor字段解析失败', 0) + 1
                valid_mask[row_idx] = False
                continue

            if not (isinstance(shapes_groups, tuple) and isinstance(dtypes_groups, tuple)
                    and isinstance(formats_groups, tuple)):
                detail_counts['tensor字段非tuple'] = detail_counts.get('tensor字段非tuple', 0) + 1
                valid_mask[row_idx] = False
                continue

            if not (len(shapes_groups) == len(dtypes_groups) == len(formats_groups)):
                detail_counts['tensor组数不一致'] = detail_counts.get('tensor组数不一致', 0) + 1
                valid_mask[row_idx] = False
                continue

            mismatch = False
            for gi in range(len(shapes_groups)):
                d = dtypes_groups[gi]
                s = shapes_groups[gi]
                if isinstance(d, str) or s is None:
                    continue
                s_len = len(s)
                d_len = len(d)
                f = formats_groups[gi]
                f_len = len(f) if isinstance(f, (list, tuple)) else 1
                if not (s_len == d_len == f_len):
                    detail_counts[f'组{gi}长度不一致(shape={s_len},dtype={d_len},fmt={f_len})'] = \
                        detail_counts.get(f'组{gi}长度不一致(shape={s_len},dtype={d_len},fmt={f_len})', 0) + 1
                    mismatch = True
            if mismatch:
                valid_mask[row_idx] = False
                continue

            output_idx_str = str(row.get('output_tensor_indexes', ''))
            num_input = 0
            if output_idx_str and output_idx_str not in ('', 'nan', 'None', '()'):
                try:
                    output_indices = literal_eval(output_idx_str)
                    num_input = min(output_indices) if output_indices else len(shapes_groups)
                except Exception:
                    num_input = len(shapes_groups)
            else:
                num_input = len(shapes_groups)

            ranges_str = str(row.get('input_data_ranges', ''))
            if ranges_str and ranges_str not in ('', 'nan', 'None', '()'):
                try:
                    ranges_groups = literal_eval(_preprocess_ranges_for_eval(ranges_str))
                except Exception:
                    detail_counts['input_data_ranges解析失败'] = detail_counts.get('input_data_ranges解析失败', 0) + 1
                    valid_mask[row_idx] = False
                    continue
                if len(ranges_groups) != num_input:
                    detail_counts[f'data_ranges组数({len(ranges_groups)})!=输入组数({num_input})'] = \
                        detail_counts.get(f'data_ranges组数({len(ranges_groups)})!=输入组数({num_input})', 0) + 1
                    valid_mask[row_idx] = False
                    continue
                range_mismatch = False
                for gi in range(num_input):
                    r = ranges_groups[gi]
                    s = shapes_groups[gi]
                    if not isinstance(r, (list, tuple)) or isinstance(r, str) or s is None:
                        continue
                    d = dtypes_groups[gi] if gi < len(dtypes_groups) else None
                    if isinstance(d, str):
                        continue
                    r_len = len(r)
                    s_len = len(s)
                    if r_len != s_len:
                        detail_counts[f'输入组{gi}data_ranges长度({r_len})!=shapes长度({s_len})'] = \
                            detail_counts.get(f'输入组{gi}data_ranges长度({r_len})!=shapes长度({s_len})', 0) + 1
                        range_mismatch = True
                if range_mismatch:
                    valid_mask[row_idx] = False

    valid_df = df[valid_mask].reset_index(drop=True)
    invalid_count = int((~valid_mask).sum())
    details = ', '.join(f'{k}:{v}' for k, v in detail_counts.items()) if detail_counts else ''

    if verbose and invalid_count > 0:
        print(f"[WARN] 自检发现 {invalid_count} 条无效用例，详情: {details}")

    return valid_df, invalid_count, details


def repair_invalid_cases(engine, factors, param_def, aclnn_name, level,
                         dropped_count, base_seed, verbose=False):
    if dropped_count <= 0 or engine is None:
        return pd.DataFrame()

    key_anchors = {}
    for fn in engine.anchors:
        if _STATIC_ANCHOR_RE.search(fn):
            continue
        domain = engine.get_factor_domain(fn)
        if domain and len(domain) > 1:
            key_anchors[fn] = domain

    repaired = []
    for i in range(dropped_count * 3):
        if len(repaired) >= dropped_count:
            break
        seed = base_seed + i + 1
        random.seed(seed)
        partial = {}
        for fn, domain in key_anchors.items():
            partial[fn] = random.choice(domain)
        try:
            case = engine.solve_one(partial)
        except Exception:
            continue
        if case is None:
            continue
        case['_function'] = 'repair'
        case['_category'] = 'repair'
        repaired.append(case)

    if not repaired:
        return pd.DataFrame()

    repaired_df = _convert_cases_to_ttk(repaired, param_def, aclnn_name, level)
    repaired_df, invalid_count, _ = validate_ttk_cases(repaired_df, verbose=False)
    if verbose and invalid_count > 0:
        print(f"[WARN] 修复用例中 {invalid_count} 条仍不合法，已丢弃")

    if len(repaired_df) > 1:
        feature_cols = ['tensor_view_shapes', 'tensor_dtypes', 'tensor_formats', 'attributes']
        if all(c in repaired_df.columns for c in feature_cols):
            features = repaired_df[feature_cols].astype(str).agg('|'.join, axis=1)
            if features.nunique() == 1:
                if verbose:
                    print(f"[WARN] 修复用例多样性不足：{len(repaired_df)}条修复用例的tensor字段完全相同")
                return pd.DataFrame()

    return repaired_df


def ttk_self_check_and_repair(case_df, engine, factors, param_def,
                               aclnn_name, level, seed=None, verbose=False):
    max_rounds = 3
    for round_idx in range(max_rounds):
        valid_df, invalid_count, details = validate_ttk_cases(case_df, verbose)

        if invalid_count == 0:
            if verbose:
                print(f"[INFO] 用例自检通过，无需修复 (round {round_idx + 1})")
            return valid_df

        if verbose:
            print(f"[WARN] 自检发现 {invalid_count} 条无效用例，"
                  f"详情: {details} (round {round_idx + 1}/{max_rounds})")

        base_seed = (seed or 0) + round_idx * 1000
        repaired_df = repair_invalid_cases(
            engine, factors, param_def, aclnn_name, level,
            invalid_count, base_seed, verbose=verbose,
        )

        if len(repaired_df) > 0:
            case_df = pd.concat([valid_df, repaired_df], ignore_index=True)
        else:
            case_df = valid_df
    else:
        case_df, final_invalid, _ = validate_ttk_cases(case_df, verbose=False)
        if verbose:
            print(f"[WARN] 自检修复达上限，保留 {len(case_df)} 条合法用例")

    return case_df


def _format_number(x):
    if isinstance(x, float):
        if x == float('inf'):
            return 'float("inf")'
        elif x == float('-inf'):
            return 'float("-inf")'
        elif x != x:
            return 'float("nan")'
    elif isinstance(x, str):
        if x == 'inf':
            return 'float("inf")'
        elif x == '-inf':
            return 'float("-inf")'
        elif x == 'nan':
            return 'float("nan")'
    return str(x)


def format_ttk_tuple(items):
    """格式化TTK元组格式（递归，支持 None、嵌套子元组、特殊浮点值）"""
    if not items:
        return "()"
    formatted = []
    for item in items:
        if item is None:
            formatted.append("None")
        elif isinstance(item, (list, tuple)):
            formatted.append(format_ttk_tuple(item))
        else:
            formatted.append(_format_number(item))
    return f"({','.join(formatted)},)"


def format_ttk_tuple_str(items):
    """格式化字符串元组（支持嵌套子元组、None占位）"""
    if not items:
        return ""
    formatted = []
    for item in items:
        if item is None:
            formatted.append("None")
        elif isinstance(item, (list, tuple)):
            inner = ",".join(f"'{x}'" for x in item)
            formatted.append(f"({inner},)")
        else:
            formatted.append(f"'{item}'")
    return f"({','.join(formatted)},)"


def _python_literal_value(v):
    if v is None:
        return 'None'
    if isinstance(v, bool):
        return 'True' if v else 'False'
    if isinstance(v, (int,)):
        return str(v)
    if isinstance(v, float):
        if v == float('inf'):
            return 'inf'
        elif v == float('-inf'):
            return '-inf'
        elif v != v:
            return 'nan'
        return str(v)
    if isinstance(v, str):
        return f'"{v}"'
    if isinstance(v, (list, tuple)):
        items = ",".join(_python_literal_value(x) for x in v)
        return f"[{items}]"
    if isinstance(v, dict):
        items = ",".join(f'{_python_literal_value(k)}:{_python_literal_value(val)}' for k, val in v.items())
        return "{" + items + "}"
    if isinstance(v, complex):
        return f"({v.real}+{v.imag}j)"
    if isinstance(v, np.ndarray):
        return _python_literal_value(v.tolist())
    return str(v)


def format_ttk_dict(d):
    """格式化字典为 Python 字面量字符串（保留 True/False/float("inf") 等）"""
    if not d:
        return ""
    items = ",".join(f'"{k}":{_python_literal_value(v)}' for k, v in d.items())
    return "{" + items + "}"


def format_ttk_attr_value(value, param_type):
    """格式化TTK属性值"""
    if isinstance(value, (list, tuple, np.ndarray)):
        if len(value) == 0:
            return ''
        return list(value) if not isinstance(value, list) else value
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return value
    try:
        if pd.isna(value):
            return ''
    except (ValueError, TypeError):
        pass
    if isinstance(value, bool):
        return value
    try:
        parsed = literal_eval(str(value))
        if isinstance(parsed, (list, tuple)):
            return list(parsed)
        return parsed
    except (ValueError, SyntaxError):
        return str(value) 

if __name__ == '__main__':
    main()
