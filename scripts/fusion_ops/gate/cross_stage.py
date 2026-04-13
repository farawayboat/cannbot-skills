#!/usr/bin/env python3
"""Layer 4: Cross-Stage Consistency — detect contradictions between stages.

Verifies that outputs from different pipeline stages are mutually consistent.
Catches cases where a later Agent blindly accepted incorrect upstream output.

Usage:
    python scripts/cross_stage.py --check implement --op my_op --repo ops-nn --category norm
    python scripts/cross_stage.py --check design --op my_op
"""

import argparse
import json
import re
import sys
from pathlib import Path

from scripts.fusion_ops.config import cfg
from scripts.fusion_ops.gate.direct_invoke import (
    extract_markdown_section,
    parse_fragment_table_from_kernel_decomposition,
)

OUTPUT_DIR = cfg.output_dir
WORKSPACE = cfg.workspace_root


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_spec(op_name: str) -> dict | None:
    """Load spec.json for an operator."""
    spec_path = OUTPUT_DIR / op_name / "spec.json"
    if not spec_path.exists():
        return None
    try:
        with open(spec_path) as f:
            return json.load(f)
    except (json.JSONDecodeError, KeyError):
        return None


def _count_def_inputs_outputs(def_content: str) -> tuple[int, int]:
    """Count Input() and Output() declarations in _def.cpp."""
    # Match patterns like ->Input("name") or .Input("name")
    inputs = len(re.findall(r'(?:->|\.)\s*Input\s*\(', def_content))
    outputs = len(re.findall(r'(?:->|\.)\s*Output\s*\(', def_content))
    return inputs, outputs


def _count_spec_required_ios(spec: dict) -> tuple[int, int]:
    """Count REQUIRED inputs and outputs in spec.json."""
    inputs = spec.get("inputs", [])
    outputs = spec.get("outputs", [])

    # Count only REQUIRED params (OPTIONAL ones may not appear in _def.cpp)
    req_inputs = sum(
        1 for i in inputs
        if i.get("param_type", "REQUIRED") == "REQUIRED"
    )
    req_outputs = sum(
        1 for o in outputs
        if o.get("param_type", "REQUIRED") == "REQUIRED"
    )

    return req_inputs, req_outputs


# ---------------------------------------------------------------------------
# implement vs spec (code vs requirements)
# ---------------------------------------------------------------------------

def check_implement_vs_spec(
    op_name: str, repo: str, category: str
) -> list[str]:
    """Verify implementation code is consistent with spec.json."""
    errors = []
    spec = _load_spec(op_name)
    if spec is None:
        return []  # Can't cross-check without spec

    op_dir = WORKSPACE / repo / category / op_name

    # Find _def.cpp
    def_files = list((op_dir / "op_host").rglob("*_def.cpp")) if (op_dir / "op_host").exists() else []
    if not def_files:
        return []  # No _def.cpp to check (may be valid for some patterns)

    def_content = def_files[0].read_text(encoding="utf-8", errors="replace")

    # Check input/output count consistency
    spec_inputs, spec_outputs = _count_spec_required_ios(spec)
    def_inputs, def_outputs = _count_def_inputs_outputs(def_content)

    if spec_inputs != def_inputs:
        errors.append(
            f"INPUT COUNT MISMATCH: spec.json declares {spec_inputs} required inputs "
            f"but _def.cpp has {def_inputs} Input() calls"
        )

    if spec_outputs != def_outputs:
        errors.append(
            f"OUTPUT COUNT MISMATCH: spec.json declares {spec_outputs} required outputs "
            f"but _def.cpp has {def_outputs} Output() calls"
        )

    # Check target_soc vs CMakeLists SUPPORT_COMPUTE_UNIT
    # Also check op_host/CMakeLists.txt (ops-nn/cv/transformer use two-level structure)
    target_socs = spec.get("target_soc", [])
    cmake_paths = [op_dir / "CMakeLists.txt", op_dir / "op_host" / "CMakeLists.txt"]
    cmake_contents = ""
    for cp in cmake_paths:
        if cp.exists():
            cmake_contents += cp.read_text(encoding="utf-8", errors="replace")
    if cmake_contents and target_socs:
        for soc in target_socs:
            if soc not in cmake_contents:
                errors.append(
                    f"SOC MISMATCH: spec.json targets '{soc}' but CMakeLists.txt "
                    f"does not contain it in SUPPORT_COMPUTE_UNIT"
                )

    # Check that spec input names appear in _def.cpp
    for inp in spec.get("inputs", []):
        name = inp.get("name", "")
        if name and inp.get("param_type") == "REQUIRED":
            # _def.cpp uses quoted names: Input("x1", ...)
            if f'"{name}"' not in def_content and f"'{name}'" not in def_content:
                # Also check CamelCase version
                camel = name.replace("_", " ").title().replace(" ", "")
                if f'"{camel}"' not in def_content and f'"{name}"' not in def_content:
                    errors.append(
                        f"INPUT NAME MISMATCH: spec.json input '{name}' not found "
                        f"in _def.cpp (expected \"{name}\" or \"{camel}\")"
                    )

    return errors


