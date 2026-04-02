#!/usr/bin/env python3
"""s3 参数关系拓扑图 YAML 校验脚本"""

import sys
import re
import yaml
from pathlib import Path
from collections import defaultdict, deque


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


def check_yaml_structure(data):
    errors = []
    if not isinstance(data, dict):
        errors.append('根节点必须是 dict')
        return errors, '', {}, [], {}, 0

    required_top = ['metadata', 'factors', 'constraints', 'sampling_config']
    for key in required_top:
        if key not in data:
            errors.append(f"缺少顶层字段 '{key}'")

    operator = ''
    if 'metadata' not in data:
        return errors, operator, {}, [], {}, 0

    metadata = data.get('metadata', {})
    if not isinstance(metadata, dict):
        errors.append('metadata 必须是 dict')
    else:
        for field in ['operator', 'version']:
            if field not in metadata:
                errors.append(f"metadata 缺少 '{field}'")
            elif field == 'operator' and not isinstance(metadata['operator'], str):
                errors.append("metadata.operator 必须是 string")
            elif field == 'version' and not isinstance(metadata['version'], str):
                errors.append("metadata.version 必须是 string")
        if isinstance(metadata, dict):
            operator = metadata.get('operator', '')

    factors = data.get('factors', {})
    constraints = data.get('constraints', [])
    sampling_config = data.get('sampling_config', {})

    if not isinstance(factors, dict):
        errors.append('factors 必须是 dict')
        factors = {}
    if not isinstance(constraints, list):
        errors.append('constraints 必须是 list')
        constraints = []
    if not isinstance(sampling_config, dict):
        errors.append('sampling_config 必须是 dict')
        sampling_config = {}

    return errors, operator, factors, constraints, sampling_config, 0


def check_factors(factors):
    errors = []
    valid_types = {'dtype', 'shape', 'format', 'exist', 'dimensions', 'value_range', 'value', 'intermediate'}
    valid_io_types = {'input', 'output', 'intermediate'}
    valid_sampling = {'enumerate', 'derive', 'random'}
    factor_key_pattern = re.compile(r'^[^.]+\.[^.]+$')
    factor_info = {}

    for key, value in factors.items():
        prefix = f"factors.{key}"

        if not isinstance(value, dict):
            errors.append(f'{prefix}: 条目必须是 dict')
            continue

        if not factor_key_pattern.match(key):
            errors.append(f'{prefix}: key 格式不正确，应为 {{param}}.{{attribute}}')

        for field in ['type', 'param', 'io_type', 'level', 'sampling']:
            if field not in value:
                errors.append(f"{prefix}: 缺少必填字段 '{field}'")

        ftype = value.get('type', '')
        if ftype and ftype not in valid_types:
            errors.append(f"{prefix}: type '{ftype}' 不合法，应为 {sorted(valid_types)}")

        io_type = value.get('io_type', '')
        if io_type and io_type not in valid_io_types:
            errors.append(f"{prefix}: io_type '{io_type}' 不合法，应为 {sorted(valid_io_types)}")

        level = value.get('level')
        if level is not None:
            if not isinstance(level, int) or level < 0:
                errors.append(f"{prefix}: level 必须是非负整数，当前值: {level}")

        sampling = value.get('sampling', '')
        if sampling and sampling not in valid_sampling:
            errors.append(f"{prefix}: sampling '{sampling}' 不合法，应为 {sorted(valid_sampling)}")

        if sampling == 'enumerate':
            candidates = value.get('candidates')
            if candidates is None:
                errors.append(f"{prefix}: sampling='enumerate' 时必须提供 'candidates' 字段")
            elif isinstance(candidates, dict):
                if len(candidates) == 0:
                    errors.append(f"{prefix}: sampling='enumerate' 时 candidates dict 不能为空（dtype->values 格式）")
            elif not isinstance(candidates, list) or len(candidates) == 0:
                errors.append(f"{prefix}: sampling='enumerate' 时 candidates 必须是非空 list 或非空 dict（dtype->values 格式）")

        if ftype == 'shape' and sampling == 'derive':
            shape_spec = value.get('shape_spec')
            if shape_spec is None:
                errors.append(f"{prefix}: type='shape' 且 sampling='derive' 时必须提供 'shape_spec'")
            elif isinstance(shape_spec, dict):
                for sf in ['strategy', 'seed', 'default_dim_size']:
                    if sf not in shape_spec:
                        errors.append(f"{prefix}.shape_spec: 缺少必填字段 '{sf}'")
                if 'strategy' in shape_spec and not isinstance(shape_spec['strategy'], str):
                    errors.append(f"{prefix}.shape_spec.strategy: 必须是 string")
                if 'seed' in shape_spec and not isinstance(shape_spec['seed'], int):
                    errors.append(f"{prefix}.shape_spec.seed: 必须是 int")
                if 'default_dim_size' in shape_spec:
                    dds = shape_spec['default_dim_size']
                    if not isinstance(dds, list) or not all(isinstance(d, int) for d in dds):
                        errors.append(f"{prefix}.shape_spec.default_dim_size: 必须是 int 列表")

        factor_info[key] = value

    return errors, factor_info


