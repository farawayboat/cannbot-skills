#!/usr/bin/env python3
"""Unified gate check for the interactive operator development flow.

Provides deterministic verification at 5 key step junctions, calling
existing verification scripts (contracts, completeness, cross_stage,
build_verify, test_integrity) through their Python APIs.

Gate points:
  post_spec      — After Step 1.4 (spec.json generated)
  post_design    — After Step 2.1 (design.md generated)
  post_implement — After Step 3.1 (implementer finished)
  post_compile   — After Step 4.2 (build.sh completed)
  pre_test       — Before Step 4.4/4.5 (test execution)

Usage:
  python scripts/gate/check.py --gate post_spec      --op <op_name>
  python scripts/gate/check.py --gate post_design    --op <op_name>
  python scripts/gate/check.py --gate post_implement --op <op_name> --repo <repo> --category <cat>
  python scripts/gate/check.py --gate post_compile   --op <op_name> --repo-path <path> --soc <soc> [--build-output <file>]
  python scripts/gate/check.py --gate pre_test       --op <op_name> --soc <soc> --cann <path> --vendor <vendor>

Exit codes:
  0 = All checks passed
  1 = One or more checks failed (blocking)
"""

import argparse
import re
import sys
from pathlib import Path

from scripts.fusion_ops.config import cfg

AGENT_DIR = cfg.project_root
OUTPUT_DIR = cfg.output_dir
WORKSPACE = cfg.workspace_root


# ---------------------------------------------------------------------------
# Output formatting
# ---------------------------------------------------------------------------

