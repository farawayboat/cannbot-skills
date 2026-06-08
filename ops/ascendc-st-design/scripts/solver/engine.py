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
import sys
import os
import csv
import random
import logging
import math
import hashlib
from collections import defaultdict
from itertools import product as itertools_product
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from solver.registry import (
    Candidates,
    SKIP,
    NOT_APPLICABLE,
    ConstraintRegistry,
    solves,
    get_active_registry,
    set_active_registry,
)
from solver.topology import build_topology
from solver.builtins import register_builtin_rules, solve_builtin
from solver.contracts import validate_factor, is_exist_false
from solver.tags import get_and_reset_tags, tag


class FactorValueEngine:
    MAX_EXPANSION_PER_FACTOR = 128
    MAX_TOTAL_COMBINATIONS = 100000

    def __init__(self, max_expansion=128, max_total=100000, seed=None):
        self.max_expansion = max_expansion
        self.max_total = max_total
        self.seed = seed
        self.test_factors = {}
        self.intermediate = {}
        self.constraints = {}
        self.builtin_rules = {}
        self.topology_order = {}
        self.anchors = []
        self.intermediate_factors = set()
        self._solve_failures = {}

    def load(self, test_factors_path, constraints_path=None):
        with open(test_factors_path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f)

        self.intermediate = raw.pop("intermediate", {})
        self.test_factors = raw

        registry = ConstraintRegistry()
        set_active_registry(registry)

        if constraints_path and os.path.exists(constraints_path):
            constraint_globals = {
                "solves": solves,
                "Candidates": Candidates,
                "SKIP": SKIP,
                "NOT_APPLICABLE": NOT_APPLICABLE,
                "tag": tag,
            }
            scripts_dir = os.path.dirname(os.path.abspath(__file__))
            solver_dir = os.path.join(scripts_dir, "solver")
            constraint_globals["__solver_dir__"] = solver_dir

            with open(constraints_path, "r", encoding="utf-8") as f:
                code = f.read()

            exec(compile(code, constraints_path, "exec"), constraint_globals)

        self.constraints = registry.get_all()

        self.builtin_rules = register_builtin_rules(
            self.test_factors, self.intermediate, self.constraints
        )

        all_factors = self._collect_all_factors()
        self.anchors, self.topology_order, self.intermediate_factors = build_topology(
            self.constraints,
            self.builtin_rules,
            all_factors,
            self.intermediate,
        )

    def get_factor_domain(self, factor_name):
        parts = factor_name.split(".")
        if len(parts) != 2:
            return []

        param_name, attr = parts

        # 检查中间因子
        for _, data in self.intermediate.items():
            attr_factors = data.get("factors", {})
            if not isinstance(attr_factors, dict):
                continue
            if factor_name not in attr_factors:
                continue
        
            domain = attr_factors[factor_name]
            return domain if isinstance(domain, list) else [domain]

        # 检查测试因子
        param_data = self.test_factors.get(param_name)
        if param_data is None:
            return []
        factors = param_data.get("factors", {})

        # 精确匹配
        exact_key = factor_name
        if exact_key in factors:
            domain = factors[exact_key]
            return domain if isinstance(domain, list) else [domain]

        # ====================== 关键修复：把这段抽出去 ======================
        # 处理 value
        if attr == "value":
            return self._handle_value_domain(factors, param_name)

        # 处理 value_range
        if attr == "value_range":
            return self._handle_value_range_domain(factors, param_name)

        return []

    def solve(self, max_cases=10000):
        if self.seed is not None:
            random.seed(self.seed)

        anchor_combos = self._generate_anchor_combinations()
        if not anchor_combos:
            anchor_combos = [{}]

        sorted_keys = sorted(
            self.topology_order.keys(),
            key=lambda k: (
                int(k.replace("level_", "").split("_")[0]),
                0 if "intermediate" in k else (1 if "anchors" in k else 2),
            ),
        )

        for level_key in sorted_keys:
            level_factors = self.topology_order[level_key]
            for factor in level_factors:
                anchor_combos = self._solve_factor(anchor_combos, factor)

        self._report_satisfaction(anchor_combos)

        cases = self._clean_nan_cases(anchor_combos)

        cases = self._exclude_intermediate_factors(cases)
        return cases[:max_cases]
    
    @staticmethod
    def save_to_csv(cases, output_path):
        if not cases:
            return

        all_factors = set()
        for case in cases:
            all_factors.update(case.keys())
        sorted_factors = sorted(all_factors)

        def format_value(v):
            if isinstance(v, list):
                return str(v)
            if isinstance(v, float):
                if v != v:
                    return "'nan'"
                elif v == float("inf"):
                    return "'inf'"
                elif v == float("-inf"):
                    return "'-inf'"
            return v

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=sorted_factors)
            writer.writeheader()
            for case in cases:
                formatted_case = {k: format_value(v) for k, v in case.items()}
                writer.writerow(formatted_case)

    def generate_topology_report(self, output_path=None):
        lines = []
        lines.append("# Factor Dependency Topology\n")
        lines.append("## Solve Order\n")

        sorted_keys = sorted(
            self.topology_order.keys(),
            key=lambda k: (
                int(k.replace("level_", "").split("_")[0]),
                0 if "intermediate" in level_key else (1 if "anchors" in level_key else 2),
            ),
        )

        for level_key in sorted_keys:
            level_factors = self.topology_order[level_key]
            self._add_level_to_report(lines, level_key, level_factors)

        # 覆盖率统计
        lines.append("\n## Factor Coverage\n")
        explicit_count = len(self.constraints)
        builtin_count = len(self.builtin_rules)
        anchor_count = len(self.anchors)
        all_known = self._collect_all_factors()
        total = len(all_known)
        intermediate_count = len(self.intermediate_factors)

        lines.append(f"- Total factors: {total} (including {intermediate_count} intermediate)")
        lines.append(f"- Anchor factors: {anchor_count}")
        lines.append(f"- Explicit constraint coverage: {explicit_count}")
        lines.append(f"- Built-in derivation coverage: {builtin_count}")

        uncovered = all_known - set(self.constraints.keys()) - set(self.builtin_rules.keys()) - set(self.anchors)
        lines.append(f"- Uncovered factors: {len(uncovered)}")
        if uncovered:
            for f in sorted(uncovered):
                lines.append(f"  - `{f}`")

        report = "\n".join(lines)
        if output_path:
            os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(report)
        return report
    
    def solve_one(self, partial_assignment, max_attempts=3):
        target_hash = int(
            hashlib.sha256(
                str(sorted(partial_assignment.items())).encode()
            ).hexdigest()[:8], 16
        )

        sorted_keys = sorted(
            self.topology_order.keys(),
            key=lambda k: (
                int(k.replace("level_", "").split("_")[0]),
                0 if "intermediate" in k else (1 if "anchors" in k else 2),
            ),
        )

        for attempt in range(max_attempts):
            random.seed((self.seed or 0) + attempt + target_hash)
            get_and_reset_tags()
            combo = dict(partial_assignment)
            success = True

            for level_key in sorted_keys:
                for factor in self.topology_order[level_key]:
                    if factor in combo:
                        continue
                    result = self._solve_single_factor_value(factor, combo)
                    if result is SKIP:
                        combo[factor] = SKIP
                        continue
                    if result is NOT_APPLICABLE:
                        combo[factor] = None
                        continue
                    if result is None:
                        success = False
                        break
                    combo[factor] = result
                if not success:
                    break

            if success:
                tags = get_and_reset_tags()
                combo.update(tags)
                combo = self._exclude_intermediate_factors_single(combo)
                return combo

        return None
    
    def _add_level_to_report(self, lines, level_key, level_factors):
        if "intermediate" in level_key:
            lines.append(f"**{level_key} (pure anchor intermediate):**")
            for f in level_factors:
                domain = self.get_factor_domain(f)
                lines.append(f"  - `{f}`  [domain: {domain}]")
        elif "anchors" in level_key:
            lines.append(f"\n**{level_key} (anchor factors):**")
            for f in level_factors:
                domain = self.get_factor_domain(f)
                lines.append(f"  - `{f}`  [domain: {domain}]")
        else:
            lines.append(f"\n**{level_key}:**")
            for f in level_factors:
                sources = self._get_factor_sources(f)
                solver_type = self._get_solver_type(f)
                if sources:
                    lines.append(f"  - `{f}`  <- [{', '.join(sources)}]  ({solver_type})")
                else:
                    lines.append(f"  - `{f}`  ({solver_type})")

    def _handle_value_domain(self, factors, param_name):
        for key in factors:
            if key.startswith(f"{param_name}.value_range"):
                return []
        return []

    def _handle_value_range_domain(self, factors, param_name):
        for key in factors:
            if not key.startswith(f"{param_name}.value_range"):
                continue
            domain = factors[key]
            return domain if isinstance(domain, list) else [domain]
        return []
    
    def _collect_all_factors(self):
        factors = set()
        for _, param_data in self.test_factors.items():
            if not isinstance(param_data, dict):
                continue
            param_factors = param_data.get("factors", {})
            for key in param_factors:
                factors.add(key)

        for name, data in self.intermediate.items():
            attr_factors = data.get("factors", {})
            if isinstance(attr_factors, dict):
                for key in attr_factors:
                    factors.add(key)
                has_value = any(k.endswith('.value') for k in attr_factors)
                has_range = any(k.endswith('.value_range') for k in attr_factors)
                if has_range and not has_value:
                    factors.add(f"{name}.value")
            else:
                factors.add(f"{name}.value")

        for target in self.constraints:
            factors.add(target)
            for source in self.constraints[target]["sources"]:
                factors.add(source)

        for target in self.builtin_rules:
            factors.add(target)
            for source in self.builtin_rules[target]["sources"]:
                factors.add(source)

        return factors

    def _generate_anchor_combinations(self):
        trivial_defaults = {}
        anchor_domains = {}
        for anchor in self.anchors:
            domain = self.get_factor_domain(anchor)
            if domain:
                if len(domain) == 1:
                    trivial_defaults[anchor] = domain[0]
                else:
                    anchor_domains[anchor] = domain

        if not anchor_domains:
            base = dict(trivial_defaults)
            return [base] if base else [{}]

        total_product = 1
        overflow = False
        for domain in anchor_domains.values():
            total_product *= len(domain)
            if total_product > self.max_total:
                overflow = True
                break

        if not overflow and total_product <= 100000:
            logging.warning(
                "anchor expansion: full mode, %d effective anchors, %d trivial, total=%d",
                len(anchor_domains),
                len(trivial_defaults),
                total_product
            )
            return self._full_expansion(anchor_domains, trivial_defaults)
        else:
            target_count = self.max_total
            logging.info(
                "anchor expansion: lazy sampling mode, %d effective anchors, %d trivial, target=%d",
                len(anchor_domains),
                len(trivial_defaults),
                target_count
            )
            return self._lazy_sampling(
                anchor_domains, trivial_defaults, target_count
            )

    @staticmethod
    def _full_expansion(anchor_domains, trivial_defaults):
        anchor_names = list(anchor_domains.keys())
        all_combinations = list(
            itertools_product(*[anchor_domains[a] for a in anchor_names])
        )
        combinations = []
        for combo in all_combinations:
            case = dict(trivial_defaults)
            for i, anchor in enumerate(anchor_names):
                case[anchor] = combo[i]
            combinations.append(case)
        return combinations

    def _lazy_sampling(self, anchor_domains, trivial_defaults, target_count):
        """大规模场景：随机采样（避免OOM）"""
        if self.seed is not None:
            random.seed(self.seed)
        anchor_names = list(anchor_domains.keys())
        combinations = []
        seen = set()
        max_attempts = target_count * 20
        attempts = 0

        while len(combinations) < target_count and attempts < max_attempts:
            case = dict(trivial_defaults)
            for name in anchor_names:
                case[name] = random.choice(anchor_domains[name])

            key_parts = []
            for a in anchor_names:
                v = case.get(a)
                key_parts.append(tuple(v) if isinstance(v, list) else v)
            key = tuple(key_parts)
            if key not in seen:
                seen.add(key)
                combinations.append(case)
            attempts += 1

        if len(combinations) < target_count:
            logging.warning(
                "lazy sampling: only got %d/%d unique combinations after %d attempts",
                len(combinations),
                target_count,
                max_attempts
            )

        return combinations

    def _solve_factor(self, combinations, factor):
        if factor in self.constraints:
            return self._solve_explicit(combinations, factor)
        elif factor in self.builtin_rules:
            return self._solve_builtin_factor(combinations, factor)
        else:
            return self._solve_from_domain(combinations, factor)

    def _solve_explicit(self, combinations, factor):
        func_info = self.constraints[factor]
        func = func_info["function"]
        source_names = func_info["sources"]

        new_combos = []
        solve_failures = 0
        solve_total = 0
        contract_failures = 0

        for combo in combinations:
            # 不需要处理的情况直接跳过
            if factor in combo or any(s not in combo for s in source_names):
                new_combos.append(combo)
                continue

            source_values = [combo.get(s) for s in source_names]
            solve_total += 1

            # 执行求解 + 结果处理（抽成函数，大幅降圈复杂度）
            result, case_tags, success = self._try_solve_func(
                func, source_values, factor
            )
            if not success:
                solve_failures += 1
                continue

            # 处理结果（抽成函数）
            self._process_solve_result(
                combo, factor, result, case_tags,
                new_combos, contract_failures
            )

        # 后处理
        new_combos = self._trim_combinations(new_combos)
        self._log_solve_stats(factor, solve_failures, solve_total, contract_failures)

        return new_combos
    
    def _try_solve_func(self, func, source_values, factor):
        try:
            result = func(*source_values)
            case_tags = get_and_reset_tags()
            return result, case_tags, True
        except AssertionError:
            return None, None, False
        except Exception as e:
            logging.warning(f"{factor} solve failed: %s", e)
            return None, None, False
        
    def _process_solve_result(self, combo, factor, result, case_tags, new_combos, contract_failures):
        if result is SKIP:
            combo.update(case_tags)
            new_combos.append(combo)
        elif result is NOT_APPLICABLE:
            new_combo = dict(combo)
            new_combo.update(case_tags)
            new_combo[factor] = None
            new_combos.append(new_combo)
        elif isinstance(result, Candidates):
            self._process_candidates(
                combo, factor, result, case_tags, new_combos, contract_failures
            )
        else:
            self._process_single_value(
                combo, factor, result, case_tags, new_combos, contract_failures
            )
    
    def _process_candidates(self, combo, factor, result, case_tags, new_combos, contract_failures):
        valid_candidates = []
        for value in result:
            ok, msg = validate_factor(factor, value, combo)
            if ok:
                valid_candidates.append(value)
            elif contract_failures < 3:
                contract_failures += 1
                logging.warning(f"{factor} value violates type contract: %s", msg)

        if not valid_candidates:
            return

        candidates = valid_candidates
        if len(candidates) > self.max_expansion:
            random.seed(self.seed)
            candidates = random.sample(candidates, self.max_expansion)

        for value in candidates:
            new_combo = dict(combo)
            new_combo.update(case_tags)
            new_combo[factor] = value
            new_combos.append(new_combo)
    
    def _process_single_value(self, combo, factor, result, case_tags, new_combos, contract_failures):
        ok, msg = validate_factor(factor, result, combo)
        if not ok:
            contract_failures += 1
            if contract_failures <= 3:
                logging.warning(f"{factor} value violates type contract: %s", msg)
            return

        new_combo = dict(combo)
        new_combo.update(case_tags)
        new_combo[factor] = result
        new_combos.append(new_combo)
    
    def _trim_combinations(self, new_combos):
        if len(new_combos) > self.max_total:
            random.seed(self.seed)
            new_combos = random.sample(new_combos, self.max_total)
        return new_combos

    def _log_solve_stats(self, factor, solve_failures, solve_total, contract_failures):
        if solve_failures > 0:
            self._solve_failures[factor] = (solve_failures, solve_total)
            logging.info(f"{factor}: {solve_failures}/{solve_total} combinations skipped (assert/exception)")

        if contract_failures > 0:
            logging.info(f"{factor}: {contract_failures}/{solve_total} combinations dropped (type contract violation)")

    def _solve_builtin_factor(self, combinations, factor):
        rule_info = self.builtin_rules[factor]

        new_combos = []
        contract_failures = 0
        for combo in combinations:
            if factor in combo:
                new_combos.append(combo)
                continue

            # 核心求解逻辑（扁平化，无深度超标）
            result = solve_builtin(rule_info, combo, self.test_factors)
            if result is not None:
                contract_failures = self._process_builtin_result(
                    combo, factor, result, new_combos, contract_failures
                )
                continue

            # 无结果时从 domain 取值
            domain = self.get_factor_domain(factor)
            if domain:
                new_combo = dict(combo)
                new_combo[factor] = random.choice(domain)
                new_combos.append(new_combo)
            else:
                new_combos.append(combo)

        if contract_failures > 0:
            logging.warning(
                "[CONTRACT] %s (builtin): %s combinations dropped (type contract violation)",
                factor,
                contract_failures
            )

        return new_combos
    
    def _process_builtin_result(self, combo, factor, result, new_combos, contract_failures):
        ok, msg = validate_factor(factor, result, combo)
        if not ok:
            contract_failures += 1
            if contract_failures <= 3:
                logging.warning(
                    "[CONTRACT] %s (builtin) value violates type contract: %s",
                    factor,
                    msg
                )
        else:
            new_combo = dict(combo)
            new_combo[factor] = result
            new_combos.append(new_combo)
        return contract_failures

    def _solve_from_domain(self, combinations, factor):
        domain = self.get_factor_domain(factor)
        if domain:
            new_combos = []
            for combo in combinations:
                if factor in combo:
                    new_combos.append(combo)
                    continue

                if self.seed is not None:
                    random.seed(self.seed + hash(combo.get("self.dtype", "")) if combo else self.seed)

                value = random.choice(domain)
                new_combo = dict(combo)
                new_combo[factor] = value
                new_combos.append(new_combo)

            return new_combos

        ranges = self._get_intermediate_value_range(factor)
        if ranges is not None:
            return self._solve_from_value_range(combinations, factor, ranges)

        return combinations

    def _get_intermediate_value_range(self, factor):
        if not factor.endswith('.value'):
            return None
        param_name = factor.rsplit('.', 1)[0]
        if param_name not in self.intermediate:
            return None
        attr_factors = self.intermediate[param_name].get("factors", {})
        if not isinstance(attr_factors, dict):
            return None
        range_key = f"{param_name}.value_range"
        if range_key not in attr_factors:
            return None
        return attr_factors[range_key]

    @staticmethod
    def _solve_from_value_range(combinations, factor, ranges):
        if not ranges:
            return combinations
        if not isinstance(ranges[0], list):
            ranges = [ranges]

        new_combos = []
        for combo in combinations:
            if factor in combo:
                new_combos.append(combo)
                continue

            lo, hi = random.choice(ranges)
            lo, hi = int(lo), int(hi)
            if lo == hi:
                value = lo
            else:
                value = random.randint(lo, hi)

            new_combo = dict(combo)
            new_combo[factor] = value
            new_combos.append(new_combo)

        return new_combos

    def _exclude_intermediate_factors(self, cases):
        excluded = []
        for case in cases:
            filtered = {}
            for k, v in case.items():
                if k in self.intermediate_factors:
                    filtered[f"_tag_{k}"] = v
                else:
                    filtered[k] = v
            excluded.append(filtered)
        return excluded

    @staticmethod
    def _clean_nan_cases(cases):
        """
        清洗含非法 NaN/None 的用例（exist-aware）。
        必须在 _exclude_intermediate_factors 之前调用，
        以确保 .exist 因子仍在 combo 中可查。
        """
        if not cases:
            return cases

        clean_cases = []
        nan_stats = {}

        for case in cases:
            has_invalid_nan = False
            for k, v in case.items():
                is_nan = (v is None) or (isinstance(v, float) and math.isnan(v))
                if not is_nan:
                    continue

                if is_exist_false(k, case):
                    continue

                nan_stats[k] = nan_stats.get(k, 0) + 1
                has_invalid_nan = True

            if not has_invalid_nan:
                clean_cases.append(case)

        dropped = len(cases) - len(clean_cases)
        if dropped > 0:
            logging.warning(
                "\n[WARN] %d/%d cases contain invalid NaN/None values (dropped):",
                dropped,
                len(cases)
            )
            for k, count in sorted(nan_stats.items(), key=lambda x: -x[1])[:10]:
                logging.warning("  %s: %s", k, count)
        elif nan_stats:
            logging.info(
                "\n[INFO] %d factors have NaN values (all from optional params with exist=False, OK)",
                len(nan_stats)
            )

        return clean_cases

    def _report_satisfaction(self, cases):
        logging.info("\n" + "=" * 60)
        logging.info("Constraint satisfaction report")
        logging.info("=" * 60)

        for factor, func_info in self.constraints.items():
            func = func_info["function"]
            sources = func_info["sources"]

            # 计算主覆盖率
            satisfied, total = self._calc_constraint_satisfaction(func, sources, cases)

            rate = satisfied / total * 100 if total > 0 else 0
            status = "OK" if rate >= 95 else ("WARN" if rate >= 50 else "FAIL")
            coverage_note = ""

            # 低覆盖率时做样本校验（抽成方法，降低嵌套深度）
            if total > 0 and rate < 50:
                status, coverage_note = self._check_random_function_coverage(
                    func, sources, cases, total
                )

            logging.info("  [%s] %s: %.1f%% (%d/%d)%s",
                        status, factor, rate, satisfied, total, coverage_note)

        if self._solve_failures:
            logging.info("\nSolve failure stats:")
            for factor, (failures, total) in self._solve_failures.items():
                logging.info("  [SKIP] %s: %s/%s skipped (assert/exception)",
                            factor, failures, total)

        logging.info("=" * 60)
    
    def _calc_constraint_satisfaction(self, func, sources, cases):
        satisfied = 0
        total = 0
        for case in cases:
            if any(s not in case for s in sources):
                continue
            source_values = [case.get(s) for s in sources]
            total += 1
            try:
                result = func(*source_values)
                if result is SKIP or result is NOT_APPLICABLE:
                    satisfied += 1
                elif case.get(sources[-1]) == result:
                    satisfied += 1
            except Exception:
                continue
        return satisfied, total
    
    def _check_random_function_coverage(self, func, sources, cases, total):
        sample_satisfied = 0
        sample_total = min(20, total)
        checked = 0
        for case in cases:
            if checked >= sample_total:
                break
            if any(s not in case for s in sources):
                continue
            source_values = [case.get(s) for s in sources]
            checked += 1
            try:
                func(*source_values)
                sample_satisfied += 1
            except Exception:
                # 校验失败不计入，属于正常流程，不记录日志
                continue

        status = "OK"
        coverage_note = ""
        if sample_satisfied == sample_total:
            coverage_note = " (random function - constraints valid)"
        return status, coverage_note

    def _get_factor_sources(self, factor):
        if factor in self.constraints:
            return self.constraints[factor]["sources"]
        if factor in self.builtin_rules:
            return self.builtin_rules[factor]["sources"]
        return []

    def _get_solver_type(self, factor):
        if factor in self.constraints:
            func = self.constraints[factor]["function"]
            return f"@solves: {func.__name__}"
        if factor in self.builtin_rules:
            return f"built-in: {self.builtin_rules[factor]['rule']}"
        return "domain sampling"

    def _solve_single_factor_value(self, factor, combo):
        if factor in self.constraints:
            return self._solve_explicit_single(factor, combo)
        elif factor in self.builtin_rules:
            return self._solve_builtin_single(factor, combo)
        else:
            return self._solve_from_domain_single(factor)

    def _solve_explicit_single(self, factor, combo):
        func_info = self.constraints[factor]
        func = func_info["function"]
        sources = func_info["sources"]

        if any(s not in combo for s in sources):
            return None
        if any(combo.get(s) is SKIP for s in sources):
            return SKIP
        if any(combo.get(s) is None for s in sources):
            return NOT_APPLICABLE

        source_values = [combo.get(s) for s in sources]
        try:
            result = func(*source_values)
        except Exception:
            return None

        if result is SKIP:
            return SKIP
        if result is NOT_APPLICABLE:
            return NOT_APPLICABLE
        if isinstance(result, Candidates):
            candidates = [v for v in result if validate_factor(factor, v, combo)[0]]
            return random.choice(candidates) if candidates else None
        if validate_factor(factor, result, combo)[0]:
            return result
        return None

    def _solve_builtin_single(self, factor, combo):
        rule_info = self.builtin_rules[factor]
        sources = rule_info.get("sources", [])
        if any(combo.get(s) is SKIP for s in sources if s in combo):
            return SKIP
        if any(combo.get(s) is None for s in sources if s in combo):
            return NOT_APPLICABLE
        result = solve_builtin(rule_info, combo, self.test_factors)
        if result is not None and validate_factor(factor, result, combo)[0]:
            return result
        return None

    def _solve_from_domain_single(self, factor):
        domain = self.get_factor_domain(factor)
        if domain:
            return random.choice(domain)
        ranges = self._get_intermediate_value_range(factor)
        if ranges:
            if not isinstance(ranges[0], list):
                ranges = [ranges]
            lo, hi = random.choice(ranges)
            lo, hi = int(lo), int(hi)
            if lo == hi:
                return lo
            return random.randint(lo, hi)
        return None

    def _exclude_intermediate_factors_single(self, combo):
        filtered = {}
        for k, v in combo.items():
            if v is SKIP:
                continue
            if k in self.intermediate_factors:
                filtered[f"_tag_{k}"] = v
            else:
                filtered[k] = v
        return filtered