def check_constraints(constraints, factors):
    errors = []
    valid_types = {
        'calculate', 'match', 'broadcast_dim', 'broadcast_shape',
        'convertible', 'inferable', 'inferable_filter', 'existential', 'conditional',
        'conditional_derive'
    }
    factor_keys = set(factors.keys())
    constraint_ids = set()
    constraint_info = []

    for i, constraint in enumerate(constraints):
        prefix = f'constraints[{i}]'
        if not isinstance(constraint, dict):
            errors.append(f'{prefix}: 条目必须是 dict')
            continue

        for field in ['id', 'type', 'sources', 'target']:
            if field not in constraint:
                errors.append(f"{prefix}: 缺少必填字段 '{field}'")

        cid = constraint.get('id', '')
        if cid:
            if cid in constraint_ids:
                errors.append(f"{prefix}: id '{cid}' 重复")
            else:
                constraint_ids.add(cid)

        ctype = constraint.get('type', '')
        if ctype and ctype not in valid_types:
            errors.append(f"{prefix}: type '{ctype}' 不合法，应为 {sorted(valid_types)}")

        sources = constraint.get('sources', [])
        target = constraint.get('target', '')

        if isinstance(sources, list):
            if len(sources) == 0:
                errors.append(f"{prefix}: sources 不能为空列表")
            for ref in sources:
                if ref and ref not in factor_keys:
                    errors.append(f"{prefix}: source 因子 '{ref}' 未在 factors 中定义")
        else:
            errors.append(f"{prefix}: sources 必须是 list")

        if target and target not in factor_keys:
            errors.append(f"{prefix}: target 因子 '{target}' 未在 factors 中定义")

        if ctype == 'calculate':
            if 'expression' not in constraint:
                errors.append(f"{prefix}: type='calculate' 时必须提供 'expression'")
            elif not isinstance(constraint.get('expression'), str):
                errors.append(f"{prefix}: expression 必须是 string")
        elif ctype == 'match':
            if 'source_index' not in constraint:
                errors.append(f"{prefix}: type='match' 时必须提供 'source_index'")
            elif not isinstance(constraint.get('source_index'), int):
                errors.append(f"{prefix}: source_index 必须是 int")
            if 'target_index' not in constraint:
                errors.append(f"{prefix}: type='match' 时必须提供 'target_index'")
            elif not isinstance(constraint.get('target_index'), int):
                errors.append(f"{prefix}: target_index 必须是 int")
        elif ctype == 'broadcast_dim':
            if 'source_index' not in constraint:
                errors.append(f"{prefix}: type='broadcast_dim' 时必须提供 'source_index'")
            elif not isinstance(constraint.get('source_index'), int):
                errors.append(f"{prefix}: source_index 必须是 int")
            if 'target_index' not in constraint:
                errors.append(f"{prefix}: type='broadcast_dim' 时必须提供 'target_index'")
            elif not isinstance(constraint.get('target_index'), int):
                errors.append(f"{prefix}: target_index 必须是 int")
        elif ctype == 'broadcast_shape':
            if 'mode' not in constraint:
                errors.append(f"{prefix}: type='broadcast_shape' 时必须提供 'mode'")
            elif not isinstance(constraint.get('mode'), str):
                errors.append(f"{prefix}: mode 必须是 string")
            elif constraint.get('mode') not in ('unidirectional', 'bidirectional'):
                errors.append(f"{prefix}: mode 必须是 'unidirectional' 或 'bidirectional'")
        elif ctype == 'inferable':
            if 'mode' in constraint and not isinstance(constraint.get('mode'), str):
                errors.append(f"{prefix}: mode 必须是 string")
        elif ctype == 'inferable_filter':
            if 'target_domain' not in constraint:
                errors.append(f"{prefix}: type='inferable_filter' 时必须提供 'target_domain'")
            elif not isinstance(constraint.get('target_domain'), list):
                errors.append(f"{prefix}: target_domain 必须是 list")
        elif ctype == 'existential':
            if 'trigger_value' not in constraint:
                errors.append(f"{prefix}: type='existential' 时必须提供 'trigger_value'")
            elif not isinstance(constraint.get('trigger_value'), bool):
                errors.append(f"{prefix}: trigger_value 必须是 bool")
            if 'action' not in constraint:
                errors.append(f"{prefix}: type='existential' 时必须提供 'action'")
            elif not isinstance(constraint.get('action'), str):
                errors.append(f"{prefix}: action 必须是 string")
        elif ctype == 'conditional':
            if 'condition' not in constraint:
                errors.append(f"{prefix}: type='conditional' 时必须提供 'condition'")
            elif not isinstance(constraint.get('condition'), dict):
                errors.append(f"{prefix}: condition 必须是 dict")
            else:
                cond = constraint['condition']
                for cf in ['factor', 'op', 'value']:
                    if cf not in cond:
                        errors.append(f"{prefix}: condition 缺少 '{cf}' 字段")
            if 'then_action' not in constraint:
                errors.append(f"{prefix}: type='conditional' 时必须提供 'then_action'")
            elif not isinstance(constraint.get('then_action'), str):
                errors.append(f"{prefix}: then_action 必须是 string")
            if 'else_action' not in constraint:
                errors.append(f"{prefix}: type='conditional' 时必须提供 'else_action'")
            elif not isinstance(constraint.get('else_action'), str):
                errors.append(f"{prefix}: else_action 必须是 string")
        elif ctype == 'conditional_derive':
            if 'condition' not in constraint:
                errors.append(f"{prefix}: type='conditional_derive' 时必须提供 'condition'")
            elif not isinstance(constraint.get('condition'), dict):
                errors.append(f"{prefix}: condition 必须是 dict")
            else:
                cond = constraint['condition']
                for cf in ['factor', 'op', 'value']:
                    if cf not in cond:
                        errors.append(f"{prefix}: condition 缺少 '{cf}' 字段")
            if 'then' not in constraint:
                errors.append(f"{prefix}: type='conditional_derive' 时必须提供 'then'")
            elif not isinstance(constraint.get('then'), dict):
                errors.append(f"{prefix}: then 必须是 dict")
            else:
                for tf in ['sources', 'expression']:
                    if tf not in constraint['then']:
                        errors.append(f"{prefix}: then 缺少 '{tf}' 字段")
            if 'else' not in constraint:
                errors.append(f"{prefix}: type='conditional_derive' 时必须提供 'else'")
            elif not isinstance(constraint.get('else'), dict):
                errors.append(f"{prefix}: else 必须是 dict")
            else:
                for ef in ['sources', 'expression']:
                    if ef not in constraint['else']:
                        errors.append(f"{prefix}: else 缺少 '{ef}' 字段")

        constraint_info.append(constraint)

    return errors, constraint_info


