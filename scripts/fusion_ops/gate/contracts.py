#!/usr/bin/env python3
"""Layer 1: Schema Contracts — deterministic validation for stage outputs.

Validates that every structured output conforms to its schema.
Catches hallucinated fields, missing required keys, and malformed data.

Usage:
    python scripts/contracts.py --check spec --file output/my_op/spec.json
    python scripts/contracts.py --check design --file output/my_op/design.md
    python scripts/contracts.py --check precision --file output/my_op/precision_report.json
    python scripts/contracts.py --check validation --file output/my_op/validation_report.md
"""

import argparse
import json
import re
import sys
from pathlib import Path

from scripts.fusion_ops.gate.direct_invoke import DIRECT_PROJECT_FILES


# ---------------------------------------------------------------------------
# Constants (dtype whitelist from generate_skeleton.py DTYPE_MAP)
# ---------------------------------------------------------------------------

VALID_DTYPES = {
    "fp16", "bf16", "fp32", "fp64",
    "int8", "int16", "int32", "int64",
    "uint8", "bool",
    # Extended types used by quantization operators
    "fp8_e4m3fn", "fp8_e5m2", "fp8_e8m0",
    "fp4_e2m1", "fp4_e1m2",
    "int4",
}

VALID_REPOS = {"ops-math", "ops-nn", "ops-cv", "ops-transformer"}

VALID_CATEGORIES = {
    "math", "nn", "cv", "transformer",
    "norm", "quant", "activation", "loss", "pooling",
    "reduce", "index", "sort", "scatter", "gather",
    "elementwise", "broadcast", "matmul", "conv",
}

SPEC_REQUIRED_KEYS = {"op_name", "class_name", "category", "repo", "inputs", "outputs"}

PLACEHOLDER_PATTERNS = [
    r"\bTODO\b", r"\bTBD\b",
    r"\bPLACEHOLDER\b(?!::|\.(?:h|cpp|md))",  # exclude C++ namespace refs (Placeholder::In0) and file refs (placeholder.h)
    r"\bto be determined\b", r"\bto be implemented\b",
    r"\bfill in\b", r"\binsert here\b",
]


# ---------------------------------------------------------------------------
# Spec.json validation
# ---------------------------------------------------------------------------

def validate_spec(path: str) -> tuple[bool, list[str]]:
    """Validate spec.json schema and semantic correctness."""
    errors = []
    path = Path(path)

    if not path.exists():
        return False, [f"File not found: {path}"]

    try:
        with open(path) as f:
            spec = json.load(f)
    except json.JSONDecodeError as e:
        return False, [f"Invalid JSON: {e}"]

    if not isinstance(spec, dict):
        return False, ["spec.json root must be a JSON object"]

    # Required keys
    for k in SPEC_REQUIRED_KEYS:
        if k not in spec:
            errors.append(f"Missing required key: {k}")

    # op_name must match directory name
    if spec.get("op_name") and spec["op_name"] != path.parent.name:
        errors.append(
            f"op_name '{spec['op_name']}' does not match directory name '{path.parent.name}'"
        )

    # repo must be valid
    if spec.get("repo") and spec["repo"] not in VALID_REPOS:
        errors.append(f"Invalid repo: '{spec['repo']}' (valid: {sorted(VALID_REPOS)})")

    # inputs must be non-empty list
    inputs = spec.get("inputs")
    if inputs is not None:
        if not isinstance(inputs, list) or len(inputs) == 0:
            errors.append("'inputs' must be a non-empty list")
        else:
            for i, inp in enumerate(inputs):
                if not isinstance(inp, dict):
                    errors.append(f"inputs[{i}] must be an object")
                    continue
                if "name" not in inp:
                    errors.append(f"inputs[{i}] missing 'name'")
                if "dtype" not in inp:
                    errors.append(f"inputs[{i}] missing 'dtype'")
                else:
                    _check_dtypes(inp["dtype"], f"inputs[{i}]", errors)

    # outputs must be non-empty list
    outputs = spec.get("outputs")
    if outputs is not None:
        if not isinstance(outputs, list) or len(outputs) == 0:
            errors.append("'outputs' must be a non-empty list")
        else:
            for i, out in enumerate(outputs):
                if not isinstance(out, dict):
                    errors.append(f"outputs[{i}] must be an object")
                    continue
                if "name" not in out:
                    errors.append(f"outputs[{i}] missing 'name'")
                if "dtype" not in out:
                    errors.append(f"outputs[{i}] missing 'dtype'")
                else:
                    _check_dtypes(out["dtype"], f"outputs[{i}]", errors)

    # target_soc validation
    target_soc = spec.get("target_soc")
    if target_soc is not None:
        if not isinstance(target_soc, list) or len(target_soc) == 0:
            errors.append("'target_soc' must be a non-empty list")

    # reference_operators validation
    ref_ops = spec.get("reference_operators")
    if ref_ops is not None:
        if not isinstance(ref_ops, list):
            errors.append("'reference_operators' must be a list")
        elif len(ref_ops) == 0:
            errors.append("'reference_operators' must not be empty — designer needs at least one reference operator")

    # reference_algorithm_cards validation
    ref_algo_cards = spec.get("reference_algorithm_cards")
    if ref_algo_cards is not None:
        if not isinstance(ref_algo_cards, list):
            errors.append("'reference_algorithm_cards' must be a list")
        # Check card files exist (only if non-empty)
        if isinstance(ref_algo_cards, list):
            from scripts.fusion_ops.config import cfg
            cards_dir = cfg.project_root / "docs" / "knowledge" / "notes" / "operator_cards"
            for card_name in ref_algo_cards:
                card_path = cards_dir / f"{card_name}.md"
                if not card_path.exists():
                    errors.append(
                        f"reference_algorithm_cards: '{card_name}.md' not found at {cards_dir}/ "
                        f"— designer will need to generate it from source code"
                    )

    # reference_template_card validation
    ref_tpl_card = spec.get("reference_template_card")
    if ref_tpl_card is not None:
        if not isinstance(ref_tpl_card, str):
            errors.append("'reference_template_card' must be a string")
        elif len(ref_tpl_card) == 0:
            pass  # Empty string is valid (fusion operators may not have a template card)
        else:
            from scripts.fusion_ops.config import cfg
            tpl_dir = cfg.project_root / "docs" / "knowledge" / "notes" / "operator_cards"
            tpl_path = tpl_dir / f"{ref_tpl_card}.md"
            if not tpl_path.exists():
                errors.append(
                    f"reference_template_card: '{ref_tpl_card}.md' not found at {tpl_dir}/ "
                    f"— need to create this template card before design"
                )

    return len(errors) == 0, errors