# ---------------------------------------------------------------------------
# design vs spec (design vs requirements)
# ---------------------------------------------------------------------------

def check_design_vs_spec(op_name: str) -> list[str]:
    """Verify design.md is consistent with spec.json."""
    errors = []
    spec = _load_spec(op_name)
    if spec is None:
        return []

    design_path = OUTPUT_DIR / op_name / "design.md"
    if not design_path.exists():
        return []

    content = design_path.read_text(encoding="utf-8", errors="replace")

    # Check paradigm consistency
    target_soc = spec.get("target_soc", [])
    paradigm = spec.get("paradigm", "")

    if "ascend950" in target_soc:
        # Design should mention regbase or arch35 for ascend950
        if paradigm == "regbase":
            if "regbase" not in content.lower() and "arch35" not in content.lower():
                errors.append(
                    "PARADIGM MISMATCH: spec targets ascend950 with regbase paradigm, "
                    "but design.md does not mention 'regbase' or 'arch35'"
                )

    if "ascend910b" in target_soc:
        if paradigm in ("pipeline", "membase", ""):
            if "pipeline" not in content.lower() and "910b" not in content:
                errors.append(
                    "PARADIGM MISMATCH: spec targets ascend910b, "
                    "but design.md does not mention 'pipeline' or '910b'"
                )

    # Check that all spec dtypes are discussed in design
    dtypes = spec.get("dtypes", [])
    for dt in dtypes:
        if dt not in content:
            errors.append(
                f"DTYPE COVERAGE GAP: spec lists dtype '{dt}' "
                f"but design.md does not mention it"
            )

    # Check reference_operators are mentioned in design
    ref_ops = spec.get("reference_operators", [])
    for op in ref_ops:
        if op not in content:
            errors.append(
                f"REFERENCE GAP: spec lists reference_operators '{op}' "
                f"but design.md does not mention it"
            )

    # Check reference_algorithm_cards are loaded (design should mention each algorithm)
    ref_algo_cards = spec.get("reference_algorithm_cards", [])
    for card in ref_algo_cards:
        if card not in content:
            errors.append(
                f"ALGORITHM CARD GAP: spec lists reference_algorithm_cards '{card}' "
                f"but design.md does not mention it — designer may have skipped the card"
            )

    # Check reference_template_card is reflected in design
    ref_tpl = spec.get("reference_template_card", "")
    if ref_tpl and ref_tpl not in content:
        errors.append(
            f"TEMPLATE CARD GAP: spec lists reference_template_card '{ref_tpl}' "
            f"but design.md does not mention it — designer may not have loaded the template"
        )

    return errors


def check_direct_design_vs_state(design_path: str | Path, fragment_mode: bool) -> list[str]:
    """Verify that direct-mode fragment state matches design.md content."""
    path = Path(design_path)
    if not path.exists():
        return [f"design.md not found: {path}"]

    content = path.read_text(encoding="utf-8", errors="replace")
    decomposition_section = extract_markdown_section(content, "## Kernel Decomposition")
    fragment_names = parse_fragment_table_from_kernel_decomposition(content)

    errors = []
    if decomposition_section is not None and not fragment_names:
        errors.append(
            "design.md declares Kernel Decomposition but does not contain a valid Fragment Table"
        )
    if fragment_mode and not fragment_names:
        errors.append(
            "fragment_mode enabled but design.md does not contain a valid Fragment Table"
        )
    if not fragment_mode and fragment_names:
        errors.append(
            "fragment_mode disabled but design.md declares Kernel Decomposition fragments"
        )

    return errors


# ---------------------------------------------------------------------------
# implement vs design (code vs design)
# ---------------------------------------------------------------------------

