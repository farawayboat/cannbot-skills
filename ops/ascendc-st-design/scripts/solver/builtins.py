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
import random
from dataclasses import dataclass
from utils import generate_random_shape, get_default_value_range, generate_random_value_by_dtype

@dataclass
class TensorBuiltinContext:
    """封装 tensor 内置规则注册所需的上下文参数"""
    param_name: str
    param_data: dict
    factors: dict
    is_output: bool
    param_type: str
    explicit_constraints: dict
    builtin_rules: dict


@dataclass
class ArrayBuiltinContext:
    """数组类型内置规则注册上下文"""
    param_name: str
    param_data: dict
    factors: dict
    is_output: bool
    explicit_constraints: dict
    builtin_rules: dict


@dataclass
class ScalarBuiltinContext:
    """标量类型内置规则注册上下文"""
    param_name: str
    param_data: dict
    factors: dict
    param_type: str
    explicit_constraints: dict
    builtin_rules: dict


def register_builtin_rules(test_factors, intermediate_factors, explicit_constraints):
    builtin_rules = {}

    # 处理测试因子
    for param_name, param_data in test_factors.items():
        if not isinstance(param_data, dict):
            continue
        
        factors = param_data.get("factors", {})
        io_type = param_data.get("io_type", "input")
        param_type = param_data.get("type", "")
        is_output = io_type == "output"

        # 根据类型注册不同内置规则
        if param_type in ("aclTensor", "aclTensorList"):
            ctx = TensorBuiltinContext(
                param_name=param_name,
                param_data=param_data,
                factors=factors,
                is_output=is_output,
                param_type=param_type,
                explicit_constraints=explicit_constraints,
                builtin_rules=builtin_rules,
            )
            _register_tensor_builtins(ctx)
        elif param_type in ("aclIntArray", "aclFloatArray", "aclBoolArray", "aclScalarList"):
            ctx = ArrayBuiltinContext(
                param_name=param_name,
                param_data=param_data,
                factors=factors,
                is_output=is_output,
                explicit_constraints=explicit_constraints,
                builtin_rules=builtin_rules,
            )
            _register_array_builtins(ctx)
        elif param_type not in ("bool", "string") and not is_output:
            ctx = ScalarBuiltinContext(
                param_name=param_name,
                param_data=param_data,
                factors=factors,
                param_type=param_type,
                explicit_constraints=explicit_constraints,
                builtin_rules=builtin_rules,
            )
            _register_scalar_builtins(ctx)

    # 处理中间因子（深度已压到 3 层，完全合规）
    for _, data in intermediate_factors.items():
        attr_factors = data.get("factors", {})
        if not isinstance(attr_factors, dict):
            continue
        for attr_key in attr_factors:
            if attr_key not in explicit_constraints and attr_key not in builtin_rules:
                pass

    return builtin_rules


def _register_tensor_builtins(ctx: TensorBuiltinContext):
    """注册张量相关的内置推导规则"""
    shape_key = f"{ctx.param_name}.shape"
    dim_key = f"{ctx.param_name}.dimensions"
    vr_key = f"{ctx.param_name}.value_range"

    if shape_key not in ctx.explicit_constraints:
        if dim_key in ctx.factors or dim_key in ctx.explicit_constraints:
            ctx.builtin_rules[shape_key] = {
                "sources": [dim_key],
                "target": shape_key,
                "rule": "IMPL-SHAPE",
            }

    if ctx.param_type == "aclTensorList":
        len_key = f"{ctx.param_name}.length"
        lr_key = f"{ctx.param_name}.length_ranges"
        if lr_key in ctx.factors or lr_key in ctx.explicit_constraints:
            if len_key not in ctx.explicit_constraints:
                ctx.builtin_rules[len_key] = {
                    "sources": [lr_key],
                    "target": len_key,
                    "rule": "IMPL-LENGTH",
                }

        sl_key = f"{ctx.param_name}.shape_list"
        if sl_key not in ctx.explicit_constraints and len_key in ctx.builtin_rules:
            ctx.builtin_rules[sl_key] = {
                "sources": [dim_key, len_key] if dim_key in ctx.factors else [len_key],
                "target": sl_key,
                "rule": "IMPL-SHAPE-LIST",
            }

    if not ctx.is_output and vr_key not in ctx.explicit_constraints:
        dtype_key = f"{ctx.param_name}.dtype"
        if dtype_key in ctx.factors or dtype_key in ctx.explicit_constraints:
            ctx.builtin_rules[vr_key] = {
                "sources": [dtype_key],
                "target": vr_key,
                "rule": "IMPL-RANGE",
            }