def _format_results(gate_name: str, results: list[tuple[str, bool, str]]) -> str:
    """Format check results into a unified output string.

    Args:
        gate_name: Gate identifier (e.g., "post_spec")
        results: List of (check_label, passed, message) tuples
    """
    total = len(results)
    passed = sum(1 for _, ok, _ in results if ok)
    failed = total - passed
    status = "PASSED" if failed == 0 else "FAILED"

    lines = [f"[GATE {gate_name}] {total} checks, {passed} passed, {failed} failed — {status}"]

    for label, ok, msg in results:
        icon = "\u2713" if ok else "\u2717"
        lines.append(f"  {icon} {label}: {msg}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Gate: post_spec
# ---------------------------------------------------------------------------

SPEC_SUGGESTED_ACTION = (
    "SUGGESTED ACTION: Fix spec.json errors, then MasterAgent 重新执行 Step 1（需求分析）"
    "to regenerate, or manually edit output/{op}/spec.json."
)


def gate_post_spec(op_name: str) -> tuple[bool, str]:
    """Validate spec.json after Step 1.4."""
    from scripts.fusion_ops.gate.contracts import validate_spec

    spec_path = OUTPUT_DIR / op_name / "spec.json"
    results = []

    if not spec_path.exists():
        results.append(("L1-Schema", False, f"spec.json not found: {spec_path}"))
        output = _format_results("post_spec", results)
        return False, f"{output}\n\n{SPEC_SUGGESTED_ACTION}"

    ok, errors = validate_spec(str(spec_path))
    if ok:
        results.append(("L1-Schema", True, "spec.json schema valid"))
    else:
        for e in errors:
            results.append(("L1-Schema", False, e))

    output = _format_results("post_spec", results)
    all_passed = all(ok for _, ok, _ in results)

    if not all_passed:
        output += f"\n\n{SPEC_SUGGESTED_ACTION}"

    return all_passed, output


# ---------------------------------------------------------------------------
# Gate: post_design
# ---------------------------------------------------------------------------

DESIGN_SUGGESTED_ACTION = (
    "SUGGESTED ACTION: MasterAgent 重新执行 Step 2.1（设计）to fix design.md. "
    "Pass the specific errors above as context."
)


def gate_post_design(op_name: str) -> tuple[bool, str]:
    """Validate design.md after Step 2.1."""
    from scripts.fusion_ops.gate.contracts import validate_design
    from scripts.fusion_ops.gate.completeness import check_design_completeness
    from scripts.fusion_ops.gate.cross_stage import check_design_vs_spec

    design_path = OUTPUT_DIR / op_name / "design.md"
    spec_path = OUTPUT_DIR / op_name / "spec.json"
    results = []

    if not design_path.exists():
        results.append(("L1-Schema", False, f"design.md not found: {design_path}"))
        output = _format_results("post_design", results)
        return False, f"{output}\n\n{DESIGN_SUGGESTED_ACTION}"

    # L1: Schema contract
    ok, errors = validate_design(str(design_path))
    if ok:
        results.append(("L1-Schema", True, "design.md structure valid"))
    else:
        for e in errors:
            results.append(("L1-Schema", False, e))

    # L3: Completeness (code blocks, spec cross-ref)
    comp_errors = check_design_completeness(
        str(design_path),
        str(spec_path) if spec_path.exists() else None,
    )
    if not comp_errors:
        results.append(("L3-Completeness", True, "design has code blocks and references spec I/O"))
    else:
        for e in comp_errors:
            results.append(("L3-Completeness", False, e))

    # L4: Cross-stage (paradigm, dtype coverage)
    cs_errors = check_design_vs_spec(op_name)
    if not cs_errors:
        results.append(("L4-CrossStage", True, "design consistent with spec (paradigm, dtypes)"))
    else:
        for e in cs_errors:
            results.append(("L4-CrossStage", False, e))

    output = _format_results("post_design", results)
    all_passed = all(ok for _, ok, _ in results)

    if not all_passed:
        output += f"\n\n{DESIGN_SUGGESTED_ACTION}"

    return all_passed, output


# ---------------------------------------------------------------------------
# Gate: post_plan
# ---------------------------------------------------------------------------

PLAN_SUGGESTED_ACTION = (
    "SUGGESTED ACTION: MasterAgent 重新执行 Step 2.5（计划）to fix implementation_plan.md. "
    "Pass the specific errors above as context."
)


def gate_post_plan(op_name: str) -> tuple[bool, str]:
    """Validate implementation_plan.md after Step 2.5."""
    plan_path = OUTPUT_DIR / op_name / "implementation_plan.md"
    design_path = OUTPUT_DIR / op_name / "design.md"
    results = []

    if not plan_path.exists():
        results.append(("L0-Exists", False, f"implementation_plan.md not found: {plan_path}"))
        output = _format_results("post_plan", results)
        return False, f"{output}\n\n{PLAN_SUGGESTED_ACTION}"

    content = plan_path.read_text(encoding="utf-8", errors="replace")

    # Check: has Phase 1 and Phase 2 sections
    has_phase1 = bool(re.search(r'## Phase 1', content))
    has_phase2 = bool(re.search(r'## Phase 2', content))
    if has_phase1 and has_phase2:
        results.append(("L1-Phases", True, "Plan has Phase 1 and Phase 2 sections"))
    else:
        missing = []
        if not has_phase1:
            missing.append("Phase 1")
        if not has_phase2:
            missing.append("Phase 2")
        results.append(("L1-Phases", False, f"Missing sections: {', '.join(missing)}"))

    # Check: each Task has verification command
    tasks = re.findall(r'### Task \d+\.\d+:.*', content)
    task_sections = re.split(r'### Task \d+\.\d+:', content)[1:]  # skip preamble
    tasks_without_verify = []
    for i, section in enumerate(task_sections):
        if not re.search(r'(?:验证|Verify|build\.sh|gate_check)', section, re.IGNORECASE):
            task_label = tasks[i].strip() if i < len(tasks) else f"Task {i+1}"
            tasks_without_verify.append(task_label)

    if not tasks_without_verify:
        results.append(("L2-Verification", True, f"All {len(tasks)} tasks have verification commands"))
    else:
        results.append((
            "L2-Verification", False,
            f"{len(tasks_without_verify)} task(s) missing verification: "
            f"{', '.join(tasks_without_verify[:3])}"
        ))

    # Check: no placeholder markers
    placeholder_pat = re.compile(
        r'\bTODO\b|\bTBD\b|\bPLACEHOLDER\b(?!::|\.(?:h|cpp|md))',
        re.IGNORECASE,
    )
    placeholders = placeholder_pat.findall(content)
    if not placeholders:
        results.append(("L1-NoPlaceholders", True, "No TODO/TBD/PLACEHOLDER markers found"))
    else:
        results.append(("L1-NoPlaceholders", False, f"Found {len(placeholders)} placeholder markers"))

    # Check: plan references design.md (cross-stage consistency)
    if design_path.exists():
        design_content = design_path.read_text(encoding="utf-8", errors="replace")
        # Match op-specific source filenames: {op_name}_suffix.{ext}
        # Excludes SDK/framework headers (kernel_tiling.h, elewise_tiling.h etc.)
        _op = re.escape(op_name)
        _file_pat = rf'(?:^|[/`"\s])({_op}(?:_apt|_regbase|_tiling[_a-z0-9]*|_struct|_def|_infershape|_dag)\.(?:cpp|h|cc))\b'
        design_files = re.findall(_file_pat, design_content)
        plan_files = re.findall(_file_pat, content)
        if design_files:
            covered = set(plan_files) & set(design_files)
            if len(covered) >= len(set(design_files)) * 0.8:
                results.append(("L4-DesignCoverage", True,
                    f"Plan covers {len(covered)}/{len(set(design_files))} design.md files"))
            else:
                missing_files = set(design_files) - set(plan_files)
                results.append(("L4-DesignCoverage", False,
                    f"Plan missing {len(missing_files)} files from design.md: "
                    f"{', '.join(list(missing_files)[:5])}"))

    output = _format_results("post_plan", results)
    all_passed = all(ok for _, ok, _ in results)

    if not all_passed:
        output += f"\n\n{PLAN_SUGGESTED_ACTION}"

    return all_passed, output


# ---------------------------------------------------------------------------
# Gate: post_implement
# ---------------------------------------------------------------------------

IMPLEMENT_SUGGESTED_ACTION = (
    "SUGGESTED ACTION: Re-dispatch implementer to fix the errors above, "
    "or dispatch compile_debugger if the issues are structural."
)

def _load_vec_whitelist() -> set[str]:
    """Parse valid Vec:: operations from api_whitelist.md §D at runtime.

    Single source of truth: the whitelist file itself.
    Never hardcode API names — if the whitelist changes, the gate follows.
    """
    whitelist_path = AGENT_DIR / "docs" / "knowledge" / "api_whitelist.md"
    if not whitelist_path.exists():
        return set()  # Cannot validate without whitelist

    content = whitelist_path.read_text(encoding="utf-8", errors="replace")

    # Extract §D section (between "## §D" and the next "## §" or "---")
    section_match = re.search(
        r'## §D\b.*?\n(.*?)(?=\n## §|\n---|\Z)',
        content, re.DOTALL,
    )
    if not section_match:
        return set()

    section = section_match.group(1)
    # Extract backtick-quoted identifiers: `Name`
    ops = set(re.findall(r'`(\w+)`', section))
    # Also pick up comma-separated bare names in the speed-lookup line
    speed_match = re.search(r'\*\*速查\*\*[：:]?\s*(.+)', section)
    if speed_match:
        ops.update(
            name.strip().strip('`')
            for name in speed_match.group(1).split(',')
            if name.strip().strip('`')
        )
    return ops


def _check_dag_vec_whitelist(kernel_dir: Path) -> list[str]:
    """Check _dag.h files for Vec:: calls not in the API whitelist.

    Vec:: is a framework namespace — user code cannot define Vec:: symbols,
    so any Vec::Xxx not in the whitelist is a hallucinated API.
    The whitelist is loaded from api_whitelist.md at runtime (single source of truth).
    """
    errors = []
    dag_files = list(kernel_dir.rglob("*_dag.h"))
    if not dag_files:
        return errors

    whitelist = _load_vec_whitelist()
    if not whitelist:
        return errors  # Cannot validate if whitelist unavailable

    for f in dag_files:
        try:
            content = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel_path = f.relative_to(kernel_dir.parent)

        for m in re.finditer(r'\bVec::(\w+)', content):
            op_name = m.group(1)
            if op_name not in whitelist:
                line_no = content[:m.start()].count('\n') + 1
                errors.append(
                    f"{rel_path}:{line_no}: Vec::{op_name} 不在 API 白名单中 "
                    f"(api_whitelist.md §D 列出了全部有效 Vec:: 操作)"
                )

    return errors


def gate_post_implement(
    op_name: str, repo: str, category: str
) -> tuple[bool, str]:
    """Validate implementation after Step 3.1."""
    from scripts.fusion_ops.gate.completeness import check_kernel_completeness, check_host_completeness
    from scripts.fusion_ops.gate.cross_stage import check_implement_vs_spec, check_implement_vs_design

    op_dir = WORKSPACE / repo / category / op_name
    results = []

    if not op_dir.exists():
        results.append(("L0-Exists", False, f"Operator directory not found: {op_dir}"))
        output = _format_results("post_implement", results)
        return False, f"{output}\n\n{IMPLEMENT_SUGGESTED_ACTION}"

    results.append(("L0-Exists", True, f"Operator directory exists: {op_dir}"))

    # L3: Kernel completeness
    kernel_dir = op_dir / "op_kernel"
    if kernel_dir.exists():
        kerr = check_kernel_completeness(kernel_dir)
        if not kerr:
            results.append(("L3-Kernel", True, "Kernel code has core AscendC operations"))
        else:
            for e in kerr:
                results.append(("L3-Kernel", False, e))
    else:
        results.append(("L3-Kernel", False, f"op_kernel/ directory not found at {op_dir}"))

    # L3: Host completeness
    herr = check_host_completeness(op_dir, op_name)
    if not herr:
        results.append(("L3-Host", True, "Host code has OP_ADD, Input/Output, tiling logic"))
    else:
        for e in herr:
            results.append(("L3-Host", False, e))

    # L4: implement vs spec
    cs_spec_errors = check_implement_vs_spec(op_name, repo, category)
    if not cs_spec_errors:
        results.append(("L4-vs-Spec", True, "Code consistent with spec (I/O count, SoC, names)"))
    else:
        for e in cs_spec_errors:
            results.append(("L4-vs-Spec", False, e))

    # L4: implement vs design
    cs_design_errors = check_implement_vs_design(op_name, repo, category)
    if not cs_design_errors:
        results.append(("L4-vs-Design", True, "Files listed in design.md exist in code"))
    else:
        for e in cs_design_errors:
            results.append(("L4-vs-Design", False, e))

    # L5: DAG Vec:: whitelist check (for _dag.h files)
    kernel_dir = op_dir / "op_kernel"
    if kernel_dir.exists():
        dag_errors = _check_dag_vec_whitelist(kernel_dir)
        if dag_errors:
            for e in dag_errors:
                results.append(("L5-VecWhitelist", False, e))
        elif list(kernel_dir.rglob("*_dag.h")):
            results.append(("L5-VecWhitelist", True, "All Vec:: operations are in the whitelist"))

    output = _format_results("post_implement", results)
    all_passed = all(ok for _, ok, _ in results)

    if not all_passed:
        output += f"\n\n{IMPLEMENT_SUGGESTED_ACTION}"

    return all_passed, output


# ---------------------------------------------------------------------------
# Gate: post_compile
# ---------------------------------------------------------------------------

COMPILE_SUGGESTED_ACTION = (
    "SUGGESTED ACTION: Check build_out/ for missing kernel .o files. "
    "Dispatch compile_debugger if OPC failures detected."
)


def gate_post_compile(
    op_name: str, repo_path: str, soc: str, build_output: str = ""
) -> tuple[bool, str]:
    """Validate build artifacts after Step 4.2."""
    from scripts.fusion_ops.gate.build_verify import verify_build

    results = []

    v = verify_build(
        op_name=op_name,
        soc=soc,
        repo=repo_path,
        build_output=build_output,
    )

    # Log errors
    if v.log_errors:
        for e in v.log_errors:
            results.append(("Build-Log", False, e))
    else:
        results.append(("Build-Log", True, "No errors in build log"))

    # OPC failures
    if v.opc_failures:
        for f in v.opc_failures:
            results.append(("OPC-Check", False, f))
    else:
        results.append(("OPC-Check", True, "No OPC 'not generated' warnings"))

    # Kernel binary verification
    if v.expected_binaries:
        if v.missing_binaries:
            results.append((
                "Kernel-Binary", False,
                f"Missing {len(v.missing_binaries)}/{len(v.expected_binaries)} "
                f"kernel binaries: {v.missing_binaries[:5]}"
            ))
        else:
            results.append((
                "Kernel-Binary", True,
                f"All {len(v.expected_binaries)} expected kernel binaries found"
            ))
    else:
        results.append((
            "Kernel-Binary", True,
            "No _binary.json found (cannot verify kernel .o, assuming OK)"
        ))

    # Package check
    if v.package_exists:
        results.append(("Package", True, "Operator package (.run) found"))
    else:
        results.append(("Package", False, "Operator package (.run) not found in build output"))

    output = _format_results("post_compile", results)
    all_passed = all(ok for _, ok, _ in results)

    if not all_passed:
        output += f"\n\n{COMPILE_SUGGESTED_ACTION}"

    return all_passed, output


# ---------------------------------------------------------------------------
# Gate: pre_test
# ---------------------------------------------------------------------------

PRE_TEST_SUGGESTED_ACTION = (
    "SUGGESTED ACTION: Install operator .run package to CANN path, "
    "sync 4 file types (proto lib, op_api lib, binary_info_config.json, kernel .o), "
    "and verify ASCEND_CUSTOM_OPP_PATH has no ':'."
)


def gate_pre_test(
    op_name: str, soc: str, cann: str, vendor: str,
    repo: str = None,
) -> tuple[bool, str]:
    """Validate test environment before Step 4.4/4.5."""
    from scripts.fusion_ops.gate.test_integrity import pre_check

    results = []
    cann_path = Path(cann)

    if not cann_path.exists():
        results.append(("Env-CANN", False, f"CANN path does not exist: {cann}"))
        output = _format_results("pre_test", results)
        return False, f"{output}\n\n{PRE_TEST_SUGGESTED_ACTION}"

    repo_path = Path(repo) if repo else None
    pc = pre_check(
        op_name=op_name,
        soc=soc,
        cann=cann_path,
        vendor=vendor,
        repo=repo_path,
    )

    for check_id in sorted(pc.checks.keys()):
        passed = pc.checks[check_id]
        msg = pc.messages[check_id]
        results.append((check_id, passed, msg))

    output = _format_results("pre_test", results)
    all_passed = all(ok for _, ok, _ in results)

    if not all_passed:
        output += f"\n\n{PRE_TEST_SUGGESTED_ACTION}"

    return all_passed, output


# ---------------------------------------------------------------------------
# Gate: post_fragment_batch (direct mode)
# ---------------------------------------------------------------------------

FRAGMENT_BATCH_SUGGESTED_ACTION = (
    "SUGGESTED ACTION: Fix fragment validation outputs under fragments/, "
    "then rerun the direct-invoke fragment batch gate."
)


def gate_post_fragment_batch(project_dir: Path, op_name: str) -> tuple[bool, str]:
    """Validate direct-invoke fragment batch outputs."""
    from scripts.fusion_ops.gate.direct_invoke import (
        check_fragment_batch,
        parse_fragment_table_from_kernel_decomposition,
    )

    design_path = project_dir.parent / "design.md"
    fragments_root = project_dir
    results = []

    if not design_path.exists():
        results.append(("L0-Exists", False, f"design.md not found: {design_path}"))
        output = _format_results("post_fragment_batch", results)
        return False, f"{output}\n\n{FRAGMENT_BATCH_SUGGESTED_ACTION}"

    fragment_names = parse_fragment_table_from_kernel_decomposition(
        design_path.read_text(encoding="utf-8", errors="replace")
    )
    if not fragment_names:
        results.append(("L1-FragmentTable", False, "design.md does not contain a valid Fragment Table"))
        output = _format_results("post_fragment_batch", results)
        return False, f"{output}\n\n{FRAGMENT_BATCH_SUGGESTED_ACTION}"

    results.append(("L1-FragmentTable", True, f"Found {len(fragment_names)} fragment(s): {', '.join(fragment_names)}"))

    fragment_errors = check_fragment_batch(fragments_root, fragment_names)
    if not fragment_errors:
        results.append(("L2-FragmentReports", True, "All fragment validation reports are strict PASS"))
    else:
        for error in fragment_errors:
            results.append(("L2-FragmentReports", False, error))

    output = _format_results("post_fragment_batch", results)
    all_passed = all(ok for _, ok, _ in results)
    if not all_passed:
        output += f"\n\n{FRAGMENT_BATCH_SUGGESTED_ACTION}"
    return all_passed, output


# ---------------------------------------------------------------------------
# Gate: post_compile_direct (direct mode)
# ---------------------------------------------------------------------------

COMPILE_DIRECT_SUGGESTED_ACTION = (
    "SUGGESTED ACTION: Fix the direct-invoke project scaffold or rebuild until "
    "build/<op_name> exists and is non-empty."
)


def gate_post_compile_direct(project_dir: Path, op_name: str) -> tuple[bool, str]:
    """Validate direct-invoke compile outputs."""
    from scripts.fusion_ops.gate.completeness import check_direct_project_completeness

    results = []

    completeness_errors = check_direct_project_completeness(project_dir, op_name)
    if not completeness_errors:
        results.append(("L1-DirectProject", True, "Direct-invoke project scaffold is complete"))
    else:
        for error in completeness_errors:
            results.append(("L1-DirectProject", False, error))

    binary_path = project_dir / "build" / op_name
    if not binary_path.exists():
        results.append(("L2-Binary", False, f"Direct-invoke binary not found: {binary_path}"))
    elif binary_path.stat().st_size <= 0:
        results.append(("L2-Binary", False, f"Direct-invoke binary is empty: {binary_path}"))
    else:
        results.append(("L2-Binary", True, f"Direct-invoke binary exists and is non-empty: {binary_path}"))

    output = _format_results("post_compile_direct", results)
    all_passed = all(ok for _, ok, _ in results)
    if not all_passed:
        output += f"\n\n{COMPILE_DIRECT_SUGGESTED_ACTION}"
    return all_passed, output


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

GATES = {
    "post_spec": "After Step 1.4: validate spec.json",
    "post_design": "After Step 2.1: validate design.md",
    "post_plan": "After Step 2.5: validate implementation_plan.md",
    "post_implement": "After Step 3.1: validate implementation code",
    "post_compile": "After Step 4.2: verify build artifacts",
    "pre_test": "Before Step 4.4/4.5: verify test environment",
}
GATES.update({
    "post_fragment_batch": "After D4.5b: validate direct-mode fragment outputs",
    "post_compile_direct": "After D5.1: validate direct-mode compile outputs",
})

GATE_STATE_EFFECTS = {
    "post_spec": {"step": "D1", "flags": {}},
    "post_design": {"step": "D2", "flags": {}},
    "post_fragment_batch": {"step": "D4.5b", "flags": {"all_fragments_passed": True}},
    "post_compile_direct": {"step": "D5.1", "flags": {"compile_passed": True}},
}


def _persist_gate_success(gate_name: str, state_file: Path) -> None:
    """Persist gate-owned step/flag writes after a successful gate."""
    from scripts.fusion_ops.gate.state import confirm_flag, pass_step

    effect = GATE_STATE_EFFECTS.get(gate_name)
    if not effect:
        return

    pass_step(state_file, effect["step"], actor="gate")
    for flag_name, value in effect["flags"].items():
        confirm_flag(state_file, flag_name, value, actor="gate")


def main():
    parser = argparse.ArgumentParser(
        description="Unified gate check for interactive operator development flow",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(f"  {k:20s} {v}" for k, v in GATES.items()),
    )
    parser.add_argument(
        "--gate", required=True, choices=sorted(GATES.keys()),
        help="Gate point to check",
    )
    parser.add_argument(
        "--mode", choices=("full", "direct"), default="full",
        help="Workflow mode for gate routing",
    )
    parser.add_argument("--op", required=True, help="Operator name")
    parser.add_argument(
        "--project-dir",
        default=None,
        help="Direct-mode project directory or fragments root, depending on the selected gate",
    )
    parser.add_argument("--state-file", default=None, type=Path, help="workflow_state.json path")
    parser.add_argument("--repo", default=None, help="Repository name (e.g., ops-math)")
    parser.add_argument("--category", default=None, help="Category within repo (e.g., math)")
    parser.add_argument("--repo-path", default=None, help="Full repo path (for post_compile)")
    parser.add_argument("--soc", default="ascend950", help="Target SoC")
    parser.add_argument("--cann", default=None, help="CANN installation path")
    parser.add_argument("--vendor", default="custom_nn", help="Vendor name")
    parser.add_argument(
        "--build-output", default=None,
        help="Path to file containing build.sh stdout+stderr (for post_compile)",
    )

    args = parser.parse_args()

    if args.gate == "post_spec":
        ok, output = gate_post_spec(args.op)

    elif args.gate == "post_design":
        ok, output = gate_post_design(args.op)

    elif args.gate == "post_plan":
        ok, output = gate_post_plan(args.op)

    elif args.gate == "post_implement":
        if not args.repo or not args.category:
            parser.error("--repo and --category are required for post_implement")
        ok, output = gate_post_implement(args.op, args.repo, args.category)

    elif args.gate == "post_compile":
        if not args.repo_path:
            # Derive from --repo if given
            if args.repo:
                repo_path = str(WORKSPACE / args.repo)
            else:
                parser.error("--repo-path or --repo is required for post_compile")
        else:
            repo_path = args.repo_path

        build_output = ""
        if args.build_output:
            bo_path = Path(args.build_output)
            if bo_path.exists():
                build_output = bo_path.read_text(errors="replace")

        ok, output = gate_post_compile(args.op, repo_path, args.soc, build_output)

    elif args.gate == "pre_test":
        if not args.cann:
            parser.error("--cann is required for pre_test")
        repo_arg = None
        if args.repo:
            repo_arg = str(WORKSPACE / args.repo)
        ok, output = gate_pre_test(
            args.op, args.soc, args.cann, args.vendor, repo_arg,
        )

    elif args.gate == "post_fragment_batch":
        if args.mode != "direct":
            parser.error("--mode direct is required for post_fragment_batch")
        if not args.project_dir:
            parser.error("--project-dir is required for post_fragment_batch")
        ok, output = gate_post_fragment_batch(Path(args.project_dir), args.op)

    elif args.gate == "post_compile_direct":
        if args.mode != "direct":
            parser.error("--mode direct is required for post_compile_direct")
        if not args.project_dir:
            parser.error("--project-dir is required for post_compile_direct")
        ok, output = gate_post_compile_direct(Path(args.project_dir), args.op)

    else:
        parser.error(f"Unknown gate: {args.gate}")
        return

    if ok and args.state_file:
        try:
            _persist_gate_success(args.gate, args.state_file)
        except (ValueError, FileNotFoundError) as exc:
            print(output)
            print(f"STATE WRITE FAILED: {exc}", file=sys.stderr)
            sys.exit(1)

    print(output)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
