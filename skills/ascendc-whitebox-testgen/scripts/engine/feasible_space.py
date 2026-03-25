"""Feasible space builder — constructs the valid parameter space for each code path."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Any

from engine.constraint_ir import (
    ConstraintIR, ConditionalConstraint, BranchKeyRule, Predicate,
    CodePathDef, DerivedField, RoutingRule,
)


@dataclass
class FeasibleBranch:
    tiling_key: int
    condition: dict[str, Any]           # canonical field names -> values
    compatible_x_dtypes: list[str]      # which dtypes work with this branch
    incompatibility_reasons: dict[str, str]  # {dtype: reason}

    def to_dict(self) -> dict:
        return {
            "tiling_key": self.tiling_key,
            "condition": self.condition,
            "compatible_x_dtypes": self.compatible_x_dtypes,
            "incompatibility_reasons": self.incompatibility_reasons,
        }


@dataclass
class ShapeSpec:
    ndim_range: tuple[int, int]         # (min_ndim, max_ndim)
    target_dim: str                      # "derived.output_y_last_dim"
    target_range: tuple[int, int]        # (1, 5120) for fullload
    inverse_transform: dict | None       # {"op": "mul", "operand": 2}
    alignment: int                       # alignment constraint

    def to_dict(self) -> dict:
        return {
            "ndim_range": list(self.ndim_range),
            "target_dim": self.target_dim,
            "target_range": list(self.target_range),
            "inverse_transform": self.inverse_transform,
            "alignment": self.alignment,
        }


@dataclass
class FeasibleSpace:
    code_path_id: str
    fixed: dict[str, Any]                    # fixed values from routing + fixed_attrs
    semantic_dimensions: dict[str, list[Any]]  # affect legality (x_dtype, dst_type, ...)
    coverage_dimensions: dict[str, list[Any]]  # only affect coverage (data_range_label, ...)
    feasible_branches: list[FeasibleBranch]
    shape_spec: ShapeSpec | None
    cross_constraints: list[ConditionalConstraint]

    def to_dict(self) -> dict:
        return {
            "code_path_id": self.code_path_id,
            "fixed": self.fixed,
            "semantic_dimensions": self.semantic_dimensions,
            "coverage_dimensions": self.coverage_dimensions,
            "feasible_branches": [b.to_dict() for b in self.feasible_branches],
            "shape_spec": self.shape_spec.to_dict() if self.shape_spec else None,
            "cross_constraints": [c.to_dict() for c in self.cross_constraints],
        }


@dataclass
class FeasibilityReport:
    """Diagnostic output for debugging feasible space construction."""
    code_path_id: str
    total_branches_enumerated: int
    feasible_branches: int
    pruned_branches: int
    pruned_reasons: list[str]

    def to_dict(self) -> dict:
        return {
            "code_path_id": self.code_path_id,
            "total_branches_enumerated": self.total_branches_enumerated,
            "feasible_branches": self.feasible_branches,
            "pruned_branches": self.pruned_branches,
            "pruned_reasons": self.pruned_reasons,
        }


class FeasibleSpaceBuilder:
    def __init__(self, ir: ConstraintIR):
        self.ir = ir

    def build(self, code_path_id: str) -> FeasibleSpace:
        """Build the feasible parameter space for a code path."""
        # Find code_path def
        cp = self._find_code_path(code_path_id)
        if cp is None:
            # Return a default space
            return FeasibleSpace(
                code_path_id=code_path_id, fixed={},
                semantic_dimensions={}, coverage_dimensions={},
                feasible_branches=[], shape_spec=None,
                cross_constraints=[],
            )

        # Step 1: Initialize dimensions and fixed values
        fixed = dict(cp.fixed_attrs)
        semantic_dims: dict[str, list[Any]] = dict(cp.param_space)
        coverage_dims: dict[str, list[Any]] = {
            "data_range_label": ["zero", "normal", "boundary", "large"],
        }

        # Step 2: Constraint pruning - filter dimension values using validity constraints
        for ec in self.ir.enum_constraints:
            dim_name = self._field_to_dim(ec.target)
            if dim_name and dim_name in semantic_dims:
                semantic_dims[dim_name] = [
                    v for v in semantic_dims[dim_name] if v in ec.values
                ]

        # Step 3: Branch feasibility filtering
        feasible_branches: list[FeasibleBranch] = []
        key_rule = self._find_key_rule(code_path_id)
        if key_rule:
            for branch in self._enumerate_branches(key_rule):
                compatible_dtypes: list[str] = []
                incompatibility: dict[str, str] = {}
                x_dtypes = semantic_dims.get("x_dtype", ["int32"])
                for dtype in x_dtypes:
                    merged = {**fixed, **branch.condition, "inputs.x.dtype": dtype}
                    # Map has_* fields to inputs.*.presence
                    for k, v in list(branch.condition.items()):
                        if k.startswith("has_"):
                            input_name = k[4:]
                            merged[f"inputs.{input_name}.presence"] = bool(v)
                    violation = self._check_feasibility(merged)
                    if violation is None:
                        compatible_dtypes.append(dtype)
                    else:
                        incompatibility[dtype] = violation
                if compatible_dtypes:
                    branch.compatible_x_dtypes = compatible_dtypes
                    branch.incompatibility_reasons = incompatibility
                    feasible_branches.append(branch)
        else:
            # No key encoding rule — build branches from registered_keys directly
            x_dtypes = semantic_dims.get("x_dtype", ["int32"])
            for rk in self.ir.registered_keys:
                if rk.code_path == code_path_id and rk.key is not None:
                    feasible_branches.append(FeasibleBranch(
                        tiling_key=rk.key,
                        condition={},
                        compatible_x_dtypes=list(x_dtypes),
                        incompatibility_reasons={},
                    ))

        # Step 4: Shape spec from routing rules and derived fields
        shape_spec = self._build_shape_spec(code_path_id)

        # Collect cross constraints
        cross = [
            cc for cc in self.ir.conditional_constraints
            if cc.category == "validity"
        ]

        return FeasibleSpace(
            code_path_id=code_path_id, fixed=fixed,
            semantic_dimensions=semantic_dims,
            coverage_dimensions=coverage_dims,
            feasible_branches=feasible_branches,
            shape_spec=shape_spec,
            cross_constraints=cross,
        )

    def build_report(self, code_path_id: str) -> FeasibilityReport:
        """Build a diagnostic report for the feasible space construction."""
        key_rule = self._find_key_rule(code_path_id)
        if key_rule is None:
            return FeasibilityReport(
                code_path_id=code_path_id,
                total_branches_enumerated=0,
                feasible_branches=0,
                pruned_branches=0,
                pruned_reasons=[],
            )

        all_branches = self._enumerate_branches(key_rule)
        space = self.build(code_path_id)
        feasible_keys = {b.tiling_key for b in space.feasible_branches}
        pruned = [b for b in all_branches if b.tiling_key not in feasible_keys]
        pruned_reasons = [
            f"key={b.tiling_key} condition={b.condition}" for b in pruned
        ]

        return FeasibilityReport(
            code_path_id=code_path_id,
            total_branches_enumerated=len(all_branches),
            feasible_branches=len(space.feasible_branches),
            pruned_branches=len(pruned),
            pruned_reasons=pruned_reasons,
        )

    def _find_code_path(self, code_path_id: str) -> CodePathDef | None:
        for cp in self.ir.code_paths:
            if cp.id == code_path_id:
                return cp
        return None

    def _find_key_rule(self, code_path_id: str) -> BranchKeyRule | None:
        for rule in self.ir.branch_key_rules:
            if rule.code_path == code_path_id:
                return rule
        return None

    def _enumerate_branches(self, rule: BranchKeyRule) -> list[FeasibleBranch]:
        """Cartesian product of BranchKeyRule fields to enumerate branches."""
        branches: list[FeasibleBranch] = []
        field_domains = [f["domain"] for f in rule.fields]
        for combo in itertools.product(*field_domains):
            key = rule.base
            condition: dict[str, Any] = {}
            for field_def, value in zip(rule.fields, combo):
                key += field_def["weight"] * value
                condition[field_def["name"]] = value
            branches.append(FeasibleBranch(
                tiling_key=key, condition=condition,
                compatible_x_dtypes=[], incompatibility_reasons={},
            ))
        return branches

    def _check_feasibility(self, merged: dict) -> str | None:
        """Check if merged values violate any validity constraint.

        Returns violation string or None.
        """
        for cc in self.ir.conditional_constraints:
            if cc.category != "validity":
                continue
            if cc.confidence not in ("certain", "validated_high"):
                continue
            ctx = dict(merged)
            when_met = self._evaluate_predicate(cc.when, ctx)
            if when_met:
                # Check expected state against presence
                target_parts = cc.target.split(".")
                if len(target_parts) == 2 and target_parts[0] == "inputs":
                    input_name = target_parts[1]
                    presence_key = f"inputs.{input_name}.presence"
                    actual = ctx.get(presence_key)
                    if actual is not None:
                        actual_state = "present" if actual else "absent"
                        if actual_state != cc.expected_state:
                            return (
                                f"Constraint {cc.id}: expected {cc.target} "
                                f"to be {cc.expected_state}"
                            )
        return None

    def _evaluate_predicate(self, pred: Predicate, ctx: dict) -> bool:
        """Evaluate a predicate against a context dictionary."""
        if pred.op == "eq":
            return ctx.get(pred.field) == pred.value
        if pred.op == "ne":
            return ctx.get(pred.field) != pred.value
        if pred.op == "in":
            return ctx.get(pred.field) in (pred.value if pred.value else [])
        if pred.op == "lt":
            val = ctx.get(pred.field)
            return val is not None and val < pred.value
        if pred.op == "le":
            val = ctx.get(pred.field)
            return val is not None and val <= pred.value
        if pred.op == "gt":
            val = ctx.get(pred.field)
            return val is not None and val > pred.value
        if pred.op == "ge":
            val = ctx.get(pred.field)
            return val is not None and val >= pred.value
        if pred.op == "and":
            return all(
                self._evaluate_predicate(c, ctx)
                for c in (pred.children or [])
            )
        if pred.op == "or":
            return any(
                self._evaluate_predicate(c, ctx)
                for c in (pred.children or [])
            )
        if pred.op == "not":
            if pred.children:
                return not self._evaluate_predicate(pred.children[0], ctx)
            return False
        return False

    def _build_shape_spec(self, code_path_id: str) -> ShapeSpec | None:
        """Build shape spec from routing rules and derived fields."""
        routing = [r for r in self.ir.routing_rules if r.code_path == code_path_id]
        if not routing:
            return ShapeSpec(
                ndim_range=(2, 8), target_dim="inputs.x.shape[-1]",
                target_range=(1, 65536), inverse_transform=None, alignment=1,
            )

        target_dim: str | None = None
        target_max = 65536
        target_min = 1
        for rule in routing:
            for cond in rule.conditions:
                if cond.op == "le" and cond.field:
                    target_dim = cond.field
                    target_max = cond.value
                elif cond.op == "gt" and cond.field:
                    target_dim = cond.field
                    target_min = cond.value + 1

        if target_dim is None:
            return ShapeSpec(
                ndim_range=(2, 8), target_dim="inputs.x.shape[-1]",
                target_range=(1, 65536), inverse_transform=None, alignment=1,
            )

        # Find inverse transform from derived fields
        inverse_transform: dict | None = None
        for df in self.ir.derived_fields:
            if f"derived.{df.name}" == target_dim:
                if df.transform.get("op") == "div":
                    inverse_transform = {
                        "op": "mul",
                        "operand": df.transform["operand"],
                    }
                elif df.transform.get("op") == "mul":
                    inverse_transform = {
                        "op": "div",
                        "operand": df.transform["operand"],
                    }
                break

        return ShapeSpec(
            ndim_range=(2, 8), target_dim=target_dim,
            target_range=(target_min, target_max),
            inverse_transform=inverse_transform, alignment=1,
        )

    def _field_to_dim(self, target: str) -> str | None:
        """Map a constraint target to a param_space dimension name."""
        mapping = {
            "inputs.x.dtype": "x_dtype",
            "attrs.dst_type": "dst_type",
            "attrs.quant_mode": "quant_mode",
        }
        return mapping.get(target)
