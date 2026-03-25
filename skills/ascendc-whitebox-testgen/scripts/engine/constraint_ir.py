"""Constraint IR data model — all typed constraint primitives and the top-level IR."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# ── Predicate AST ──────────────────────────────────────────────────────────

@dataclass
class Predicate:
    """Unified predicate expression for constraint conditions.

    Leaf nodes: op in {eq, ne, lt, le, gt, ge, in}, field + value set.
    Compound nodes: op in {and, or, not}, children set.
    """
    op: str                                    # "and"|"or"|"not"|"in"|"eq"|"ne"|"lt"|"le"|"gt"|"ge"
    field: str | None = None                   # canonical field path (leaf only)
    value: Any = None                          # comparison value (leaf only)
    children: list[Predicate] | None = None    # sub-predicates (compound only)

    def to_dict(self) -> dict:
        d: dict[str, Any] = {"op": self.op}
        if self.field is not None:
            d["field"] = self.field
        if self.value is not None:
            d["value"] = self.value
        if self.children is not None:
            d["children"] = [c.to_dict() for c in self.children]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> Predicate:
        children = None
        if "children" in d and d["children"] is not None:
            children = [Predicate.from_dict(c) for c in d["children"]]
        return cls(
            op=d["op"],
            field=d.get("field"),
            value=d.get("value"),
            children=children,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Predicate):
            return NotImplemented
        return (self.op == other.op
                and self.field == other.field
                and self.value == other.value
                and self.children == other.children)


# ── Basic definitions ──────────────────────────────────────────────────────

@dataclass
class InputDef:
    name: str            # "x", "weight_scale", ...
    param_type: str      # "REQUIRED" | "OPTIONAL"
    dtypes: list[str]    # ["int32", "bfloat16", "float16"]
    formats: list[str]   # ["ND"]
    position: int        # input position index

    def to_dict(self) -> dict:
        return {"name": self.name, "param_type": self.param_type,
                "dtypes": self.dtypes, "formats": self.formats,
                "position": self.position}

    @classmethod
    def from_dict(cls, d: dict) -> InputDef:
        return cls(name=d["name"], param_type=d["param_type"],
                   dtypes=d["dtypes"], formats=d["formats"],
                   position=d["position"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, InputDef):
            return NotImplemented
        return (self.name == other.name and self.param_type == other.param_type
                and self.dtypes == other.dtypes and self.formats == other.formats
                and self.position == other.position)


@dataclass
class OutputDef:
    name: str
    dtypes: list[str]
    formats: list[str]
    position: int

    def to_dict(self) -> dict:
        return {"name": self.name, "dtypes": self.dtypes,
                "formats": self.formats, "position": self.position}

    @classmethod
    def from_dict(cls, d: dict) -> OutputDef:
        return cls(name=d["name"], dtypes=d["dtypes"],
                   formats=d["formats"], position=d["position"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OutputDef):
            return NotImplemented
        return (self.name == other.name and self.dtypes == other.dtypes
                and self.formats == other.formats and self.position == other.position)


@dataclass
class AttrDef:
    name: str
    type: str              # "int" | "string" | "bool" | "float"
    default_value: Any
    allowed_values: list | None  # None = unrestricted
    is_dtype_enum: bool    # True = attr controls output dtype mapping

    def to_dict(self) -> dict:
        return {"name": self.name, "type": self.type,
                "default_value": self.default_value,
                "allowed_values": self.allowed_values,
                "is_dtype_enum": self.is_dtype_enum}

    @classmethod
    def from_dict(cls, d: dict) -> AttrDef:
        return cls(name=d["name"], type=d["type"],
                   default_value=d["default_value"],
                   allowed_values=d.get("allowed_values"),
                   is_dtype_enum=d["is_dtype_enum"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, AttrDef):
            return NotImplemented
        return (self.name == other.name and self.type == other.type
                and self.default_value == other.default_value
                and self.allowed_values == other.allowed_values
                and self.is_dtype_enum == other.is_dtype_enum)


@dataclass
class CodePathDef:
    id: str                          # "dynamic_fullload"
    description: str
    source_ref: str                  # "tiling_arch35.cpp:L857-L991"
    fixed_attrs: dict[str, Any]      # {"quant_mode": "dynamic"}
    param_space: dict[str, list]     # {"x_dtype": ["int32","bf16"], ...}
    shape_propagation: dict[str, dict] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"id": self.id, "description": self.description,
                "source_ref": self.source_ref, "fixed_attrs": self.fixed_attrs,
                "param_space": self.param_space,
                "shape_propagation": self.shape_propagation}

    @classmethod
    def from_dict(cls, d: dict) -> CodePathDef:
        return cls(id=d["id"], description=d["description"],
                   source_ref=d["source_ref"], fixed_attrs=d["fixed_attrs"],
                   param_space=d["param_space"],
                   shape_propagation=d.get("shape_propagation", {}))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CodePathDef):
            return NotImplemented
        return (self.id == other.id and self.description == other.description
                and self.source_ref == other.source_ref
                and self.fixed_attrs == other.fixed_attrs
                and self.param_space == other.param_space
                and self.shape_propagation == other.shape_propagation)


# ── Constraint primitives ──────────────────────────────────────────────────

@dataclass
class EnumConstraint:
    """Field value domain constraint."""
    id: str
    target: str          # "inputs.x.dtype"
    values: list         # ["int32", "bfloat16", "float16"]

    def to_dict(self) -> dict:
        return {"id": self.id, "target": self.target, "values": self.values}

    @classmethod
    def from_dict(cls, d: dict) -> EnumConstraint:
        return cls(id=d["id"], target=d["target"], values=d["values"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, EnumConstraint):
            return NotImplemented
        return (self.id == other.id and self.target == other.target
                and self.values == other.values)


@dataclass
class ConditionalConstraint:
    """Conditional constraint (unifies require_when and forbid_when)."""
    id: str
    target: str              # "inputs.bias"
    expected_state: str      # "present" | "absent" | specific value
    when: Predicate
    category: str            # "validity" | "coverage"
    confidence: str          # "certain" | "validated_high" | "high_unvalidated"

    def to_dict(self) -> dict:
        return {"id": self.id, "target": self.target,
                "expected_state": self.expected_state,
                "when": self.when.to_dict(), "category": self.category,
                "confidence": self.confidence}

    @classmethod
    def from_dict(cls, d: dict) -> ConditionalConstraint:
        return cls(id=d["id"], target=d["target"],
                   expected_state=d["expected_state"],
                   when=Predicate.from_dict(d["when"]),
                   category=d["category"], confidence=d["confidence"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ConditionalConstraint):
            return NotImplemented
        return (self.id == other.id and self.target == other.target
                and self.expected_state == other.expected_state
                and self.when == other.when and self.category == other.category
                and self.confidence == other.confidence)


@dataclass
class ShapeConstraint:
    """Shape constraint."""
    id: str
    target: str          # "inputs.bias.shape"
    predicate: Predicate

    def to_dict(self) -> dict:
        return {"id": self.id, "target": self.target,
                "predicate": self.predicate.to_dict()}

    @classmethod
    def from_dict(cls, d: dict) -> ShapeConstraint:
        return cls(id=d["id"], target=d["target"],
                   predicate=Predicate.from_dict(d["predicate"]))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ShapeConstraint):
            return NotImplemented
        return (self.id == other.id and self.target == other.target
                and self.predicate == other.predicate)


@dataclass
class DerivedField:
    """Derived field definition."""
    name: str                # "output_y_last_dim"
    formula: str             # display string
    transform: dict          # executable: {"op": "div", "operand": 2, "source": "inputs.x.shape[activate_dim]"}
    depends_on: list[str]

    def to_dict(self) -> dict:
        return {"name": self.name, "formula": self.formula,
                "transform": self.transform, "depends_on": self.depends_on}

    @classmethod
    def from_dict(cls, d: dict) -> DerivedField:
        return cls(name=d["name"], formula=d["formula"],
                   transform=d["transform"], depends_on=d["depends_on"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, DerivedField):
            return NotImplemented
        return (self.name == other.name and self.formula == other.formula
                and self.transform == other.transform
                and self.depends_on == other.depends_on)


@dataclass
class RoutingRule:
    """Code path routing rule."""
    code_path: str
    conditions: list[Predicate]

    def to_dict(self) -> dict:
        return {"code_path": self.code_path,
                "conditions": [c.to_dict() for c in self.conditions]}

    @classmethod
    def from_dict(cls, d: dict) -> RoutingRule:
        return cls(code_path=d["code_path"],
                   conditions=[Predicate.from_dict(c) for c in d["conditions"]])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, RoutingRule):
            return NotImplemented
        return (self.code_path == other.code_path
                and self.conditions == other.conditions)


@dataclass
class ThresholdDef:
    """Threshold definition."""
    id: str
    applies_to: str      # "derived.output_y_last_dim"
    value: int
    type: str            # "branch_split" | "divisor" | "alignment"
    code_path: str
    source_ref: str

    def to_dict(self) -> dict:
        return {"id": self.id, "applies_to": self.applies_to,
                "value": self.value, "type": self.type,
                "code_path": self.code_path, "source_ref": self.source_ref}

    @classmethod
    def from_dict(cls, d: dict) -> ThresholdDef:
        return cls(id=d["id"], applies_to=d["applies_to"],
                   value=d["value"], type=d["type"],
                   code_path=d["code_path"], source_ref=d["source_ref"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ThresholdDef):
            return NotImplemented
        return (self.id == other.id and self.applies_to == other.applies_to
                and self.value == other.value and self.type == other.type
                and self.code_path == other.code_path
                and self.source_ref == other.source_ref)


@dataclass
class BranchKeyRule:
    """Tiling key encoding formula."""
    code_path: str
    base: int                # e.g. 1000000
    fields: list[dict]       # [{"name": "bias_dtype_value", "weight": 1000, "domain": [0,1,2,3,4]}, ...]
    formula_display: str

    def to_dict(self) -> dict:
        return {"code_path": self.code_path, "base": self.base,
                "fields": self.fields, "formula_display": self.formula_display}

    @classmethod
    def from_dict(cls, d: dict) -> BranchKeyRule:
        return cls(code_path=d["code_path"], base=d["base"],
                   fields=d["fields"], formula_display=d["formula_display"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, BranchKeyRule):
            return NotImplemented
        return (self.code_path == other.code_path and self.base == other.base
                and self.fields == other.fields
                and self.formula_display == other.formula_display)


@dataclass
class NegativeOracle:
    """Negative test oracle."""
    id: str
    expected_violation_id: str   # constraint ID expected to fire
    mutation: dict               # {"field": "inputs.x.dtype", "set_to": "float64"}
    expected_error: str          # source code error message

    def to_dict(self) -> dict:
        return {"id": self.id, "expected_violation_id": self.expected_violation_id,
                "mutation": self.mutation, "expected_error": self.expected_error}

    @classmethod
    def from_dict(cls, d: dict) -> NegativeOracle:
        return cls(id=d["id"],
                   expected_violation_id=d["expected_violation_id"],
                   mutation=d["mutation"],
                   expected_error=d["expected_error"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, NegativeOracle):
            return NotImplemented
        return (self.id == other.id
                and self.expected_violation_id == other.expected_violation_id
                and self.mutation == other.mutation
                and self.expected_error == other.expected_error)


@dataclass
class RegisteredKey:
    """Structured registered tiling key."""
    key: int
    class_name: str
    file_ref: str
    code_path: str | None
    platform_tag: str | None
    in_scope: bool

    def to_dict(self) -> dict:
        return {"key": self.key, "class_name": self.class_name,
                "file_ref": self.file_ref, "code_path": self.code_path,
                "platform_tag": self.platform_tag, "in_scope": self.in_scope}

    @classmethod
    def from_dict(cls, d: dict) -> RegisteredKey:
        return cls(key=d["key"], class_name=d["class_name"],
                   file_ref=d["file_ref"], code_path=d.get("code_path"),
                   platform_tag=d.get("platform_tag"),
                   in_scope=d["in_scope"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, RegisteredKey):
            return NotImplemented
        return (self.key == other.key and self.class_name == other.class_name
                and self.file_ref == other.file_ref
                and self.code_path == other.code_path
                and self.platform_tag == other.platform_tag
                and self.in_scope == other.in_scope)


@dataclass
class CoverageRatio:
    covered: int
    total: int
    pct: float

    def to_dict(self) -> dict:
        return {"covered": self.covered, "total": self.total, "pct": self.pct}

    @classmethod
    def from_dict(cls, d: dict) -> CoverageRatio:
        return cls(covered=d["covered"], total=d["total"], pct=d["pct"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CoverageRatio):
            return NotImplemented
        return (self.covered == other.covered and self.total == other.total
                and self.pct == other.pct)


@dataclass
class CoverageResult:
    target_id: str
    target_kind: str         # "branch_key" | "code_path" | ...
    hit_count: int
    hit_case_ids: list[str]
    status: str              # "covered" | "gap"

    def to_dict(self) -> dict:
        return {"target_id": self.target_id, "target_kind": self.target_kind,
                "hit_count": self.hit_count, "hit_case_ids": self.hit_case_ids,
                "status": self.status}

    @classmethod
    def from_dict(cls, d: dict) -> CoverageResult:
        return cls(target_id=d["target_id"], target_kind=d["target_kind"],
                   hit_count=d["hit_count"], hit_case_ids=d["hit_case_ids"],
                   status=d["status"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CoverageResult):
            return NotImplemented
        return (self.target_id == other.target_id
                and self.target_kind == other.target_kind
                and self.hit_count == other.hit_count
                and self.hit_case_ids == other.hit_case_ids
                and self.status == other.status)


@dataclass
class ConflictRecord:
    certain_fact_id: str
    conflicting_fact_id: str
    resolution: str          # "certain_wins" | "unresolved"
    detail: str

    def to_dict(self) -> dict:
        return {"certain_fact_id": self.certain_fact_id,
                "conflicting_fact_id": self.conflicting_fact_id,
                "resolution": self.resolution, "detail": self.detail}

    @classmethod
    def from_dict(cls, d: dict) -> ConflictRecord:
        return cls(certain_fact_id=d["certain_fact_id"],
                   conflicting_fact_id=d["conflicting_fact_id"],
                   resolution=d["resolution"], detail=d["detail"])

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ConflictRecord):
            return NotImplemented
        return (self.certain_fact_id == other.certain_fact_id
                and self.conflicting_fact_id == other.conflicting_fact_id
                and self.resolution == other.resolution
                and self.detail == other.detail)


# ── CandidateCase + CoverageIntent ─────────────────────────────────────────

@dataclass
class CoverageIntent:
    """What coverage target a case was generated to hit."""
    code_path: str
    branch_key: int | None = None
    thresholds: list[str] | None = None    # ["output_y_last_dim@5120:left"]
    params: list[tuple] | None = None      # [("dst_type", 34)]

    def to_dict(self) -> dict:
        d: dict[str, Any] = {"code_path": self.code_path}
        if self.branch_key is not None:
            d["branch_key"] = self.branch_key
        if self.thresholds is not None:
            d["thresholds"] = self.thresholds
        if self.params is not None:
            d["params"] = [list(p) for p in self.params]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> CoverageIntent:
        params = None
        if "params" in d and d["params"] is not None:
            params = [tuple(p) for p in d["params"]]
        return cls(
            code_path=d["code_path"],
            branch_key=d.get("branch_key"),
            thresholds=d.get("thresholds"),
            params=params,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CoverageIntent):
            return NotImplemented
        return (self.code_path == other.code_path
                and self.branch_key == other.branch_key
                and self.thresholds == other.thresholds
                and self.params == other.params)


@dataclass
class CandidateCase:
    """A generated test case candidate."""
    case_id: str
    code_path_id: str
    claimed_tiling_key: int | None

    input_shapes: dict[str, list[int]]
    input_dtypes: dict[str, str]
    input_presence: dict[str, bool]

    output_shapes: dict[str, list[int]]
    output_dtypes: dict[str, str]

    attrs: dict[str, Any]
    derived: dict[str, Any]
    branch_condition: dict[str, Any]

    coverage_intent: CoverageIntent
    generation_reason: str           # "boundary" | "matrix" | "guarantee" | "negative"
    oracle_id: str | None            # negative case → NegativeOracle ID
    data_range_label: str | None

    def to_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "code_path_id": self.code_path_id,
            "claimed_tiling_key": self.claimed_tiling_key,
            "input_shapes": self.input_shapes,
            "input_dtypes": self.input_dtypes,
            "input_presence": self.input_presence,
            "output_shapes": self.output_shapes,
            "output_dtypes": self.output_dtypes,
            "attrs": self.attrs,
            "derived": self.derived,
            "branch_condition": self.branch_condition,
            "coverage_intent": self.coverage_intent.to_dict(),
            "generation_reason": self.generation_reason,
            "oracle_id": self.oracle_id,
            "data_range_label": self.data_range_label,
        }

    @classmethod
    def from_dict(cls, d: dict) -> CandidateCase:
        return cls(
            case_id=d["case_id"],
            code_path_id=d["code_path_id"],
            claimed_tiling_key=d.get("claimed_tiling_key"),
            input_shapes=d["input_shapes"],
            input_dtypes=d["input_dtypes"],
            input_presence=d["input_presence"],
            output_shapes=d["output_shapes"],
            output_dtypes=d["output_dtypes"],
            attrs=d["attrs"],
            derived=d["derived"],
            branch_condition=d["branch_condition"],
            coverage_intent=CoverageIntent.from_dict(d["coverage_intent"]),
            generation_reason=d["generation_reason"],
            oracle_id=d.get("oracle_id"),
            data_range_label=d.get("data_range_label"),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CandidateCase):
            return NotImplemented
        return self.to_dict() == other.to_dict()


# ── Top-level Constraint IR ────────────────────────────────────────────────

@dataclass
class ConstraintIR:
    """The complete normalized constraint representation."""
    # Metadata
    operator: str
    platform: str
    ir_version: str

    # Basic definitions
    inputs: list[InputDef]
    outputs: list[OutputDef]
    attributes: list[AttrDef]
    registered_keys: list[RegisteredKey]

    # Constraint sets
    enum_constraints: list[EnumConstraint]
    conditional_constraints: list[ConditionalConstraint]
    shape_constraints: list[ShapeConstraint]
    derived_fields: list[DerivedField]

    # Routing & coverage
    routing_rules: list[RoutingRule]
    code_paths: list[CodePathDef]
    thresholds: list[ThresholdDef]
    branch_key_rules: list[BranchKeyRule] = field(default_factory=list)

    # Negative oracles
    negative_oracles: list[NegativeOracle] = field(default_factory=list)

    # Provenance
    fact_provenance: dict[str, list[str]] = field(default_factory=dict)
    conflicts: list[ConflictRecord] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "operator": self.operator,
            "platform": self.platform,
            "ir_version": self.ir_version,
            "inputs": [i.to_dict() for i in self.inputs],
            "outputs": [o.to_dict() for o in self.outputs],
            "attributes": [a.to_dict() for a in self.attributes],
            "registered_keys": [k.to_dict() for k in self.registered_keys],
            "enum_constraints": [c.to_dict() for c in self.enum_constraints],
            "conditional_constraints": [c.to_dict() for c in self.conditional_constraints],
            "shape_constraints": [c.to_dict() for c in self.shape_constraints],
            "derived_fields": [d.to_dict() for d in self.derived_fields],
            "routing_rules": [r.to_dict() for r in self.routing_rules],
            "code_paths": [c.to_dict() for c in self.code_paths],
            "thresholds": [t.to_dict() for t in self.thresholds],
            "branch_key_rules": [b.to_dict() for b in self.branch_key_rules],
            "negative_oracles": [n.to_dict() for n in self.negative_oracles],
            "fact_provenance": self.fact_provenance,
            "conflicts": [c.to_dict() for c in self.conflicts],
        }

    @classmethod
    def from_dict(cls, d: dict) -> ConstraintIR:
        return cls(
            operator=d["operator"],
            platform=d["platform"],
            ir_version=d["ir_version"],
            inputs=[InputDef.from_dict(i) for i in d["inputs"]],
            outputs=[OutputDef.from_dict(o) for o in d["outputs"]],
            attributes=[AttrDef.from_dict(a) for a in d["attributes"]],
            registered_keys=[RegisteredKey.from_dict(k) for k in d["registered_keys"]],
            enum_constraints=[EnumConstraint.from_dict(c) for c in d["enum_constraints"]],
            conditional_constraints=[ConditionalConstraint.from_dict(c)
                                     for c in d["conditional_constraints"]],
            shape_constraints=[ShapeConstraint.from_dict(c) for c in d["shape_constraints"]],
            derived_fields=[DerivedField.from_dict(f) for f in d["derived_fields"]],
            routing_rules=[RoutingRule.from_dict(r) for r in d["routing_rules"]],
            code_paths=[CodePathDef.from_dict(c) for c in d["code_paths"]],
            thresholds=[ThresholdDef.from_dict(t) for t in d["thresholds"]],
            branch_key_rules=[BranchKeyRule.from_dict(b) for b in d.get("branch_key_rules", [])],
            negative_oracles=[NegativeOracle.from_dict(n) for n in d.get("negative_oracles", [])],
            fact_provenance=d.get("fact_provenance", {}),
            conflicts=[ConflictRecord.from_dict(c) for c in d.get("conflicts", [])],
        )
