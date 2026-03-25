"""Load extra_rules.json + parsed_info.json into ConstraintIR."""

from __future__ import annotations

import json
from typing import Any

from engine.constraint_ir import (
    ConstraintIR, InputDef, OutputDef, AttrDef, CodePathDef,
    RegisteredKey, ThresholdDef, NegativeOracle,
)


def load_ir(extra_rules: dict, parsed_info: dict) -> ConstraintIR:
    """Convert extra_rules dict + parsed_info dict into a ConstraintIR.

    Args:
        extra_rules: Loaded extra_rules.json content.
        parsed_info: Loaded parsed_info.json content.

    Returns:
        A populated ConstraintIR ready for FeasibleGenerator.
    """
    operator = parsed_info.get("name", "unknown_op")

    inputs = [
        InputDef(
            name=inp["name"],
            param_type=inp.get("param_type", "REQUIRED"),
            dtypes=inp.get("dtype", []),
            formats=inp.get("format", ["ND"]),
            position=idx,
        )
        for idx, inp in enumerate(parsed_info.get("inputs", []))
    ]
    outputs = [
        OutputDef(
            name=out["name"],
            dtypes=out.get("dtype", []),
            formats=out.get("format", ["ND"]),
            position=idx,
        )
        for idx, out in enumerate(parsed_info.get("outputs", []))
    ]
    attributes = [
        AttrDef(
            name=attr["name"],
            type=attr.get("type", "string"),
            default_value=attr.get("default_value"),
            allowed_values=attr.get("allowed_values"),
            is_dtype_enum=attr.get("is_dtype_enum", False),
        )
        for attr in parsed_info.get("attributes", [])
    ]

    # Global shape_propagation (applied to all code_paths that don't override)
    global_sp = extra_rules.get("shape_propagation", {})

    code_paths: list[CodePathDef] = []
    for cp in extra_rules.get("code_paths", []):
        code_paths.append(CodePathDef(
            id=cp["id"],
            description=cp.get("description", ""),
            source_ref=cp.get("source_ref", ""),
            fixed_attrs=cp.get("fixed_attrs", {}),
            param_space=cp.get("param_space", {}),
            shape_propagation=cp.get("shape_propagation", dict(global_sp)),
        ))

    # Registered keys — build from branches in code_paths
    registered_keys: list[RegisteredKey] = []
    seen_keys: set[int] = set()
    for cp in extra_rules.get("code_paths", []):
        for branch in cp.get("branches", []):
            key = branch.get("key")
            if key is not None and key not in seen_keys:
                seen_keys.add(key)
                registered_keys.append(RegisteredKey(
                    key=key, class_name=operator, file_ref="",
                    code_path=cp["id"], platform_tag=None, in_scope=True,
                ))
    for key in extra_rules.get("registered_keys", []):
        if isinstance(key, int) and key not in seen_keys:
            seen_keys.add(key)
            registered_keys.append(RegisteredKey(
                key=key, class_name=operator, file_ref="",
                code_path=None, platform_tag=None, in_scope=True,
            ))

    # Thresholds from code_paths
    thresholds: list[ThresholdDef] = []
    for cp in extra_rules.get("code_paths", []):
        for idx, th in enumerate(cp.get("thresholds", [])):
            thresholds.append(ThresholdDef(
                id=f"{cp['id']}_th_{idx}",
                applies_to=th.get("dim_semantics", f"inputs.x.shape.{th.get('dim', 'last')}"),
                value=th["value"],
                type=th["type"],
                code_path=cp["id"],
                source_ref=th.get("source", ""),
            ))

    # Negative oracles
    negative_oracles: list[NegativeOracle] = []
    for neg in extra_rules.get("negative_triggers", []):
        negative_oracles.append(NegativeOracle(
            id=neg.get("id", ""),
            expected_violation_id=neg.get("id", ""),
            mutation=neg,
            expected_error=neg.get("reason", ""),
        ))

    platforms = parsed_info.get("platforms", ["ascend950"])
    platform = platforms[0] if platforms else "ascend950"

    return ConstraintIR(
        operator=operator,
        platform=platform,
        ir_version="3.0.0",
        inputs=inputs,
        outputs=outputs,
        attributes=attributes,
        registered_keys=registered_keys,
        enum_constraints=[],
        conditional_constraints=[],
        shape_constraints=[],
        derived_fields=[],
        routing_rules=[],
        code_paths=code_paths,
        thresholds=thresholds,
        branch_key_rules=[],
        negative_oracles=negative_oracles,
        fact_provenance={},
        conflicts=[],
    )


def load_ir_from_files(extra_rules_path: str, parsed_info_path: str) -> ConstraintIR:
    """Convenience: load from file paths."""
    with open(extra_rules_path, encoding="utf-8") as f:
        extra_rules = json.load(f)
    with open(parsed_info_path, encoding="utf-8") as f:
        parsed_info = json.load(f)
    return load_ir(extra_rules, parsed_info)