def check_dag(constraints, factor_info):
    errors = []

    WHITE, GRAY, BLACK = 0, 1, 2
    color = defaultdict(lambda: WHITE)
    adj = defaultdict(list)
    factor_level = {}
    for k, v in factor_info.items():
        factor_level[k] = v.get('level', 0)

    for i, c in enumerate(constraints):
        if not isinstance(c, dict):
            continue
        sources = c.get('sources', [])
        target = c.get('target', '')
        if not isinstance(sources, list) or not target:
            continue
        for src in sources:
            if src and target:
                adj[src].append((target, i))

    def dfs(u):
        color[u] = GRAY
        for v, ci in adj[u]:
            if color[v] == GRAY:
                errors.append(f"constraints[{ci}]: 检测到环: ... → {u} → {v} → ...")
                return False
            if color[v] == WHITE:
                if not dfs(v):
                    return False
        color[u] = BLACK
        return True

    for node in factor_info:
        if color[node] == WHITE:
            dfs(node)

    bidirectional_types = {'match', 'broadcast_dim', 'broadcast_shape'}
    for i, c in enumerate(constraints):
        if not isinstance(c, dict):
            continue
        ctype = c.get('type', '')
        # Skip validation-only constraints (no derivation edge)
        if ctype == 'conditional' and c.get('then_action') == 'require':
            continue
        # Skip implicit constraints
        if c.get('implicit'):
            continue
        sources = c.get('sources', [])
        target = c.get('target', '')
        if not isinstance(sources, list) or not target:
            continue
        for src in sources:
            if src not in factor_level or target not in factor_level:
                continue
            src_level = factor_level[src]
            tgt_level = factor_level[target]

            if ctype in bidirectional_types:
                if src_level > tgt_level:
                    errors.append(
                        f"constraints[{i}]: {src}(level={src_level}) → "
                        f"{target}(level={tgt_level}) — "
                        f"{ctype} 约束允许 equal levels，但 source level 不应大于 target level"
                    )
            elif ctype == 'convertible':
                if tgt_level > src_level:
                    errors.append(
                        f"constraints[{i}]: {src}(level={src_level}) → "
                        f"{target}(level={tgt_level}) — "
                        f"convertible 约束方向应为 target level ≤ source level"
                    )
            else:
                if src_level >= tgt_level:
                    errors.append(
                        f"constraints[{i}]: {src}(level={src_level}) → "
                        f"{target}(level={tgt_level}) — "
                        f"expression 约束但 level 差应至少为 1"
                    )

    return errors


