#!/usr/bin/env python3
"""约束定义 YAML 校验脚本（组合覆盖模式 Step 2.4）

校验内容：
1. YAML 结构正确性
2. 因子引用合法性
3. 约束 ID 唯一性
4. 隐式约束完整性（IMPLICIT-SHAPE/IMPLICIT-RANGE/IMPLICIT-VALUE）
5. 输出因子覆盖完整性
6. dimensions 传递性（C-SHAPE-* → C-DIM-* 配对检查）
"""

import sys
import re
import yaml
from pathlib import Path


def load_yaml(filepath):
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except yaml.YAMLError as e:
        print(f'[FAIL] YAML 解析错误: {e}')
        return None
    except FileNotFoundError:
        print(f'[FAIL] 文件不存在: {filepath}')
        return None


def validate(data):
    errors = []
    warnings = []

    if not isinstance(data, dict):
        errors.append('根节点必须是 dict')
        return errors, warnings

    for node in ['metadata', 'factors', 'constraints']:
        if node not in data:
            errors.append(f"缺少 '{node}' 节点")

    if errors:
        return errors, warnings

    metadata = data.get('metadata', {})
    if not isinstance(metadata, dict):
        errors.append('metadata 必须是 dict')
    else:
        for field in ['operator', 'version']:
            if field not in metadata:
                errors.append(f"metadata 缺少 '{field}'")

    factors = data.get('factors', {})
    if not isinstance(factors, dict):
        errors.append('factors 必须是 dict')
        factors = {}

    constraints = data.get('constraints', [])
    if not isinstance(constraints, list):
        errors.append('constraints 必须是 list')
        constraints = []

    for i, factor in enumerate(factors.items()):
        key, value = factor
        prefix = f'factors.{key}'
        if not isinstance(value, dict):
            errors.append(f'{prefix}: 条目必须是 dict')
            continue
        for field in ['type', 'param', 'io_type']:
            if field not in value:
                errors.append(f'{prefix}: 缺少必填字段 \'{field}\'')

    constraint_ids = set()
    for i, constraint in enumerate(constraints):
        prefix = f'constraints[{i}]'
        if not isinstance(constraint, dict):
            errors.append(f'{prefix}: 条目必须是 dict')
            continue

        cid = constraint.get('id', '')
        if not cid:
            errors.append(f'{prefix}: 缺少 \'id\'')
        elif cid in constraint_ids:
            errors.append(f'{prefix}: id \'{cid}\' 重复')
        else:
            constraint_ids.add(cid)

        implicit = constraint.get('implicit')
        if implicit is not None and not isinstance(implicit, bool):
            errors.append(f'{prefix}: implicit 必须是 bool')

        for field in ['type', 'sources', 'target']:
            if field not in constraint:
                errors.append(f'{prefix}: 缺少必填字段 \'{field}\'')

        sources = constraint.get('sources', [])
        if not isinstance(sources, list) or len(sources) == 0:
            errors.append(f'{prefix}: sources 不能为空')

        target = constraint.get('target', '')
        all_refs = list(sources) + [target] if isinstance(sources, list) else [target]
        for ref in all_refs:
            if ref and ref not in factors:
                errors.append(f'{prefix}: 因子 \'{ref}\' 未在 factors 中定义')

    output_factors = {k for k, v in factors.items() if v.get('io_type') == 'output'}
    covered_targets = {c.get('target', '') for c in constraints if isinstance(c, dict)}
    uncovered = output_factors - covered_targets
    for f in sorted(uncovered):
        ftype = factors.get(f, {}).get('type', '')
        if ftype in ('exist', 'format', 'dimensions'):
            continue
        warnings.append(f'输出因子 \'{f}\' 未被任何约束覆盖（若其值由 s1 静态定义则可忽略）')

    _check_implicit_completeness(factors, constraints, errors, warnings)
    _check_dimensions_transitivity(factors, constraints, errors, warnings)

    return errors, warnings


