#!/usr/bin/env python3
"""通用隐式约束生成脚本（组合覆盖模式 Step 2.1）

从 s1_参数定义.yaml 中提取通用结构化规则，生成 s2_约束定义.yaml（基础版）。

通用规则：
1. Tensor input 的 shape 依赖 dimensions
2. Tensor input 的 value_range 依赖 dtype
3. 非 enum Scalar/Attribute 的 value 依赖 value_range
"""

import sys
import json
import yaml
import argparse
from pathlib import Path
from collections import OrderedDict

VALID_TYPES = {'Tensor', 'Scalar', 'Attribute'}


def load_yaml(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def extract_factors(param_def, warnings):
    factors = OrderedDict()
    params = param_def.get('parameters', [])
    for idx, param in enumerate(params):
        if not isinstance(param, dict):
            warnings.append(f'parameters[{idx}] 不是 dict，已跳过')
            continue

        name = param.get('name', '')
        ptype = param.get('type', '')
        io_type = param.get('io_type', '')

        if not name:
            warnings.append(f'parameters[{idx}] 缺少 name 字段，已跳过')
            continue

        if ptype not in VALID_TYPES:
            warnings.append(f"参数 '{name}' 的 type='{ptype}' 不在已知类型 {sorted(VALID_TYPES)} 中，已跳过")
            continue

        if ptype == 'Tensor':
            if f'{name}.dtype' not in factors:
                factors[f'{name}.dtype'] = {'type': 'dtype', 'param': name, 'io_type': io_type}
            if f'{name}.shape' not in factors:
                factors[f'{name}.shape'] = {'type': 'shape', 'param': name, 'io_type': io_type}
            if f'{name}.format' not in factors:
                factors[f'{name}.format'] = {'type': 'format', 'param': name, 'io_type': io_type}
            if f'{name}.exist' not in factors:
                factors[f'{name}.exist'] = {'type': 'exist', 'param': name, 'io_type': io_type}
            if f'{name}.dimensions' not in factors:
                factors[f'{name}.dimensions'] = {'type': 'dimensions', 'param': name, 'io_type': io_type}
            if f'{name}.value_range' not in factors and io_type == 'input':
                factors[f'{name}.value_range'] = {'type': 'value_range', 'param': name, 'io_type': io_type}

            if io_type == 'input':
                if not param.get('dimensions'):
                    warnings.append(f"Tensor input '{name}' 缺少 dimensions 字段，IMPLICIT-SHAPE-{name} 不会生成")
                if not param.get('dtype_with_ranges'):
                    warnings.append(f"Tensor input '{name}' 缺少 dtype_with_ranges 字段，IMPLICIT-RANGE-{name} 不会生成")

        elif ptype == 'Scalar' or ptype == 'Attribute':
            if f'{name}.dtype' not in factors:
                factors[f'{name}.dtype'] = {'type': 'dtype', 'param': name, 'io_type': io_type}
            if f'{name}.exist' not in factors:
                factors[f'{name}.exist'] = {'type': 'exist', 'param': name, 'io_type': io_type}
            is_enum = param.get('is_enum', False)
            if is_enum:
                if f'{name}.value' not in factors:
                    factors[f'{name}.value'] = {'type': 'value', 'param': name, 'io_type': io_type}
            else:
                if f'{name}.value_range' not in factors:
                    factors[f'{name}.value_range'] = {'type': 'value_range', 'param': name, 'io_type': io_type}
                if f'{name}.value' not in factors:
                    factors[f'{name}.value'] = {'type': 'value', 'param': name, 'io_type': io_type}

    return factors


def generate_implicit_constraints(param_def, warnings):
    constraints = []
    params = param_def.get('parameters', [])

    for param in params:
        if not isinstance(param, dict):
            continue
        name = param.get('name', '')
        ptype = param.get('type', '')
        io_type = param.get('io_type', '')

        if ptype == 'Tensor' and io_type == 'input':
            dims = param.get('dimensions')
            if dims and isinstance(dims, list):
                constraints.append(OrderedDict([
                    ('id', f'IMPLICIT-SHAPE-{name}'),
                    ('type', 'calculate'),
                    ('sources', [f'{name}.dimensions']),
                    ('target', f'{name}.shape'),
                    ('expression', 'derive_shape_from_dimensions(sources[0])'),
                    ('description', f'根据dimensions生成{name}.shape'),
                    ('implicit', True),
                ]))

            dtype_with_ranges = param.get('dtype_with_ranges')
            if dtype_with_ranges:
                constraints.append(OrderedDict([
                    ('id', f'IMPLICIT-RANGE-{name}'),
                    ('type', 'calculate'),
                    ('sources', [f'{name}.dtype']),
                    ('target', f'{name}.value_range'),
                    ('expression', 'derive_value_range_from_dtype(sources[0])'),
                    ('description', f'根据dtype选择{name}.value_range'),
                    ('implicit', True),
                ]))

        elif ptype == 'Scalar' or ptype == 'Attribute':
            is_enum = param.get('is_enum', False)
            if not is_enum:
                dtype_with_values = param.get('dtype_with_values')
                if dtype_with_values and isinstance(dtype_with_values, list):
                    all_random = all(
                        isinstance(entry, dict) and entry.get('sampling') == 'random'
                        for entry in dtype_with_values
                    )
                    if all_random:
                        pass
                    else:
                        has_value_range = any(
                            entry.get('value_range') for entry in dtype_with_values
                            if isinstance(entry, dict)
                        )
                        if has_value_range:
                            constraints.append(OrderedDict([
                                ('id', f'IMPLICIT-VALUE-{name}'),
                                ('type', 'calculate'),
                                ('sources', [f'{name}.value_range']),
                                ('target', f'{name}.value'),
                                ('expression', 'derive_value_from_range(sources[0])'),
                                ('description', f'根据value_range生成{name}.value'),
                                ('implicit', True),
                            ]))
                        else:
                            warnings.append(f"非枚举参数 '{name}' (type={ptype}) 的 dtype_with_values 中无 value_range 条目，IMPLICIT-VALUE-{name} 不会生成")

    return constraints


def self_check(factors, constraints, params, warnings):
    param_map = {}
    for p in params:
        if isinstance(p, dict) and p.get('name'):
            param_map[p['name']] = p

    constraint_targets = {c['target'] for c in constraints if isinstance(c, dict)}
    constraint_ids = {c['id'] for c in constraints if isinstance(c, dict)}
    all_factor_names = set(factors.keys())

    input_tensor_params = [
        name for name, p in param_map.items()
        if p.get('type') == 'Tensor' and p.get('io_type') == 'input'
    ]
    non_enum_scalar_attr = [
        name for name, p in param_map.items()
        if p.get('type') in ('Scalar', 'Attribute') and not p.get('is_enum', False)
    ]

    print('\n--- 自检摘要 ---')
    print(f'参数总数: {len(param_map)}')
    print(f'  Tensor input: {len(input_tensor_params)}')
    print(f'  非枚举 Scalar/Attribute: {len(non_enum_scalar_attr)}')
    print(f'因子总数: {len(factors)}')
    print(f'隐式约束: {len(constraints)} (全部 implicit=true)')
    print()

    print('按参数列出因子:')
    for pname in sorted(param_map.keys()):
        p_factors = sorted(k for k in all_factor_names if factors[k].get('param') == pname)
        print(f'  {pname} ({param_map[pname].get("type")}): {p_factors}')

    print()

    missing = []
    for name in input_tensor_params:
        p = param_map[name]
        if p.get('dimensions') and f'IMPLICIT-SHAPE-{name}' not in constraint_ids:
            missing.append(f'IMPLICIT-SHAPE-{name}')
        if p.get('dtype_with_ranges') and f'IMPLICIT-RANGE-{name}' not in constraint_ids:
            missing.append(f'IMPLICIT-RANGE-{name}')

    for name in non_enum_scalar_attr:
        p = param_map[name]
        dtype_with_values = p.get('dtype_with_values', [])
        all_random = all(
            isinstance(entry, dict) and entry.get('sampling') == 'random'
            for entry in dtype_with_values
        ) if dtype_with_values else False
        if all_random:
            continue
        if f'IMPLICIT-VALUE-{name}' not in constraint_ids:
            missing.append(f'IMPLICIT-VALUE-{name}')

    if missing:
        warnings.append(f'自检发现 {len(missing)} 个隐式约束缺失: {missing}')
    else:
        print('自检通过: 所有应生成的隐式约束均已生成。')


def build_output(operator_name, factors, constraints):
    output = OrderedDict()
    output['metadata'] = OrderedDict([
        ('operator', operator_name),
        ('version', '1.0'),
        ('description', f'{operator_name} 约束定义（含隐式约束）'),
    ])
    output['factors'] = OrderedDict(factors)
    output['constraints'] = [dict(c) for c in constraints]
    return output


def main():
    parser = argparse.ArgumentParser(
        description='从参数定义生成隐式约束（组合覆盖模式 Step 2.1）')
    parser.add_argument('param_def_file', help='参数定义 YAML 文件（s1_参数定义.yaml）')
    parser.add_argument('output_file', help='输出约束定义 YAML 文件（s2_约束定义.yaml）')
    parser.add_argument('--verbose', '-v', action='store_true', help='详细输出模式')

    args = parser.parse_args()

    param_def_path = Path(args.param_def_file)
    output_path = Path(args.output_file)

    if not param_def_path.exists():
        print(f'错误: 参数定义文件不存在: {param_def_path}')
        sys.exit(1)

    param_def = load_yaml(param_def_path)
    params = param_def.get('parameters', [])
    operator_name = param_def_path.parent.name

    warnings = []

    factors = extract_factors(param_def, warnings)
    constraints = generate_implicit_constraints(param_def, warnings)

    output = build_output(operator_name, factors, constraints)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    plain = json.loads(json.dumps(output))
    with open(output_path, 'w', encoding='utf-8') as f:
        yaml.dump(plain, f, allow_unicode=True, default_flow_style=False, sort_keys=False)

    print(f'生成 {len(factors)} 个因子节点')
    print(f'生成 {len(constraints)} 个隐式约束')
    if args.verbose:
        for c in constraints:
            print(f'  - {c["id"]}: {c["sources"]} -> {c["target"]}')
    print(f'输出: {output_path}')

    self_check(factors, constraints, params, warnings)

    if warnings:
        print(f'\n发现 {len(warnings)} 个警告:')
        for w in warnings:
            print(f'  [WARN] {w}')
        sys.exit(1)
    else:
        print('\n完成，无警告。')


if __name__ == '__main__':
    main()
