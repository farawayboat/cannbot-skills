#!/usr/bin/env python3
"""s3 参数关系拓扑图 YAML 校验脚本

仅校验 s3 特有字段（level, sampling, candidates, shape_spec, sampling_config），
以及 DAG 层级一致性和 s3 覆盖完整性。

以下内容已在 Step 2.4 validate_constraints.py 中校验，不再重复：
- YAML 结构（metadata, factors, constraints）
- 因子基础字段（type, param, io_type 存在性、key 格式、type/io_type 值合法性）
- 约束基础字段（id, type, sources, target 存在性、ID 唯一性、因子引用合法性）
- 约束类型特定字段（9 种约束类型的字段完整性）
- DAG 环检测
- 隐式约束完整性、dimensions 传递性
"""

import sys
import yaml
from pathlib import Path
from collections import defaultdict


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


def check_s3_factors(factors):
    errors = []
    valid_sampling = {'enumerate', 'derive', 'random'}
    factor_info = {}

    for key, value in factors.items():
        prefix = f'factors.{key}'
        if not isinstance(value, dict):
            continue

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
                    errors.append(f"{prefix}: sampling='enumerate' 时 candidates dict 不能为空")
            elif not isinstance(candidates, list) or len(candidates) == 0:
                errors.append(f"{prefix}: sampling='enumerate' 时 candidates 必须是非空 list 或非空 dict")

        ftype = value.get('type', '')
        if ftype == 'shape' and sampling == 'derive':
            shape_spec = value.get('shape_spec')
            if shape_spec is None:
                errors.append(f"{prefix}: type='shape' 且 sampling='derive' 时必须提供 'shape_spec'")
            elif isinstance(shape_spec, dict):
                for sf in ['strategy', 'seed', 'default_dim_size']:
                    if sf not in shape_spec:
                        errors.append(f"{prefix}.shape_spec: 缺少必填字段 '{sf}'")

        factor_info[key] = value

    return errors, factor_info


def check_level_consistency(constraints, factor_info):
    errors = []
    factor_level = {}
    for k, v in factor_info.items():
        factor_level[k] = v.get('level', 0)

    bidirectional_types = {'match', 'broadcast_dim', 'broadcast_shape'}

    for i, c in enumerate(constraints):
        if not isinstance(c, dict):
            continue
        ctype = c.get('type', '')
        if ctype in ('conditional', 'convertible'):
            continue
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
                        f"constraints[{i}]: {src}(level={src_level}) -> "
                        f"{target}(level={tgt_level}) — "
                        f"{ctype} 约束允许 equal levels，但 source level 不应大于 target level"
                    )
            else:
                if src_level >= tgt_level:
                    errors.append(
                        f"constraints[{i}]: {src}(level={src_level}) -> "
                        f"{target}(level={tgt_level}) — "
                        f"推导约束但 level 差应至少为 1"
                    )

    return errors


def check_s3_coverage(factor_info, constraints):
    errors = []
    covered_targets = set()
    for c in constraints:
        if isinstance(c, dict):
            t = c.get('target', '')
            if t:
                covered_targets.add(t)

    for key, value in factor_info.items():
        ftype = value.get('type', '')
        if ftype in ('exist', 'format', 'dimensions'):
            continue

        level = value.get('level', 0)
        if level > 0 and key not in covered_targets:
            errors.append(f"level={level} 的因子 '{key}' 未被任何约束覆盖")

        sampling = value.get('sampling', '')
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

    return errors


def check_cartesian_size(factors, sampling_config):
    warnings = []
    max_cases = sampling_config.get('max_cases', 2000)

    total = 1
    l0_enum_factors = []
    for key, value in factors.items():
        if not isinstance(value, dict):
            continue
        if value.get('level', -1) == 0 and value.get('sampling') == 'enumerate':
            candidates = value.get('candidates', [])
            if isinstance(candidates, list) and len(candidates) > 1:
                total *= len(candidates)
                l0_enum_factors.append(f"{key}({len(candidates)})")

    ratio = total / max_cases if max_cases > 0 else float('inf')
    if ratio > 3:
        warnings.append(
            f"L0 笛卡尔积规模 ({total}) 超过 max_cases ({max_cases}) 的 3 倍 (比率 {ratio:.1f}x)。"
            f" 根因可能在 s1 (candidates 过多) 或 s2 (约束不够紧)。"
            f" L0 多值枚举因子: {', '.join(l0_enum_factors)}"
        )

    return warnings


def print_summary(operator, n_factors, max_level, results):
    print(f"校验 s3 拓扑图: {operator}")
    print(f"  因子数: {n_factors}")
    print(f"  最大层级: {max_level}")
    print()

    all_pass = True
    has_warnings = False
    for label, errs, warn in results:
        if errs:
            print(f"[CHECK] {label:<20s} \u274c FAIL")
            for e in errs:
                print(f"  - {e}")
            all_pass = False
        elif warn:
            has_warnings = True
            print(f"[CHECK] {label:<20s} \u26a0 PASS (with warnings)")
            for w in warn:
                print(f"  - {w}")
        else:
            print(f"[CHECK] {label:<20s} \u2705 PASS")

    print()
    if all_pass:
        msg = "校验通过: s3 拓扑图合法"
        if has_warnings:
            msg += " (有警告)"
        print(msg)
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

    errors = []

    if not isinstance(data, dict):
        print('[FAIL] 根节点必须是 dict')
        sys.exit(1)

    for node in ['metadata', 'factors', 'constraints', 'sampling_config']:
        if node not in data:
            errors.append(f"缺少 '{node}' 节点")

    if errors:
        operator = ''
        results = [('YAML 结构', errors)]
        print_summary(operator, 0, 0, results)
        sys.exit(1)

    metadata = data.get('metadata', {})
    factors = data.get('factors', {})
    constraints = data.get('constraints', [])
    sampling_config = data.get('sampling_config', {})

    operator = metadata.get('operator', '')

    factor_errors, factor_info = check_s3_factors(factors)
    level_errors = check_level_consistency(constraints, factor_info)
    coverage_errors = check_s3_coverage(factor_info, constraints)
    sampling_errors = check_sampling_config(sampling_config)
    size_warnings = check_cartesian_size(factor_info, sampling_config)

    n_factors = len(factor_info)
    max_level = max((v.get('level', 0) for v in factor_info.values()), default=0)

    results = [
        ('s3 因子字段', factor_errors, []),
        ('层级一致性', level_errors, []),
        ('覆盖完整性', coverage_errors, []),
        ('采样配置', sampling_errors, []),
        ('笛卡尔积规模', [], size_warnings),
    ]

    all_pass = print_summary(operator, n_factors, max_level, results)
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
