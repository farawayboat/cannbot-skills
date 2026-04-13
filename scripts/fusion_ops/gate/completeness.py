#!/usr/bin/env python3
"""Layer 3: Completeness Checks — detect skeleton/stub code.

Verifies that generated code contains substantive logic, not just
boilerplate that compiles but does nothing useful.

Usage:
    python scripts/completeness.py --check implement --op-dir /path/to/op
    python scripts/completeness.py --check design --file output/my_op/design.md --spec output/my_op/spec.json
"""

import argparse
import json
import re
import sys
from pathlib import Path

from scripts.fusion_ops.config import cfg
from scripts.fusion_ops.gate.direct_invoke import check_direct_scaffold

OUTPUT_DIR = cfg.output_dir


# ---------------------------------------------------------------------------
# Kernel code completeness
# ---------------------------------------------------------------------------

# Core AscendC operations that indicate real computation
CORE_KERNEL_OPS = {
    "DataCopy", "CopyIn", "CopyOut",
    "LocalTensor", "GlobalTensor",
    "pipe_barrier", "SetAtomicAdd",
    "EnQue", "DeQue",
    # MicroAPI / DAG style
    "Vec::", "Compute(",
    # Common computation primitives
    "Add(", "Mul(", "Sub(", "Div(",
    "Abs(", "Exp(", "Reciprocal(",
    "Cast(", "Duplicate(",
}

# Patterns that suggest stub/skeleton code
STUB_PATTERNS = [
    r"// TODO:?\s*(implement|fill|add|write)",
    r"// FIXME",
    r"pass\s*$",  # Python-style stub (shouldn't be in C++)
    r"return;\s*// stub",
    r"void\s+Process\s*\([^)]*\)\s*\{\s*\}",  # Empty Process()
]


def check_kernel_completeness(kernel_dir: Path) -> list[str]:
    """Check that kernel code has substantive computation logic."""
    errors = []

    # Find kernel source files
    kernel_files = list(kernel_dir.rglob("*.cpp")) + list(kernel_dir.rglob("*.h"))
    if not kernel_files:
        errors.append(f"No kernel source files (.cpp/.h) found in {kernel_dir}")
        return errors

    # Check each kernel file
    total_lines = 0
    core_ops_found = set()

    for kf in kernel_files:
        content = kf.read_text(encoding="utf-8", errors="replace")
        lines = content.splitlines()
        total_lines += len(lines)

        # Track core operations found
        for op in CORE_KERNEL_OPS:
            if op in content:
                core_ops_found.add(op)

        # Check for stub patterns
        for pattern in STUB_PATTERNS:
            match = re.search(pattern, content, re.MULTILINE)
            if match:
                rel_path = kf.relative_to(kernel_dir.parent) if kernel_dir.parent in kf.parents else kf.name
                errors.append(f"Stub pattern in {rel_path}: '{match.group()}'")

    # Must have at least some core operations
    if not core_ops_found:
        errors.append(
            "No core AscendC operations found in kernel code. "
            "Expected at least one of: DataCopy, LocalTensor, Vec::, pipe_barrier, "
            "EnQue, DeQue, Compute(, Add(, Mul(, etc."
        )

    # Kernel code must have substance (not just includes/boilerplate)
    if total_lines < 30:
        errors.append(
            f"Kernel code too short: {total_lines} total lines across "
            f"{len(kernel_files)} files (minimum 30)"
        )

    return errors


# ---------------------------------------------------------------------------
# Host code completeness
# ---------------------------------------------------------------------------

def check_host_completeness(op_dir: Path, op_name: str) -> list[str]:
    """Check that host code has substantive tiling and registration logic."""
    errors = []
    host_dir = op_dir / "op_host"

    if not host_dir.exists():
        errors.append(f"op_host/ directory not found at {op_dir}")
        return errors

    # Check _def.cpp
    def_files = list(host_dir.glob(f"*_def.cpp")) + list(host_dir.glob(f"*_def*.cpp"))
    if def_files:
        def_content = def_files[0].read_text(encoding="utf-8", errors="replace")

        # Must have OP_ADD macro
        if "OP_ADD" not in def_content:
            errors.append(f"{def_files[0].name}: missing OP_ADD macro (operator registration)")

        # Must have at least one Input() and one Output()
        input_count = len(re.findall(r'(?:->|\.)\s*Input\s*\(', def_content))
        output_count = len(re.findall(r'(?:->|\.)\s*Output\s*\(', def_content))
        if input_count == 0:
            errors.append(f"{def_files[0].name}: no Input() declarations found")
        if output_count == 0:
            errors.append(f"{def_files[0].name}: no Output() declarations found")

    # Check tiling files
    tiling_files = list(host_dir.rglob("*tiling*.cpp"))
    if tiling_files:
        for tf in tiling_files:
            content = tf.read_text(encoding="utf-8", errors="replace")
            has_tiling_logic = (
                "SetTilingKey" in content
                or "SetBlockDim" in content
                or "tilingData" in content
                or "tiling_data" in content
                or "TilingData" in content
            )
            if not has_tiling_logic:
                rel_path = tf.relative_to(op_dir)
                errors.append(
                    f"{rel_path}: no tiling logic found "
                    "(expected SetTilingKey, SetBlockDim, or TilingData)"
                )

    # Check CMakeLists.txt (top-level or op_host/ for ops-nn/cv/transformer)
    cmake = op_dir / "CMakeLists.txt"
    cmake_host = op_dir / "op_host" / "CMakeLists.txt"
    cmake_found = False
    compute_unit_found = False
    for cmake_path in (cmake, cmake_host):
        if cmake_path.exists():
            cmake_found = True
            cmake_content = cmake_path.read_text(encoding="utf-8", errors="replace")
            if "SUPPORT_COMPUTE_UNIT" in cmake_content or "COMPUTE_UNIT" in cmake_content:
                compute_unit_found = True
                break
    if not cmake_found:
        errors.append("CMakeLists.txt not found at operator root")
    elif not compute_unit_found:
        errors.append("CMakeLists.txt: missing SUPPORT_COMPUTE_UNIT")

    return errors