def check_coverage(factors, constraints):
    errors = []
    factor_keys = set(factors.keys())
    covered_targets = set()
    for c in constraints:
        if isinstance(c, dict):
            t = c.get('target', '')
            if t:
                covered_targets.add(t)

    static_output_types = {'format', 'dimensions', 'exist'}
    for key, value in factors.items():
        io_type = value.get('io_type', '')
        level = value.get('level', 0)
        ftype = value.get('type', '')
        if io_type == 'output' and key not in covered_targets:
            if ftype not in static_output_types:
                errors.append(f"输出因子 '{key}' 未被任何约束覆盖")
        if level > 0 and key not in covered_targets:
            if ftype not in static_output_types:
                errors.append(f"level={level} 的因子 '{key}' 未被任何约束覆盖")

    for key, value in factors.items():
        sampling = value.get('sampling', '')
        level = value.get('level', 0)
        if level == 0 and sampling == 'enumerate':
            candidates = value.get('candidates', [])
            if not isinstance(candidates, list) or len(candidates) == 0:
                errors.append(f"level=0 的因子 '{key}' sampling='enumerate' 但 candidates 为空")

    return errors


def check_sampling_config(config):
    errors = []

    if not isinstance(config, dict):
        errors.append('sampling_config 必须是 dict')
        return errors

    strategy = config.get('combination_strategy')
    if strategy is None:
        errors.append("sampling_config 缺少 'combination_strategy'")
    elif not isinstance(strategy, str):
        errors.append("sampling_config.combination_strategy 必须是 string")
    elif strategy not in ('cartesian', 'pairwise', 'one_at_a_time'):
        errors.append(
            f"sampling_config.combination_strategy '{strategy}' 不合法，"
            f"应为 cartesian/pairwise/one_at_a_time"
        )

    seed = config.get('seed')
    if seed is None:
        errors.append("sampling_config 缺少 'seed'")
    elif not isinstance(seed, int):
        errors.append("sampling_config.seed 必须是 int")

    max_cases = config.get('max_cases')
    if max_cases is None:
        errors.append("sampling_config 缺少 'max_cases'")
    elif not isinstance(max_cases, int) or max_cases <= 0:
        errors.append("sampling_config.max_cases 必须是正整数")

    sg = config.get('shape_generation')
    if sg is not None:
        if not isinstance(sg, dict):
            errors.append("sampling_config.shape_generation 必须是 dict")
        else:
            ds = sg.get('default_sizes')
            if ds is None:
                errors.append("shape_generation 缺少 'default_sizes'")
            elif not isinstance(ds, list) or len(ds) == 0:
                errors.append("shape_generation.default_sizes 必须是非空 list")
            elif not all(isinstance(d, int) and d > 0 for d in ds):
                errors.append("shape_generation.default_sizes 必须全是正整数")

            bs = sg.get('boundary_sizes')
            if bs is not None and not isinstance(bs, list):
                errors.append("shape_generation.boundary_sizes 必须是 list")

            alignment = sg.get('alignment')
            if alignment is not None:
                if not isinstance(alignment, int) and alignment is not None:
                    errors.append("shape_generation.alignment 必须是 int 或 null")

    return errors


