"""Feasible generator — generates test cases within the feasible parameter space."""

from __future__ import annotations

import random
from typing import Any

from engine.constraint_ir import (
    ConstraintIR, CandidateCase, CoverageIntent, CodePathDef,
)
from engine.feasible_space import (
    FeasibleSpaceBuilder, FeasibleSpace, FeasibleBranch, ShapeSpec,
)


class FeasibleGenerator:
    def __init__(self, ir: ConstraintIR, coverage_level: str = "low", seed: int = 42):
        self.ir = ir
        self.coverage_level = coverage_level
        self.rng = random.Random(seed)
        self.builder = FeasibleSpaceBuilder(ir)

    def generate(self) -> list[CandidateCase]:
        """Generate test cases within the feasible space."""
        cases: list[CandidateCase] = []
        case_counter = 0

        for cp in self.ir.code_paths:
            space = self.builder.build(cp.id)

            # Phase 1: Boundary cases (threshold boundary values)
            boundary_cases = self._generate_boundary_cases(space, cp.id)
            for c in boundary_cases:
                c.case_id = f"tc_{case_counter:04d}"
                case_counter += 1
            cases.extend(boundary_cases)

            # Phase 2: Matrix cases (coverage matrix expansion)
            matrix_cases = self._generate_matrix_cases(space, cp.id)
            for c in matrix_cases:
                c.case_id = f"tc_{case_counter:04d}"
                case_counter += 1
            cases.extend(matrix_cases)

            # Phase 3: Guarantee cases (ensure each branch has at least one case)
            guarantee_cases = self._generate_guarantee_cases(space, cp.id, cases)
            for c in guarantee_cases:
                c.case_id = f"tc_{case_counter:04d}"
                case_counter += 1
            cases.extend(guarantee_cases)

        # Phase 4: Negative cases
        negative_cases = self._generate_negative_cases()
        for c in negative_cases:
            c.case_id = f"tc_{case_counter:04d}"
            case_counter += 1
        cases.extend(negative_cases)

        return cases

    def _generate_boundary_cases(
        self, space: FeasibleSpace, code_path_id: str,
    ) -> list[CandidateCase]:
        """Generate cases at threshold boundaries."""
        cases: list[CandidateCase] = []
        thresholds = [
            t for t in self.ir.thresholds if t.code_path == code_path_id
        ]

        for th in thresholds:
            # Generate boundary values based on threshold type
            if th.type == "branch_split":
                boundary_values = [th.value - 1, th.value, th.value + 1]
            elif th.type == "divisor":
                boundary_values = [
                    th.value, th.value + 1,
                    2 * th.value, 2 * th.value + 1,
                ]
            elif th.type == "alignment":
                boundary_values = [
                    th.value - 1, th.value,
                    2 * th.value - 1, 2 * th.value,
                ]
            else:
                boundary_values = [th.value - 1, th.value, th.value + 1]

            for bv in boundary_values:
                if bv < 1:
                    continue
                # Pick a feasible branch
                branch = (
                    space.feasible_branches[0]
                    if space.feasible_branches
                    else None
                )
                dtype = (
                    branch.compatible_x_dtypes[0]
                    if branch and branch.compatible_x_dtypes
                    else "int32"
                )

                # Determine shape from boundary value
                x_shape = self._compute_shape(bv, space.shape_spec, th.applies_to)

                side = "left" if bv <= th.value else "right"

                case = self._build_case(
                    code_path_id=code_path_id,
                    x_dtype=dtype,
                    x_shape=x_shape,
                    branch=branch,
                    space=space,
                    generation_reason="boundary",
                    coverage_intent=CoverageIntent(
                        code_path=code_path_id,
                        branch_key=branch.tiling_key if branch else None,
                        thresholds=[
                            f"{th.applies_to.split('.')[-1]}@{th.value}:{side}"
                        ],
                    ),
                )
                cases.append(case)

        return cases

    def _generate_matrix_cases(
        self, space: FeasibleSpace, code_path_id: str,
    ) -> list[CandidateCase]:
        """Generate matrix expansion cases."""
        cases: list[CandidateCase] = []

        # For each feasible branch x compatible dtype combination
        for branch in space.feasible_branches:
            for dtype in branch.compatible_x_dtypes:
                # Generate one case per param combination
                non_dtype_dims = {
                    k: v for k, v in space.semantic_dimensions.items()
                    if k != "x_dtype"
                }
                for param_name, param_values in non_dtype_dims.items():
                    for pv in param_values:
                        shape = self._random_shape(space.shape_spec)
                        case = self._build_case(
                            code_path_id=code_path_id,
                            x_dtype=dtype,
                            x_shape=shape,
                            branch=branch,
                            space=space,
                            generation_reason="matrix",
                            coverage_intent=CoverageIntent(
                                code_path=code_path_id,
                                branch_key=branch.tiling_key,
                                params=[(param_name, pv)],
                            ),
                            extra_attrs={param_name: pv},
                        )
                        cases.append(case)

                # If no semantic dimensions besides x_dtype, generate at least one
                if not non_dtype_dims:
                    shape = self._random_shape(space.shape_spec)
                    case = self._build_case(
                        code_path_id=code_path_id,
                        x_dtype=dtype,
                        x_shape=shape,
                        branch=branch,
                        space=space,
                        generation_reason="matrix",
                        coverage_intent=CoverageIntent(
                            code_path=code_path_id,
                            branch_key=branch.tiling_key,
                        ),
                    )
                    cases.append(case)

        # If no branches, generate basic cases from dimensions
        if not space.feasible_branches:
            for dtype in space.semantic_dimensions.get("x_dtype", ["int32"]):
                shape = self._random_shape(space.shape_spec)
                case = self._build_case(
                    code_path_id=code_path_id,
                    x_dtype=dtype,
                    x_shape=shape,
                    branch=None,
                    space=space,
                    generation_reason="matrix",
                    coverage_intent=CoverageIntent(code_path=code_path_id),
                )
                cases.append(case)

        return cases

    def _generate_guarantee_cases(
        self, space: FeasibleSpace, code_path_id: str,
        existing_cases: list[CandidateCase],
    ) -> list[CandidateCase]:
        """Ensure each branch has at least one case."""
        covered_keys = {
            c.claimed_tiling_key
            for c in existing_cases
            if c.code_path_id == code_path_id
        }
        cases: list[CandidateCase] = []
        for branch in space.feasible_branches:
            if branch.tiling_key not in covered_keys:
                dtype = (
                    branch.compatible_x_dtypes[0]
                    if branch.compatible_x_dtypes
                    else "int32"
                )
                shape = self._random_shape(space.shape_spec)
                case = self._build_case(
                    code_path_id=code_path_id,
                    x_dtype=dtype,
                    x_shape=shape,
                    branch=branch,
                    space=space,
                    generation_reason="guarantee",
                    coverage_intent=CoverageIntent(
                        code_path=code_path_id,
                        branch_key=branch.tiling_key,
                    ),
                )
                cases.append(case)
        return cases

    def _generate_negative_cases(self) -> list[CandidateCase]:
        """Generate cases from NegativeOracle definitions."""
        cases: list[CandidateCase] = []
        for oracle in self.ir.negative_oracles:
            mutation = oracle.mutation
            mutation_field = mutation.get("field", "")
            set_to = mutation.get("set_to")

            input_dtypes: dict[str, str] = {"x": "int32"}
            input_presence: dict[str, bool] = {"x": True}

            if "dtype" in mutation_field:
                parts = mutation_field.split(".")
                if len(parts) >= 2:
                    input_name = parts[1]
                    input_dtypes[input_name] = set_to

            case = CandidateCase(
                case_id="",  # will be set later
                code_path_id=(
                    self.ir.code_paths[0].id
                    if self.ir.code_paths
                    else "unknown"
                ),
                claimed_tiling_key=None,
                input_shapes={"x": [1, 128]},
                input_dtypes=input_dtypes,
                input_presence=input_presence,
                output_shapes={"y": [1, 128]},
                output_dtypes={"y": "int8"},
                attrs={},
                derived={},
                branch_condition={},
                coverage_intent=CoverageIntent(code_path="negative"),
                generation_reason="negative",
                oracle_id=oracle.id,
                data_range_label=None,
            )
            cases.append(case)
        return cases

    def _build_case(
        self, code_path_id: str, x_dtype: str, x_shape: list[int],
        branch: FeasibleBranch | None, space: FeasibleSpace,
        generation_reason: str, coverage_intent: CoverageIntent,
        extra_attrs: dict | None = None,
    ) -> CandidateCase:
        """Build a CandidateCase from parameters."""
        input_presence: dict[str, bool] = {"x": True}
        input_shapes: dict[str, list[int]] = {"x": x_shape}
        input_dtypes: dict[str, str] = {"x": x_dtype}

        if branch:
            for key, val in branch.condition.items():
                if key.startswith("has_"):
                    input_name = key[4:]  # strip "has_"
                    input_presence[input_name] = bool(val)
                    if bool(val):
                        cp = next(
                            (c for c in self.ir.code_paths if c.id == code_path_id),
                            None,
                        )
                        opt_shape = self._compute_optional_shape(
                            input_name, x_shape, cp,
                        )
                        input_shapes[input_name] = opt_shape
                        input_dtypes[input_name] = "float32"  # default
                    else:
                        input_shapes[input_name] = [0]

        # Build attrs from fixed + extra
        attrs = dict(space.fixed)
        if extra_attrs:
            attrs.update(extra_attrs)

        # Compute derived values
        derived: dict[str, Any] = {}
        for df in self.ir.derived_fields:
            if df.transform.get("op") == "div":
                if x_shape:
                    derived[df.name] = x_shape[-1] // df.transform["operand"]

        return CandidateCase(
            case_id="",  # set by caller
            code_path_id=code_path_id,
            claimed_tiling_key=branch.tiling_key if branch else None,
            input_shapes=input_shapes,
            input_dtypes=input_dtypes,
            input_presence=input_presence,
            output_shapes={
                "y": (
                    [x_shape[0], x_shape[-1] // 2]
                    if len(x_shape) >= 2
                    else list(x_shape)
                ),
            },
            output_dtypes={"y": "int8"},
            attrs=attrs,
            derived=derived,
            branch_condition=branch.condition if branch else {},
            coverage_intent=coverage_intent,
            generation_reason=generation_reason,
            oracle_id=None,
            data_range_label=self.rng.choice(
                ["zero", "normal", "boundary", "large"],
            ),
        )

    def _compute_shape(
        self, target_value: int, shape_spec: ShapeSpec | None,
        applies_to: str,
    ) -> list[int]:
        """Compute x_shape to produce a specific target_value."""
        if shape_spec and shape_spec.inverse_transform:
            if shape_spec.inverse_transform["op"] == "mul":
                x_dim = target_value * shape_spec.inverse_transform["operand"]
            elif shape_spec.inverse_transform["op"] == "div":
                x_dim = target_value // shape_spec.inverse_transform["operand"]
            else:
                x_dim = target_value
        else:
            x_dim = target_value
        return [1, max(1, x_dim)]

    def _random_shape(self, shape_spec: ShapeSpec | None) -> list[int]:
        """Generate a random shape within the shape spec."""
        if shape_spec:
            lo, hi = shape_spec.target_range
            dim = self.rng.randint(max(1, lo), max(1, hi))
            if shape_spec.inverse_transform:
                if shape_spec.inverse_transform["op"] == "mul":
                    dim = dim * shape_spec.inverse_transform["operand"]
                elif shape_spec.inverse_transform["op"] == "div":
                    dim = dim // shape_spec.inverse_transform["operand"]
            return [1, max(1, dim)]
        return [1, self.rng.randint(1, 65536)]

    def _compute_optional_shape(
        self, input_name: str, x_shape: list[int],
        cp: CodePathDef | None,
    ) -> list[int]:
        """Compute shape for an optional input using shape_propagation rules."""
        if cp and input_name in cp.shape_propagation:
            rule = cp.shape_propagation[input_name].get("rule", "x_last")
            if rule == "x_last":
                return [x_shape[-1]]
            elif rule == "x_last_half":
                return [max(1, x_shape[-1] // 2)]
            elif rule == "constant":
                val = cp.shape_propagation[input_name].get("value", [1])
                return val if isinstance(val, list) else [val]
            elif rule == "x_shape":
                return list(x_shape)
        return [x_shape[-1]] if x_shape else [1]

    def _recompute_key(
        self, code_path_id: str, branch_condition: dict,
    ) -> int | None:
        """Recompute tiling key from branch condition and key rule."""
        rule = next(
            (r for r in self.ir.branch_key_rules if r.code_path == code_path_id),
            None,
        )
        if rule is None:
            return None
        key = rule.base
        for field_def in rule.fields:
            val = branch_condition.get(field_def["name"], 0)
            key += field_def["weight"] * val
        return key