def _check_dtypes(dtypes, context: str, errors: list):
    """Validate dtype list entries."""
    if isinstance(dtypes, str):
        dtypes = [dtypes]
    if not isinstance(dtypes, list):
        errors.append(f"{context}.dtype must be a list or string")
        return
    for dt in dtypes:
        if dt not in VALID_DTYPES:
            errors.append(f"{context}: unknown dtype '{dt}' (valid: {sorted(VALID_DTYPES)})")


# ---------------------------------------------------------------------------
# Design.md validation
# ---------------------------------------------------------------------------

def validate_design(path: str, mode: str = "full") -> tuple[bool, list[str]]:
    """Validate design.md structure and completeness."""
    errors = []
    path = Path(path)

    if not path.exists():
        return False, [f"File not found: {path}"]

    content = path.read_text(encoding="utf-8", errors="replace")
    lines = content.splitlines()

    # Minimum length
    if len(lines) < 50:
        errors.append(f"design.md too short: {len(lines)} lines (minimum 50)")

    # Must have section headings
    headings = [l for l in lines if l.startswith("## ")]
    if len(headings) < 5:
        errors.append(
            f"design.md has only {len(headings)} section headings (minimum 5). "
            f"Found: {[h[:40] for h in headings]}"
        )

    # Must have file list section
    file_list_found = any(
        "文件清单" in l or "file list" in l.lower() or "文件列表" in l
        for l in lines
    )
    if not file_list_found:
        errors.append("design.md missing file list section (文件清单/File List)")

    if mode == "direct":
        if not re.findall(rf"\b{re.escape(path.parent.name)}\.asc\b", content):
            errors.append("design.md does not reference the direct-invoke .asc kernel file")

        missing_refs = [
            rel_path for rel_path in DIRECT_PROJECT_FILES
            if rel_path not in content
        ]
        for rel_path in missing_refs:
            errors.append(
                f"design.md missing direct-mode file reference: '{rel_path}'"
            )
    else:
        # Must reference at least one source file
        source_refs = re.findall(r'\b\w+(?:_apt)?\.(?:cpp|h)\b', content)
        if not source_refs:
            errors.append("design.md does not reference any .cpp or .h source files")

    # No placeholder markers
    for pattern in PLACEHOLDER_PATTERNS:
        matches = re.findall(pattern, content, re.IGNORECASE)
        if matches:
            errors.append(f"design.md contains placeholder marker: '{matches[0]}'")
            break  # one is enough

    # Word count
    words = len(content.split())
    if words < 200:
        errors.append(f"design.md too sparse: {words} words (minimum 200)")

    return len(errors) == 0, errors