# ---------------------------------------------------------------------------
# Design completeness
# ---------------------------------------------------------------------------

def check_design_completeness(
    design_path: str, spec_path: str = None
) -> list[str]:
    """Check design.md for substantive content beyond schema requirements.

    This complements Layer 1 (schema) with content-level checks:
    - Must contain code blocks (pseudocode / examples)
    - Must reference spec inputs/outputs if spec is available
    """
    errors = []
    design = Path(design_path)

    if not design.exists():
        return [f"design.md not found: {design_path}"]

    content = design.read_text(encoding="utf-8", errors="replace")

    # Must contain at least one code block
    code_blocks = re.findall(r'```[\s\S]*?```', content)
    if not code_blocks:
        errors.append(
            "design.md contains no code blocks (``` ... ```). "
            "Expected at least pseudocode or computation examples."
        )

    # Cross-reference with spec if available
    if spec_path:
        spec = Path(spec_path)
        if spec.exists():
            try:
                with open(spec) as f:
                    spec_data = json.load(f)

                # Check that spec input/output names appear in design
                for inp in spec_data.get("inputs", []):
                    name = inp.get("name", "")
                    if name and name not in content:
                        errors.append(
                            f"design.md does not mention spec input '{name}'"
                        )

                for out in spec_data.get("outputs", []):
                    name = out.get("name", "")
                    if name and name not in content:
                        errors.append(
                            f"design.md does not mention spec output '{name}'"
                        )
            except (json.JSONDecodeError, KeyError):
                pass  # Spec parse error is not a completeness failure

    return errors


def check_direct_project_completeness(project_dir: Path, op_name: str) -> list[str]:
    """Check that a direct-invoke project has the minimum runnable scaffold."""
    errors = check_direct_scaffold(project_dir, op_name)

    asc_path = project_dir / f"{op_name}.asc"
    if asc_path.exists():
        content = asc_path.read_text(encoding="utf-8", errors="replace")
        if len(content.splitlines()) < 20:
            errors.append(
                f"{asc_path.name}: direct-invoke kernel too short "
                f"({len(content.splitlines())} lines, minimum 20)"
            )

    return errors


# ---------------------------------------------------------------------------
# Unified stage dispatcher
# ---------------------------------------------------------------------------

def check_stage(
    op_name: str,
    stage: str,
    repo: str = "ops-math",
    category: str = "math",
) -> tuple[bool, list[str]]:
    """Run completeness checks for a given stage.

    Returns:
        (passed, errors) tuple
    """
    op_dir = cfg.workspace_root / repo / category / op_name
    output_dir = OUTPUT_DIR / op_name
    all_errors = []

    if stage in ("implement", "implement_and_compile"):
        if op_dir.exists():
            kernel_dir = op_dir / "op_kernel"
            if kernel_dir.exists():
                all_errors.extend(check_kernel_completeness(kernel_dir))
            else:
                all_errors.append(f"op_kernel/ directory not found at {op_dir}")

            all_errors.extend(check_host_completeness(op_dir, op_name))

    elif stage == "design":
        design_path = str(output_dir / "design.md")
        spec_path = str(output_dir / "spec.json")
        all_errors.extend(check_design_completeness(design_path, spec_path))

    # Other stages don't have completeness checks yet
    passed = len(all_errors) == 0
    return passed, all_errors


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Layer 3: Completeness Checks")
    parser.add_argument("--check", required=True,
                        choices=["implement", "implement_and_compile", "design"],
                        help="Stage to check")
    parser.add_argument("--op-dir", help="Operator directory (for implement)")
    parser.add_argument("--file", help="Design.md path (for design)")
    parser.add_argument("--spec", help="spec.json path (for design cross-ref)")
    args = parser.parse_args()

    if args.check in ("implement", "implement_and_compile"):
        if not args.op_dir:
            parser.error("--op-dir required for implement check")
        op_dir = Path(args.op_dir)
        errors = []
        kernel_dir = op_dir / "op_kernel"
        if kernel_dir.exists():
            errors.extend(check_kernel_completeness(kernel_dir))
        else:
            errors.append(f"op_kernel/ not found at {op_dir}")
        errors.extend(check_host_completeness(op_dir, op_dir.name))

        if errors:
            print(f"FAIL — completeness violations for {args.check}:")
            for e in errors:
                print(f"  - {e}")
            sys.exit(1)
        else:
            print(f"PASS — completeness verified: {op_dir}")
            sys.exit(0)

    elif args.check == "design":
        if not args.file:
            parser.error("--file required for design check")
        errors = check_design_completeness(args.file, args.spec)

        if errors:
            print(f"FAIL — design completeness violations:")
            for e in errors:
                print(f"  - {e}")
            sys.exit(1)
        else:
            print(f"PASS — design completeness verified: {args.file}")
            sys.exit(0)


if __name__ == "__main__":
    main()
