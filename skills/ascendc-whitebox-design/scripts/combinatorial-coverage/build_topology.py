#!/usr/bin/env python3
"""
参数关系拓扑图构建脚本（组合覆盖模式 Step 3）

读取 s1_参数定义.yaml 和 s2_约束定义.yaml, 构建 DAG 并进行拓扑排序,
提取候选值, 生成 s3_参数关系拓扑图.yaml。

用法:
    python build_topology.py <s1.yaml> <s2.yaml> <s3_output.yaml> [--max-cases 2000] [--seed 42]
"""

import sys
import argparse
import yaml
from collections import OrderedDict, deque
from pathlib import Path


def load_yaml(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def build_param_map(s1):
    param_map = {}
    for param in s1.get('parameters', []):
        if isinstance(param, dict):
            name = param.get('name', '')
            if name:
                param_map[name] = param
    return param_map


def _pick_representative(lo, hi):
    if isinstance(lo, str) and isinstance(hi, str):
        if lo == hi:
            if lo == 'inf':
                return float('inf')
            if lo == '-inf':
                return float('-inf')
            if lo == 'nan':
                return float('nan')
            return lo
        return lo
    if isinstance(lo, (int, float)) and isinstance(hi, (int, float)):
        if lo == hi:
            return lo
        if isinstance(lo, float) and (lo != lo):
            return float('nan')
        if lo == float('inf') and hi == float('inf'):
            return float('inf')
        if lo == float('-inf') and hi == float('-inf'):
            return float('-inf')
        mid = (lo + hi) / 2
        if isinstance(lo, int) and isinstance(hi, int):
            return int(mid)
        return mid
    if lo == hi:
        return lo
    return lo


def extract_candidates(factor_name, factor_info, param_map):
    ftype = factor_info.get('type', '')
    param_name = factor_info.get('param', '')
    param = param_map.get(param_name, {})
    ptype = param.get('type', '')

    if ftype == 'dtype':
        if ptype == 'Tensor':
            entries = param.get('dtype_with_ranges', [])
            return [e['dtype'] for e in entries if isinstance(e, dict) and 'dtype' in e]
        elif ptype == 'Scalar' or ptype == 'Attribute':
            entries = param.get('dtype_with_values', [])
            return [e['dtype'] for e in entries if isinstance(e, dict) and 'dtype' in e]
        return None

    elif ftype == 'dimensions':
        dims = param.get('dimensions', [])
        return list(dims) if dims else None

    elif ftype == 'format':
        fmt = param.get('format', '')
        return [fmt] if fmt else None

    elif ftype == 'exist':
        required = param.get('required', True)
        if required:
            return [True]
        else:
            return [True, False]

    elif ftype == 'value_range':
        if ptype == 'Tensor':
            entries = param.get('dtype_with_ranges', [])
        else:
            entries = param.get('dtype_with_values', [])
            if not entries:
                entries = param.get('dtype_with_ranges', [])
        result = {}
        for e in entries:
            if not isinstance(e, dict) or 'dtype' not in e:
                continue
            dtype = e['dtype']
            vr = e.get('value_range', [])
            if vr:
                result[dtype] = vr
        return result if result else None

    elif ftype == 'shape':
        return None

    elif ftype == 'value':
        is_enum = param.get('is_enum', False)
        if is_enum:
            entries = param.get('dtype_with_values', [])
            values = []
            for e in entries:
                if isinstance(e, dict):
                    vals = e.get('value', [])
                    if isinstance(vals, list):
                        values.extend(vals)
                    elif vals is not None:
                        values.append(vals)
            return values if values else None
        else:
            entries = param.get('dtype_with_values', [])
            if not entries:
                entries = param.get('dtype_with_ranges', [])
            result = {}
            for e in entries:
                if not isinstance(e, dict) or 'dtype' not in e:
                    continue
                dtype = e['dtype']
                vr = e.get('value_range', [])
                if vr and isinstance(vr, list):
                    reps = []
                    for range_entry in vr:
                        if isinstance(range_entry, list) and len(range_entry) == 2:
                            reps.append(_pick_representative(range_entry[0], range_entry[1]))
                    if reps:
                        result[dtype] = reps
            return result if result else None

    return None


def build_dag(constraints, factor_names):
    factor_set = set(factor_names)
    adj = {name: [] for name in factor_names}
    in_degree = {name: 0 for name in factor_names}

    for constraint in constraints:
        if not isinstance(constraint, dict):
            continue
        ctype = constraint.get('type', '')
        sources = constraint.get('sources', [])
        target = constraint.get('target', '')
        if not target or target not in factor_set:
            continue

        # conditional: all actions are validation/state rules, not derivation edges
        if ctype == 'conditional':
            continue
        # convertible: compatibility check, not a value derivation
        if ctype == 'convertible':
            continue
        # implicit constraints between level-0 factors don't create edges
        if constraint.get('implicit'):
            continue

        seen_sources = set()
        for src in sources:
            if src in factor_set and src != target and src not in seen_sources:
                seen_sources.add(src)
                adj[src].append(target)
                in_degree[target] += 1

    return adj, in_degree


def topological_sort_levels(factor_names, adj, in_degree):
    levels = {}
    queue = deque()

    for name in factor_names:
        if in_degree.get(name, 0) == 0:
            levels[name] = 0
            queue.append(name)

    while queue:
        current = queue.popleft()
        current_level = levels[current]
        for neighbor in adj.get(current, []):
            in_degree[neighbor] -= 1
            new_level = current_level + 1
            if neighbor in levels:
                levels[neighbor] = max(levels[neighbor], new_level)
            else:
                levels[neighbor] = new_level
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    cycle_nodes = [name for name in factor_names if name not in levels]
    if cycle_nodes:
        print(f'错误: 检测到循环依赖，以下因子在环中: {cycle_nodes}')
        print('请检查 s2_约束定义.yaml 中的约束关系，消除循环依赖后重试。')
        sys.exit(1)

    return levels


def assign_sampling(ftype, level, candidates):
    if level == 0:
        has_discrete = isinstance(candidates, list) and len(candidates) > 0
        if has_discrete:
            return 'enumerate'
        return 'derive'

    if ftype == 'shape':
        return 'derive'
    if ftype == 'value':
        return 'enumerate'
    if ftype == 'dtype':
        return 'derive'
    if ftype == 'exist':
        return 'enumerate'
    if ftype == 'dimensions':
        return 'enumerate'
    if ftype == 'format':
        return 'enumerate'
    if ftype == 'value_range':
        return 'derive'

    return 'enumerate'


def build_shape_spec(seed=42):
    return OrderedDict([
        ('strategy', 'random'),
        ('seed', seed),
        ('default_dim_size', [1, 2, 4, 8, 16, 32, 64, 128]),
        ('named_dims', []),
    ])


def main():
    parser = argparse.ArgumentParser(description='参数关系拓扑图构建脚本（组合覆盖模式 Step 3）')
    parser.add_argument('s1_path', help='s1_参数定义.yaml 路径')
    parser.add_argument('s2_path', help='s2_约束定义.yaml 路径')
    parser.add_argument('s3_output', help='s3_参数关系拓扑图.yaml 输出路径')
    parser.add_argument('--max-cases', type=int, default=2000, help='用例数上限（默认 2000）')
    parser.add_argument('--seed', type=int, default=42, help='随机种子（默认 42）')
    args = parser.parse_args()

    s1_path = Path(args.s1_path)
    s2_path = Path(args.s2_path)
    s3_path = Path(args.s3_output)
    max_cases = args.max_cases
    seed = args.seed

    if not s1_path.exists():
        print(f'错误: 参数定义文件不存在: {s1_path}')
        sys.exit(1)
    if not s2_path.exists():
        print(f'错误: 约束定义文件不存在: {s2_path}')
        sys.exit(1)

    s1 = load_yaml(s1_path)
    s2 = load_yaml(s2_path)

    param_map = build_param_map(s1)

    factors_data = s2.get('factors', {})
    constraints = s2.get('constraints', [])
    if not isinstance(constraints, list):
        constraints = []
    metadata_s2 = s2.get('metadata', {})
    operator_name = metadata_s2.get('operator', s1_path.parent.name)

    factor_names = list(factors_data.keys())
    adj, in_degree = build_dag(constraints, factor_names)
    levels = topological_sort_levels(factor_names, adj, in_degree)

    output_factors = OrderedDict()
    for fname in factor_names:
        finfo = factors_data[fname]
        level = levels.get(fname, 0)
        candidates = extract_candidates(fname, finfo, param_map)
        ftype = finfo.get('type', '')
        param_name = finfo.get('param', '')
        io_type = finfo.get('io_type', '')

        if param_name.startswith('_'):
            io_type = 'intermediate'

        sampling = assign_sampling(ftype, level, candidates)
        if ftype == 'value_range' and level == 0 and isinstance(candidates, dict):
            param = param_map.get(param_name, {})
            if param.get('type') in ('Attribute', 'Scalar'):
                sampling = 'random'

        entry = OrderedDict()
        entry['type'] = ftype
        entry['param'] = param_name
        entry['io_type'] = io_type
        entry['level'] = level
        if candidates is not None:
            entry['candidates'] = candidates
        entry['sampling'] = sampling
        if ftype == 'shape' and sampling == 'derive':
            entry['shape_spec'] = build_shape_spec(seed)

        output_factors[fname] = entry

    output = OrderedDict()
    output['metadata'] = OrderedDict([
        ('operator', operator_name),
        ('version', '1.0'),
        ('source_s1', str(s1_path)),
        ('source_s2', str(s2_path)),
        ('description', f'{operator_name} 参数关系拓扑图'),
    ])
    output['factors'] = output_factors
    output['constraints'] = constraints
    output['sampling_config'] = OrderedDict([
        ('combination_strategy', 'cartesian'),
        ('seed', seed),
        ('shape_generation', OrderedDict([
            ('default_sizes', [1, 2, 4, 8, 16, 32, 64, 128]),
            ('boundary_sizes', [0, 1]),
            ('alignment', None),
        ])),
        ('max_cases', max_cases),
    ])

    def _to_dict(obj):
        if isinstance(obj, OrderedDict):
            return {k: _to_dict(v) for k, v in obj.items()}
        if isinstance(obj, dict):
            return {k: _to_dict(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_to_dict(v) for v in obj]
        return obj

    s3_path.parent.mkdir(parents=True, exist_ok=True)
    with open(s3_path, 'w', encoding='utf-8') as f:
        yaml.dump(_to_dict(output), f, allow_unicode=True, default_flow_style=False, sort_keys=False)

    max_level = max(levels.values()) if levels else 0
    level0_count = sum(1 for v in levels.values() if v == 0)

    print(f'因子数量: {len(factors_data)}')
    print(f'约束数量: {len(constraints)}')
    print(f'最大层级: {max_level}')
    print(f'层级0因子数: {level0_count}')
    print(f'输出: {s3_path}')


if __name__ == '__main__':
    main()