def print_summary(operator, n_factors, n_constraints, max_level, results):
    print(f"校验 s3 拓扑图: {operator}")
    print(f"  因子数: {n_factors}")
    print(f"  约束数: {n_constraints}")
    print(f"  最大层级: {max_level}")
    print()

    all_pass = True
    for label, errs in results:
        if errs:
            print(f"[CHECK] {label:<20s} \u274c FAIL")
            for e in errs:
                print(f"  - {e}")
            all_pass = False
        else:
            extra = ''
            if label == '因子定义':
                extra = f' ({n_factors} 个因子)'
            elif label == '约束定义':
                extra = f' ({n_constraints} 个约束)'
            print(f"[CHECK] {label:<20s} \u2705 PASS{extra}")

    print()
    if all_pass:
        print("校验通过: s3 拓扑图合法")
    else:
        print("校验失败: s3 拓扑图不合法")
    return all_pass


def main():
    if len(sys.argv) != 2:
        print('用法: python validate_topology.py <s3.yaml>')
        sys.exit(1)

    filepath = Path(sys.argv[1])
    data = load_yaml(filepath)
    if data is None:
        sys.exit(1)

    struct_errors, operator, factors, constraints, sampling_config, _ = check_yaml_structure(data)

    if struct_errors:
        results = [('YAML 结构', struct_errors)]
        print_summary(operator or '<unknown>', 0, 0, 0, results)
        sys.exit(1)

    factor_errors, factor_info = check_factors(factors)
    constraint_errors, constraint_info = check_constraints(constraints, factors)
    dag_errors = check_dag(constraint_info, factor_info)
    coverage_errors = check_coverage(factor_info, constraint_info)
    sampling_errors = check_sampling_config(sampling_config)

    n_factors = len(factor_info)
    n_constraints = len(constraint_info)
    max_level = max((v.get('level', 0) for v in factor_info.values()), default=0)

    results = [
        ('YAML 结构', struct_errors),
        ('因子定义', factor_errors),
        ('约束定义', constraint_errors),
        ('DAG 无环', dag_errors),
        ('层级一致性', [] if not dag_errors else []),
        ('覆盖完整性', coverage_errors),
        ('采样配置', sampling_errors),
    ]

    all_level_errors = [e for e in dag_errors if 'level' in e]
    all_cycle_errors = [e for e in dag_errors if '环' in e]
    results[3] = ('DAG 无环', all_cycle_errors)
    results[4] = ('层级一致性', all_level_errors)

    all_pass = print_summary(operator, n_factors, n_constraints, max_level, results)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