def check_implement_vs_design(
    op_name: str, repo: str, category: str
) -> list[str]:
    """Verify that files listed in design.md actually exist in code."""
    errors = []

    design_path = OUTPUT_DIR / op_name / "design.md"
    if not design_path.exists():
        return []

    op_dir = WORKSPACE / repo / category / op_name
    if not op_dir.exists():
        return []

    content = design_path.read_text(encoding="utf-8", errors="replace")

    # Find file list section
    file_list_start = None
    lines = content.splitlines()
    for i, line in enumerate(lines):
        if "文件清单" in line or "file list" in line.lower() or "文件列表" in line:
            file_list_start = i
            break

    if file_list_start is None:
        return []  # No file list to cross-check

    # Extract filenames from file list section
    # Look for lines with file paths (e.g., "- op_kernel/xxx_apt.cpp" or "| xxx.cpp |")
    file_pattern = re.compile(r'(\b(?:op_\w+/)?(?:[\w/]+\.(?:cpp|h|json|ini)))')
    listed_files = set()

    for line in lines[file_list_start:file_list_start + 40]:
        matches = file_pattern.findall(line)
        listed_files.update(matches)

    # Check each listed file exists (relative to op_dir, with recursive fallback)
    for listed in listed_files:
        # Skip config files (generated by skeleton)
        if "config/" in listed or "_binary.json" in listed or "_simplified_key.ini" in listed:
            continue

        # Skip kernel UT files — kernel unit tests are not required
        if "tests/ut/op_kernel/" in listed:
            continue

        # Skip example files — usage examples are optional, not required for compilation
        # Note: regex often extracts bare filenames without "examples/" prefix,
        # so also match on the test_aclnn_ naming pattern used by example files.
        if "examples/" in listed or Path(listed).name.startswith("test_aclnn_"):
            continue

        # Skip test files (bare filenames starting with test_)
        if Path(listed).name.startswith("test_"):
            continue

        # Skip external framework includes (atvoss/*, kernel_operator.h, etc.)
        if listed.startswith("atvoss/") or listed.startswith("kernel_"):
            continue

        # Skip skeleton-generated files referenced generically (bare _def.cpp, _infershape.cpp)
        if listed in ("_def.cpp", "_infershape.cpp"):
            continue

        # Skip optional naming variants (_tiling_data.h is alias for _struct.h in some designs)
        if Path(listed).name.endswith("_tiling_data.h"):
            continue

        # Skip files from reference operators (bare filename from a different op)
        # e.g., 'atan_apt.cpp' referenced in reduce_prod's design.md
        listed_stem = Path(listed).stem
        if "/" not in listed and op_name not in listed_stem and "_" in listed_stem:
            if any(listed.endswith(sfx) for sfx in ("_apt.cpp", "_regbase.h", "_dag.h", "_struct.h", "_tiling_data.h", "_tiling_key.h")):
                continue

        full_path = op_dir / listed
        if not full_path.exists():
            # Fallback 1: search recursively for the exact filename
            basename = Path(listed).name
            found = list(op_dir.rglob(basename))
            if not found:
                # Fallback 2: check if same directory has any file with same
                # extension (handles implementer renaming, e.g. tril_base.h
                # → triangulator_base.h)
                parent_rel = str(Path(listed).parent)
                ext = Path(listed).suffix
                parent_dir = op_dir / parent_rel
                if parent_dir.is_dir() and list(parent_dir.glob(f"*{ext}")):
                    continue  # sibling files exist — likely renamed
                errors.append(
                    f"DESIGN-CODE GAP: design.md lists '{listed}' "
                    f"but file not found in {op_dir}"
                )

    return errors


# ---------------------------------------------------------------------------
# Unified stage dispatcher
# ---------------------------------------------------------------------------

def check(
    op_name: str,
    stage: str,
    repo: str = "ops-math",
    category: str = "math",
) -> tuple[bool, list[str]]:
    """Run cross-stage consistency checks for a given stage.

    Returns:
        (passed, errors) tuple
    """
    all_errors = []

    if stage in ("implement", "implement_and_compile"):
        all_errors.extend(check_implement_vs_spec(op_name, repo, category))
        all_errors.extend(check_implement_vs_design(op_name, repo, category))

    elif stage == "design":
        all_errors.extend(check_design_vs_spec(op_name))

    # requirements stage has no prior stage to cross-check against

    passed = len(all_errors) == 0
    return passed, all_errors


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Layer 4: Cross-Stage Consistency Checks")
    parser.add_argument("--check", required=True,
                        choices=["implement", "implement_and_compile", "design"],
                        help="Stage to cross-check")
    parser.add_argument("--op", required=True, help="Operator name")
    parser.add_argument("--repo", default="ops-math", help="Target repository")
    parser.add_argument("--category", default="math", help="Operator category")
    args = parser.parse_args()

    passed, errors = check(
        op_name=args.op,
        stage=args.check,
        repo=args.repo,
        category=args.category,
    )

    if passed:
        print(f"PASS — cross-stage consistency verified for {args.check}: {args.op}")
        sys.exit(0)
    else:
        print(f"FAIL — cross-stage consistency violations:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