def _register_array_builtins(ctx: ArrayBuiltinContext):
    len_key = f"{ctx.param_name}.length"
    lr_key = f"{ctx.param_name}.length_ranges"
    vr_key = f"{ctx.param_name}.value_range"
    val_key = f"{ctx.param_name}.value"
    dtype_key = f"{ctx.param_name}.dtype"

    if lr_key in ctx.factors or lr_key in ctx.explicit_constraints:
        if len_key not in ctx.explicit_constraints:
            ctx.builtin_rules[len_key] = {
                "sources": [lr_key],
                "target": len_key,
                "rule": "IMPL-LENGTH",
            }

    if not ctx.is_output and vr_key not in ctx.explicit_constraints:
        if dtype_key in ctx.factors or dtype_key in ctx.explicit_constraints:
            ctx.builtin_rules[vr_key] = {
                "sources": [dtype_key],
                "target": vr_key,
                "rule": "IMPL-RANGE",
            }

    if not ctx.is_output and val_key not in ctx.explicit_constraints:
        has_length = len_key in ctx.builtin_rules or len_key in ctx.explicit_constraints
        has_vr = vr_key in ctx.builtin_rules or vr_key in ctx.explicit_constraints
        if has_length and has_vr:
            ctx.builtin_rules[val_key] = {
                "sources": [len_key, vr_key, dtype_key] if dtype_key in ctx.factors else [len_key, vr_key],
                "target": val_key,
                "rule": "IMPL-ARRAY-VALUE",
            }


def _register_scalar_builtins(ctx: ScalarBuiltinContext):
    vr_key = f"{ctx.param_name}.value_range"
    val_key = f"{ctx.param_name}.value"
    dtype_key = f"{ctx.param_name}.dtype"

    if vr_key not in ctx.explicit_constraints and vr_key not in ctx.factors:
        if dtype_key in ctx.factors or dtype_key in ctx.explicit_constraints:
            ctx.builtin_rules[vr_key] = {
                "sources": [dtype_key],
                "target": vr_key,
                "rule": "IMPL-RANGE",
            }

    if val_key not in ctx.explicit_constraints and val_key not in ctx.factors:
        has_vr = vr_key in ctx.builtin_rules or vr_key in ctx.explicit_constraints
        if has_vr:
            sources = [vr_key]
            if dtype_key in ctx.factors:
                sources.append(dtype_key)
            ctx.builtin_rules[val_key] = {
                "sources": sources,
                "target": val_key,
                "rule": "IMPL-SCALAR-VALUE",
            }


def solve_builtin(rule_info, context, test_factors):
    rule = rule_info["rule"]
    target = rule_info["target"]
    sources = rule_info["sources"]

    source_values = [context.get(s) for s in sources]
    if any(v is None for v in source_values):
        return None

    if rule == "IMPL-SHAPE":
        return _solve_impl_shape(source_values, context, target)
    elif rule == "IMPL-RANGE":
        return _solve_impl_range(source_values, context, target, test_factors)
    elif rule == "IMPL-LENGTH":
        return _solve_impl_length(source_values, context, target)
    elif rule == "IMPL-SHAPE-LIST":
        return _solve_impl_shape_list(source_values, context, target)
    elif rule == "IMPL-ARRAY-VALUE":
        return _solve_impl_array_value(source_values, context, target)
    elif rule == "IMPL-SCALAR-VALUE":
        return _solve_impl_scalar_value(source_values, context, target)
    return None


def _solve_impl_shape(source_values, context, target):
    dimensions = source_values[0]
    if isinstance(dimensions, int) and dimensions > 0:
        return generate_random_shape(dimensions)
    return None


def _solve_impl_range(source_values, context, target, test_factors):
    dtype = source_values[0]
    if dtype is None:
        return None
    param_name = target.split(".")[0]
    param_data = test_factors.get(param_name, {})
    factors = param_data.get("factors", {})

    key = f"{param_name}.value_range_{dtype}"
    if key in factors:
        return factors[key]

    key = f"{param_name}.value_range"
    if key in factors:
        return factors[key]

    return get_default_value_range(dtype)


def _solve_impl_length(source_values, context, target):
    length_ranges = source_values[0]
    if not isinstance(length_ranges, list) or not length_ranges:
        return None
    if isinstance(length_ranges[0], list):
        selected_range = random.choice(length_ranges)
        return random.randint(int(selected_range[0]), int(selected_range[1]))
    return random.randint(int(length_ranges[0]), int(length_ranges[1]))


def _solve_impl_shape_list(source_values, context, target):
    length_val = source_values[0]
    dimensions_val = source_values[1] if len(source_values) > 1 else None
    if not isinstance(length_val, int):
        return None
    if length_val == 0:
        return []
    if dimensions_val is not None and isinstance(dimensions_val, int) and dimensions_val > 0:
        from solver.shapes import generate_broadcast_compatible_shapes
        return generate_broadcast_compatible_shapes(dimensions_val, length_val)
    return None


def _select_range(value_range):
    if not isinstance(value_range, list) or len(value_range) == 0:
        return None
    if isinstance(value_range[0], list):
        return random.choice(value_range)
    if len(value_range) == 2:
        return value_range
    return None


def _solve_impl_array_value(source_values, context, target):
    length_val = source_values[0]
    value_range = source_values[1]
    dtype_value = source_values[2] if len(source_values) > 2 else "int64"

    if not isinstance(length_val, int):
        return None

    selected = _select_range(value_range)
    if selected is None:
        return None

    return [generate_random_value_by_dtype(dtype_value, selected) for _ in range(length_val)]


def _solve_impl_scalar_value(source_values, context, target):
    value_range = source_values[0]
    dtype_value = source_values[1] if len(source_values) > 1 else "int64"

    selected = _select_range(value_range)
    if selected is None:
        return None

    return generate_random_value_by_dtype(dtype_value, selected)
