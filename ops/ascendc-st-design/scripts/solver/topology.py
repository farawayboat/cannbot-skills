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
import logging
from collections import defaultdict, deque


# Copyright (c) 2025 All Rights Reserved.
# -----------------------------------------------------

def build_topology(explicit_constraints, builtin_rules, all_factors, intermediate_factors):
    """构建因子依赖拓扑图，返回锚点、推导顺序和中间因子集合"""
    in_degree, graph = _build_dependency_graph(explicit_constraints, builtin_rules, all_factors)
    order = _topological_sort(in_degree, graph, all_factors)
    _check_cycles(graph, order, all_factors)
    levels, level_map = _compute_factor_levels(order, explicit_constraints, builtin_rules)
    intermediate_set = _collect_intermediate_factors(intermediate_factors)
    all_anchors, derivation_order = _build_derivation_order(levels, intermediate_set, explicit_constraints, builtin_rules)
    
    return all_anchors, derivation_order, intermediate_set

def _build_dependency_graph(explicit_constraints, builtin_rules, all_factors):
    """构建依赖图和入度表"""
    in_degree = defaultdict(int)
    graph = defaultdict(list)
    all_known = set(all_factors)

    for factor in all_known:
        in_degree[factor] = 0

    _add_explicit_edges(explicit_constraints, graph, in_degree, all_known)
    _add_builtin_edges(builtin_rules, graph, in_degree, all_known)

    return in_degree, graph

def _add_explicit_edges(explicit_constraints, graph, in_degree, all_known):
    """添加显式约束的依赖边"""
    for target, rule_info in explicit_constraints.items():
        for source in rule_info["sources"]:
            if source not in all_known:
                logging.warning(f"@solves('{target}') references unknown source '%s', ignoring edge", source)
                continue
            graph[source].append(target)
            in_degree[target] += 1

def _add_builtin_edges(builtin_rules, graph, in_degree, all_known):
    """添加内置规则的依赖边"""
    for target, rule_info in builtin_rules.items():
        for source in rule_info["sources"]:
            if source in all_known:
                graph[source].append(target)
                in_degree[target] += 1

def _topological_sort(in_degree, graph, all_factors):
    """拓扑排序得到执行顺序"""
    queue = deque()
    for factor in all_factors:
        if in_degree.get(factor, 0) == 0:
            queue.append(factor)

    order = []
    while queue:
        node = queue.popleft()
        order.append(node)
        for neighbor in graph.get(node, []):
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)
    return order

def _check_cycles(graph, order, all_factors):
    """检测依赖环并抛出异常"""
    remaining = [f for f in all_factors if f not in set(order)]
    if not remaining:
        return

    cycle_members = _find_cycles(graph, remaining)
    if not cycle_members:
        return

    error_msg = "Cycle detected in factor dependency graph:\n"
    for cycle in cycle_members:
        cycle_str = " -> ".join(cycle + [cycle[0]])
        error_msg += f"  {cycle_str}\n"

    error_msg += "\nSuggested fixes:\n"
    error_msg += "  Remove one @solves from the cycle to break it.\n"
    error_msg += "  See constraint-writing-guide.md §2 for priority rules."
    raise ValueError(error_msg)

def _find_cycles(graph, remaining):
    """从剩余节点中查找所有环"""
    visited = set()
    cycle_members = []
    remaining_set = set(remaining)

    for f in remaining:
        if f in visited:
            continue
        path = set()
        current = f
        while current and current not in path:
            path.add(current)
            next_nodes = [n for n in graph.get(current, []) if n in remaining_set]
            current = next_nodes[0] if next_nodes else None
        if not (current and current in path):
            continue
        cycle = _extract_cycle(graph, current, remaining_set, visited)
        cycle_members.append(cycle)
    return cycle_members

def _extract_cycle(graph, start, remaining_set, visited):
    """提取单个环路径"""
    cycle = []
    current = start
    while True:
        cycle.append(current)
        visited.add(current)
        next_nodes = [n for n in graph.get(current, []) if n in remaining_set and n not in visited]
        if not next_nodes:
            break
        current = next_nodes[0]
        if current == start:
            break
    return cycle

def _compute_factor_levels(order, explicit_constraints, builtin_rules):
    """计算每个因子的层级（用于分层执行）"""
    levels = {}
    level_map = {}
    for factor in order:
        max_parent_level = -1
        for source in _get_sources(factor, explicit_constraints, builtin_rules):
            if source in level_map:
                max_parent_level = max(max_parent_level, level_map[source])
        my_level = max_parent_level + 1
        level_map[factor] = my_level
        levels.setdefault(my_level, []).append(factor)
    return levels, level_map

def _collect_intermediate_factors(intermediate_factors):
    """收集所有中间因子"""
    intermediate_set = set()
    for name, data in intermediate_factors.items():
        attr_names = data.get("factors", {})
        if isinstance(attr_names, dict):
            for attr_key in attr_names:
                intermediate_set.add(attr_key)
            has_value = any(k.endswith('.value') for k in attr_names)
            has_range = any(k.endswith('.value_range') for k in attr_names)
            if has_range and not has_value:
                intermediate_set.add(f"{name}.value")
        else:
            intermediate_set.add(f"{name}.value")
    return intermediate_set

def _build_derivation_order(levels, intermediate_set, explicit_constraints, builtin_rules):
    """构建最终的推导顺序和锚点列表"""
    derivation_order = {}
    for level_idx in sorted(levels.keys()):
        level_factors = levels[level_idx]
        factor_list = []
        if level_idx == 0:
            pure_intermediates, param_anchors, factor_list = _classify_level0_factors(
                level_factors, intermediate_set, explicit_constraints, builtin_rules
            )
            if pure_intermediates:
                derivation_order[f"level_{level_idx}_intermediate"] = pure_intermediates
            if param_anchors:
                derivation_order[f"level_{level_idx}_anchors"] = param_anchors
        else:
            factor_list = level_factors
        if factor_list:
            derivation_order[f"level_{level_idx}"] = factor_list

    all_anchors = []
    for key in sorted(derivation_order.keys()):
        if "_intermediate" in key or "_anchors" in key:
            all_anchors.extend(derivation_order[key])
    return all_anchors, derivation_order

def _classify_level0_factors(level_factors, intermediate_set, explicit_constraints, builtin_rules):
    """对0级因子分类：纯中间因子、参数锚点、普通因子"""
    pure_intermediates = []
    param_anchors = []
    factor_list = []
    for f in level_factors:
        if f in intermediate_set and f not in explicit_constraints:
            pure_intermediates.append(f)
        elif f not in explicit_constraints and f not in builtin_rules:
            param_anchors.append(f)
        else:
            factor_list.append(f)
    return pure_intermediates, param_anchors, factor_list

def _get_sources(factor, explicit_constraints, builtin_rules):
    """获取一个因子的所有来源依赖"""
    sources = []
    if factor in explicit_constraints:
        sources.extend(explicit_constraints[factor]["sources"])
    if factor in builtin_rules:
        sources.extend(builtin_rules[factor]["sources"])
    return sources


def _get_sources(factor, explicit_constraints, builtin_rules):
    if factor in explicit_constraints:
        return explicit_constraints[factor]["sources"]
    if factor in builtin_rules:
        return builtin_rules[factor]["sources"]
    return []