# ---------------------------------------------------------------------------
# Precision report validation
# ---------------------------------------------------------------------------

def validate_precision_report(path: str) -> tuple[bool, list[str]]:
    """Validate precision_report.json schema and arithmetic consistency."""
    errors = []
    path = Path(path)

    if not path.exists():
        return False, [f"File not found: {path}"]

    try:
        with open(path) as f:
            report = json.load(f)
    except json.JSONDecodeError as e:
        return False, [f"Invalid JSON: {e}"]

    if not isinstance(report, dict):
        return False, ["precision_report.json root must be a JSON object"]

    # Must have test count fields — check various schema formats
    total = report.get("test_cases_total", report.get("total_configs", 0))
    passed = report.get("passed", 0)
    failed = report.get("failed", 0)
    success = report.get("success", None)

    # Total must be > 0 (catch empty test reports)
    if total == 0:
        errors.append(
            "test_cases_total is 0: no tests were actually executed. "
            "An empty test report is not a passing test."
        )

    # Arithmetic consistency: passed + failed should equal total
    # (allow for 'untested' or 'skipped' fields)
    untested = report.get("untested", report.get("skipped", 0))
    computed_total = passed + failed + untested
    if total > 0 and computed_total > 0 and computed_total != total:
        errors.append(
            f"Arithmetic mismatch: passed({passed}) + failed({failed}) + "
            f"untested({untested}) = {computed_total}, but total = {total}"
        )

    # success=true requires failed=0
    if success is True and failed > 0:
        errors.append(
            f"Inconsistency: success=true but failed={failed} (should be 0)"
        )

    # success=false requires failed>0 (when total>0)
    if success is False and failed == 0 and total > 0:
        errors.append(
            f"Inconsistency: success=false but failed=0 (should be >0)"
        )

    return len(errors) == 0, errors


# ---------------------------------------------------------------------------
# Validation report validation
# ---------------------------------------------------------------------------

def validate_validation_report(path: str) -> tuple[bool, list[str]]:
    """Validate validation_report.md structure."""
    errors = []
    path = Path(path)

    if not path.exists():
        return False, [f"File not found: {path}"]

    content = path.read_text(encoding="utf-8", errors="replace")
    lines = content.splitlines()

    # Minimum length
    if len(lines) < 30:
        errors.append(f"validation_report.md too short: {len(lines)} lines (minimum 30)")

    # Must reference Phase 1 (structural validation)
    if "Phase 1" not in content and "phase 1" not in content.lower():
        errors.append("validation_report.md does not mention 'Phase 1' (structural validation)")

    # Must reference an actual operator directory path
    from scripts.fusion_ops.config import cfg
    ws = re.escape(str(cfg.workspace_root))
    path_pattern = re.compile(ws + r'/ops-\w+/')
    if not path_pattern.search(content):
        errors.append(
            f"validation_report.md does not reference any operator directory path "
            f"(expected {cfg.workspace_root}/ops-*/)"
        )

    return len(errors) == 0, errors


# ---------------------------------------------------------------------------
# Unified stage dispatcher
# ---------------------------------------------------------------------------

STAGE_VALIDATORS = {
    "requirements": ("spec.json", validate_spec),
    "design": ("design.md", validate_design),
    "precision_test": ("precision_report.json", validate_precision_report),
    "validate": ("validation_report.md", validate_validation_report),
}


def validate_stage(op_name: str, stage: str, output_dir: str = None) -> tuple[bool, list[str]]:
    """Run schema contract validation for a given stage.

    Args:
        op_name: Operator name
        stage: Pipeline stage name
        output_dir: Override output directory (default: OUTPUT_DIR/op_name)

    Returns:
        (passed, errors) tuple
    """
    if stage not in STAGE_VALIDATORS:
        return True, []  # No contract for this stage

    filename, validator = STAGE_VALIDATORS[stage]

    if output_dir:
        file_path = str(Path(output_dir) / filename)
    else:
        from scripts.fusion_ops.config import cfg
        file_path = str(cfg.output_dir / op_name / filename)

    return validator(file_path)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Layer 1: Schema Contract Validation")
    parser.add_argument("--check", required=True,
                        choices=["spec", "design", "precision", "validation"],
                        help="Type of artifact to validate")
    parser.add_argument("--file", required=True, help="Path to the file to validate")
    args = parser.parse_args()

    validators = {
        "spec": validate_spec,
        "design": validate_design,
        "precision": validate_precision_report,
        "validation": validate_validation_report,
    }

    passed, errors = validators[args.check](args.file)

    if passed:
        print(f"PASS — {args.check} contract validated: {args.file}")
        sys.exit(0)
    else:
        print(f"FAIL — {args.check} contract violations:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