def _check_implicit_completeness(factors, constraints, errors, warnings):
    implicit_ids = {
        c['id'] for c in constraints
        if isinstance(c, dict) and c.get('implicit')
    }
    if not implicit_ids:
        return

    params_in_factors = {}
    for fname, finfo in factors.items():
        if not isinstance(finfo, dict):
            continue
        pname = finfo.get('param', '')
        ptype_group = params_in_factors.setdefault(pname, {})
        ftype = finfo.get('type', '')
        io_type = finfo.get('io_type', '')
        ptype_group.setdefault('all_factors', []).append(fname)
        ptype_group.setdefault('io_type', io_type)
        if f'{pname}.dimensions' in factors:
            ptype_group['has_dimensions'] = True
        if f'{pname}.value_range' in factors:
            ptype_group['has_value_range'] = True

    for pname, group in params_in_factors.items():
        io_type = group.get('io_type', '')
        if io_type != 'input':
            continue

        all_ftypes = {factors.get(f'{pname}.{ftype}', {}).get('type', '') for ftype in ['dtype', 'shape', 'dimensions', 'value_range', 'value']}

        is_tensor = 'shape' in all_ftypes and group.get('has_dimensions') is True
        is_scalar_or_attr = 'value' in all_ftypes and 'shape' not in all_ftypes

        if is_tensor:
            if group.get('has_dimensions') and f'IMPLICIT-SHAPE-{pname}' not in implicit_ids:
                errors.append(f'隐式约束完整性: Tensor input \'{pname}\' 有 dimensions 因子但缺少 IMPLICIT-SHAPE-{pname} 约束')
            if group.get('has_value_range') and f'IMPLICIT-RANGE-{pname}' not in implicit_ids:
                errors.append(f'隐式约束完整性: Tensor input \'{pname}\' 有 value_range 因子但缺少 IMPLICIT-RANGE-{pname} 约束')

        if is_scalar_or_attr and group.get('has_value_range'):
            if f'IMPLICIT-VALUE-{pname}' not in implicit_ids:
                warnings.append(f'隐式约束完整性: 非枚举参数 \'{pname}\' 有 value_range 因子但缺少 IMPLICIT-VALUE-{pname} 约束')


def _check_dimensions_transitivity(factors, constraints, errors, warnings):
    """检查每条 C-SHAPE-* calculate 约束是否有对应的 C-DIM-* 约束。

    规则：
    - expression == "sources[0]" → 需要 source_param.dimensions → target_param.dimensions
    - expression 包含 "[:-1]" → 需要 source_param.dimensions → target_param.dimensions (expr: "sources[0] - 1")
    - match 类型 → 跳过（特定维度匹配不直接推导 dimensions）
    """

    shape_constraints = []
    for c in constraints:
        if not isinstance(c, dict):
            continue
        if c.get('implicit'):
            continue
        ctype = c.get('type', '')
        if ctype not in ('calculate', 'match'):
            continue
        target = c.get('target', '')
        if not target.endswith('.shape'):
            continue
        shape_constraints.append(c)

    if not shape_constraints:
        return

    dim_factors = set(f for f in factors if f.endswith('.dimensions'))

    for c in shape_constraints:
        cid = c.get('id', '')
        ctype = c.get('type', '')
        sources = c.get('sources', [])
        target_shape = c.get('target', '')
        expression = c.get('expression', '')

        if not sources or not target_shape:
            continue

        source_shape = sources[0]

        source_param = source_shape.rsplit('.shape', 1)[0] if source_shape.endswith('.shape') else ''
        target_param = target_shape.rsplit('.shape', 1)[0] if target_shape.endswith('.shape') else ''

        if not source_param or not target_param:
            continue

        source_dim = f'{source_param}.dimensions'
        target_dim = f'{target_param}.dimensions'

        if source_dim not in dim_factors or target_dim not in dim_factors:
            continue

        if source_dim == target_dim:
            continue

        if ctype == 'match':
            continue

        if source_param == target_param:
            continue

        need_expr_pattern = None
        if expression == 'sources[0]':
            need_expr_pattern = 'sources[0]'
            rule_desc = f'{source_param}.shape 完全等于 {target_param}.shape，所以 {source_dim} = {target_dim}'
        elif '[:-1]' in expression:
            need_expr_pattern = 'sources[0] - 1'
            rule_desc = f'{target_param}.shape = {source_param}.shape[:-1]，所以 {target_dim} = {source_dim} - 1'
        else:
            continue

        existing_dim = None
        for c2 in constraints:
            if not isinstance(c2, dict):
                continue
            if c2.get('implicit'):
                continue
            if c2.get('target') == target_dim and source_dim in c2.get('sources', []):
                existing_dim = c2.get('id', '')
                break

        if not existing_dim:
            errors.append(
                f'dimensions 传递性: {cid} ({rule_desc})，'
                f'但缺少 {source_dim} → {target_dim} 的 C-DIM-* 约束'
                f'（expression: "{need_expr_pattern}"）'
            )


def main():
    if len(sys.argv) != 2:
        print('用法: python validate_constraints.py <约束定义.yaml>')
        sys.exit(1)

    filepath = Path(sys.argv[1])
    data = load_yaml(filepath)
    if data is None:
        sys.exit(1)

    errors, warnings = validate(data)

    if errors:
        print(f'校验失败，发现 {len(errors)} 个错误:')
        for e in errors:
            print(f'  [ERROR] {e}')
    else:
        print('校验通过: 所有检查项均通过。')

    if warnings:
        print(f'\n发现 {len(warnings)} 个警告:')
        for w in warnings:
            print(f'  [WARN] {w}')

    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
