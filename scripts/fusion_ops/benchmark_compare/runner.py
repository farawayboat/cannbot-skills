#!/usr/bin/env python3
"""Orchestrator: run the full comparison pipeline for an operator.

Gate checks are unified via gates.py (which calls scripts.gate_check).
Gate failure = blocking — no graceful degradation.
"""

import json
import os
import shutil
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .code_diff import code_diff
from .build_install import build_and_install
from .cannsim_runner import run_both_versions
from . import gates
from .performance import compare_performance
from .report import generate_comparison_report
from scripts.fusion_ops.config import cfg

REPO_VENDOR_MAP_FOR_TEST = {
    "ops-math": "custom_math",
    "ops-nn": "custom_nn",
    "ops-cv": "custom_cv",
    "ops-transformer": "custom_nn_nn",
}

PROJECT_ROOT = cfg.project_root
OUTPUT_DIR = cfg.output_dir
CANN_BENCHMARK = cfg.cann_benchmark or cfg.cann_home

REPO_VENDOR_MAP = {
    "ops-math": "custom_math",
    "ops-nn": "custom_nn",
    "ops-cv": "custom_cv",
    "ops-transformer": "custom_nn_nn",
}


def _load_op_metadata(op_name: str) -> dict | None:
    """Load operator metadata from spec.json, benchmark manifest, or repo scan."""
    spec_path = OUTPUT_DIR / op_name / "spec.json"
    if spec_path.exists():
        with open(spec_path) as f:
            return json.load(f)

    # Fallback: scan repos to find the operator directory
    from .build_install import REPOS
    for repo_name, repo_path in REPOS.items():
        if not repo_path.is_dir():
            continue
        for category_dir in repo_path.iterdir():
            if not category_dir.is_dir() or category_dir.name.startswith("."):
                continue
            op_dir = category_dir / op_name
            if op_dir.is_dir():
                return {
                    "repo": repo_name,
                    "category": category_dir.name,
                    "target_soc": ["ascend950"],
                }
    return None


def compare_single(
    op_name: str,
    shapes: list[list[int]] | None = None,
    dtypes: list[str] | None = None,
    code_only: bool = False,
    compile_only: bool = False,
    output_dir: Path | None = None,
    cann: Path = CANN_BENCHMARK,
):
    """Run full comparison pipeline for a single operator."""
    output_dir = output_dir or OUTPUT_DIR / op_name
    output_dir.mkdir(parents=True, exist_ok=True)

    meta = _load_op_metadata(op_name)
    repo = meta.get("repo", "ops-nn") if meta else "ops-nn"
    category = meta.get("category", "") if meta else ""
    soc = meta.get("target_soc", ["ascend950"])[0] if meta else "ascend950"

    original_dir = output_dir / "original"
    generated_dir = output_dir / "generated"

    # Fallback: if generated/ doesn't exist, use live repo path
    if not generated_dir.is_dir():
        from .build_install import REPOS
        repo_path = REPOS.get(repo)
        if repo_path and category:
            live_path = repo_path / category / op_name
            if live_path.is_dir():
                generated_dir = live_path
                print(f"  (Using live repo as generated: {generated_dir})")

    print(f"\n{'='*60}")
    print(f" Benchmark Comparison: {op_name}")
    print(f"{'='*60}")

    gate_results = []

    # [1/N] Optional gates: post_spec + post_design (record but don't block)
    spec_path = OUTPUT_DIR / op_name / "spec.json"
    design_path = OUTPUT_DIR / op_name / "design.md"

    if spec_path.exists():
        print("\n[gate] post_spec...")
        gr = gates.run_post_spec(op_name)
        gate_results.append(gr)
        _print_gate_result(gr)

    if design_path.exists():
        print("[gate] post_design...")
        gr = gates.run_post_design(op_name)
        gate_results.append(gr)
        _print_gate_result(gr)

    # [2/N] post_implement gate (mandatory — all modes)
    print("[gate] post_implement...")
    gr = gates.run_post_implement(op_name, repo, category)
    gate_results.append(gr)
    _print_gate_result(gr)
    if not gr["passed"]:
        print("  BLOCKED: post_implement gate failed. Stopping.")
        generate_comparison_report(op_name, {}, None, None, output_dir,
                                   gate_results=gate_results)
        print(f"\nReport: {output_dir / 'comparison_report.md'}")
        return

    # [3/N] Code diff
    print("\n[step] Code structure comparison...")
    diff_result = code_diff(op_name, original_dir, generated_dir)
    with open(output_dir / "code_diff_report.json", "w") as f:
        json.dump(diff_result, f, indent=2)

    fc = diff_result.get("file_completeness", {})
    print(f"  Original: {fc.get('original_count', '?')} files")
    print(f"  Generated: {fc.get('generated_count', '?')} files")
    print(f"  Missing: {len(fc.get('missing_in_generated', []))}")

    if code_only:
        print("\n[--code-only] Skipping build and cannsim runs.")
        generate_comparison_report(op_name, diff_result, None, None, output_dir,
                                   gate_results=gate_results)
        print(f"\nReport: {output_dir / 'comparison_report.md'}")
        return

    # [4/N] Build & install AI version
    print("\n[step] Building & installing AI version...")
    build_result = build_and_install(
        op_name, repo, soc=soc, cann=cann, vendor_name="ai_generated",
    )
    if build_result["status"] != "OK":
        print(f"  BUILD FAILED: {build_result.get('build', {}).get('error', 'unknown')}")
        generate_comparison_report(op_name, diff_result, None, None, output_dir,
                                   build_result=build_result, gate_results=gate_results)
        print(f"\nReport: {output_dir / 'comparison_report.md'}")
        return
    print(f"  Installed to: {build_result.get('install', {}).get('vendor_path', '?')}")

    # [5/N] post_compile gate (mandatory — compile-only and full modes)
    from .build_install import REPOS
    repo_path_str = str(REPOS.get(repo, ""))
    print("\n[gate] post_compile...")
    gr = gates.run_post_compile(
        op_name, repo_path_str, soc, build_result.get("build", {}).get("output", ""),
    )
    gate_results.append(gr)
    _print_gate_result(gr)
    if not gr["passed"]:
        print("  BLOCKED: post_compile gate failed. Stopping.")
        generate_comparison_report(op_name, diff_result, None, None, output_dir,
                                   build_result=build_result, gate_results=gate_results)
        print(f"\nReport: {output_dir / 'comparison_report.md'}")
        return

    if compile_only:
        print("\n[--compile-only] Build + verify succeeded. Skipping cannsim runs.")
        generate_comparison_report(op_name, diff_result, None, None, output_dir,
                                   build_result=build_result, gate_results=gate_results)
        print(f"\nReport: {output_dir / 'comparison_report.md'}")
        return

    # [6/N] pre_test gate (mandatory — full mode only)
    from .build_install import _find_vendor_dir
    ai_vendor_dir = _find_vendor_dir(cann, "ai_generated")
    ai_vendor = ai_vendor_dir.name if ai_vendor_dir else "ai_generated"
    print("\n[gate] pre_test...")
    gr = gates.run_pre_test(op_name, soc, str(cann), ai_vendor)
    gate_results.append(gr)
    _print_gate_result(gr)
    if not gr["passed"]:
        print("  BLOCKED: pre_test gate failed. Stopping.")
        generate_comparison_report(op_name, diff_result, None, None, output_dir,
                                   build_result=build_result, gate_results=gate_results)
        print(f"\nReport: {output_dir / 'comparison_report.md'}")
        return

    # [7/N] Run cannsim for both versions
    print("\n[step] Running cannsim (original vs AI-generated)...")
    original_vendor = REPO_VENDOR_MAP.get(repo, "custom_nn")
    cannsim_result = run_both_versions(
        op_name, repo,
        original_vendor=original_vendor,
        ai_vendor="ai_generated",
        soc="Ascend950" if "950" in soc else soc,
        cann=cann,
    )

    # [8/N] Compare results + generate report
    print("\n[step] Comparing results...")
    perf_results = []
    precision_results = []

    orig = cannsim_result.get("original", {})
    gen = cannsim_result.get("generated", {})

    if orig.get("status") == "OK" and gen.get("status") == "OK":
        perf = compare_performance(orig, gen)
        perf_results.append(perf)
        print(f"  Performance ratio: {perf.get('ratio', '?')}x ({perf.get('verdict', '?')})")
    else:
        print(f"  Cannsim failed: original={orig.get('status')}, generated={gen.get('status')}")

    report = generate_comparison_report(
        op_name, diff_result, perf_results, precision_results, output_dir,
        build_result=build_result, gate_results=gate_results,
    )
    grades = report.get("grades", {})
    print(f"\n  Grades: code={grades.get('code','?')} perf={grades.get('performance','?')} prec={grades.get('precision','?')}")
    print(f"  Report: {output_dir / 'comparison_report.md'}")


def _print_gate_result(gr: dict):
    """Print a single gate result to stdout."""
    icon = "PASS" if gr["passed"] else "FAIL"
    first_line = gr["output"].split("\n")[0] if gr["output"] else ""
    print(f"  [{icon}] {first_line}")


def _snapshot_original(original_in_repo: Path, snapshot_dir: Path):
    """Copy original code from repo to snapshot directory."""
    snapshot_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(original_in_repo, snapshot_dir,
                    ignore=shutil.ignore_patterns(
                        "build_out", "log_ca", "log_sim", "__pycache__",
                        "*.dump", "*.pyc", "*.o", "*.bin", "*.dat", "*.log",
                    ))


def _generate_operator(op_name: str, manifest_path: Path, cann: Path) -> dict:
    """Run driver pipeline to generate AI version of an operator.

    Uses a dedicated benchmark state file. Runs stages up to implement_and_compile.
    Returns dict with status and details.
    """
    state_file = PROJECT_ROOT / "scripts" / "driver" / f"benchmark_gen_{op_name}_state.json"

    # Create a single-operator manifest for the driver
    with open(manifest_path) as f:
        full_manifest = json.load(f)

    # Find this operator in manifest
    op_entry = None
    for entry in full_manifest.get("operators", []):
        real = entry.get("real_name", entry["op_name"].removeprefix("bm_"))
        if real == op_name:
            op_entry = entry
            break

    if not op_entry:
        return {"status": "ERROR", "error": f"Operator {op_name} not in manifest"}

    # Write single-operator manifest
    single_manifest = {
        "metadata": {"description": f"Benchmark generation: {op_name}"},
        "operators": [op_entry],
    }
    single_manifest_path = PROJECT_ROOT / "scripts" / "driver" / f"benchmark_gen_{op_name}.json"
    with open(single_manifest_path, "w") as f:
        json.dump(single_manifest, f, indent=2)

    # Clean previous state
    if state_file.exists():
        state_file.unlink()

    # Run driver
    cmd = [
        "python", "-m", "scripts.driver.main",
        "--state", str(state_file),
        "run",
        "--manifest", str(single_manifest_path),
    ]
    env = {**os.environ, "ASCEND_HOME_PATH": str(cann)}

    print(f"  Running driver pipeline...")
    try:
        proc = subprocess.run(
            cmd, cwd=str(PROJECT_ROOT),
            capture_output=True, text=True, timeout=3600, env=env,
        )
        output = proc.stdout + proc.stderr
    except subprocess.TimeoutExpired:
        return {"status": "TIMEOUT", "error": "Generation timed out (3600s)"}

    # Check result from state file
    if state_file.exists():
        with open(state_file) as f:
            state = json.load(f)
        ops = state.get("operators", {})
        op_state = next(iter(ops.values()), {}) if ops else {}
        status = op_state.get("status", "unknown")
        return {
            "status": "OK" if status == "done" else "FAILED",
            "driver_status": status,
            "output_snippet": output[-2000:] if output else "",
        }

    return {
        "status": "FAILED",
        "error": "No state file produced",
        "output_snippet": output[-2000:] if output else "",
    }


def compare_manifest(manifest_path: Path, code_only: bool = False,
                     compile_only: bool = False, generate: bool = False,
                     cann: Path = CANN_BENCHMARK):
    """Compare all operators listed in a benchmark manifest (serial).

    If generate=True, runs the driver pipeline first to create AI versions.
    """
    from .build_install import REPOS

    with open(manifest_path) as f:
        manifest = json.load(f)

    operators = manifest.get("operators", [])
    mode_label = "code-only" if code_only else "compile-only" if compile_only else "full"
    print(f"Manifest: {len(operators)} operators from {manifest_path.name}")
    print(f"Mode: {mode_label}{' + generate' if generate else ''}")

    results = []
    for entry in operators:
        result = _process_manifest_entry(entry, manifest_path, code_only,
                                         compile_only, generate, cann)
        results.append(result)

    _print_manifest_summary(results, len(operators))


def compare_manifest_parallel(manifest_path: Path, code_only: bool = False,
                              compile_only: bool = False, generate: bool = False,
                              cann: Path = CANN_BENCHMARK, max_workers: int = 4):
    """Compare all operators in parallel, grouped by repo.

    Operators within the same repo run serially (shared cmake cache / build_out),
    but different repos run in parallel.
    """
    from .build_install import REPOS

    with open(manifest_path) as f:
        manifest = json.load(f)

    operators = manifest.get("operators", [])
    mode_label = "code-only" if code_only else "compile-only" if compile_only else "full"
    print(f"Manifest: {len(operators)} operators from {manifest_path.name}")
    print(f"Mode: {mode_label}{' + generate' if generate else ''} [PARALLEL max_workers={max_workers}]")

    # Group by repo
    repo_groups: dict[str, list[dict]] = defaultdict(list)
    for entry in operators:
        repo = entry.get("repo", "ops-nn")
        repo_groups[repo].append(entry)

    print(f"Repos: {', '.join(f'{r}({len(ops)})' for r, ops in repo_groups.items())}")

    all_results = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(
                _run_repo_group, repo, ops, manifest_path,
                code_only, compile_only, generate, cann,
            ): repo
            for repo, ops in repo_groups.items()
        }
        for future in as_completed(futures):
            repo = futures[future]
            try:
                group_results = future.result()
                all_results.extend(group_results)
            except Exception as e:
                print(f"\n  [ERROR] Repo {repo} worker failed: {e}")
                all_results.append({"op": f"({repo})", "status": "ERROR", "reason": str(e)})

    _print_manifest_summary(all_results, len(operators))


def _run_repo_group(
    repo: str,
    entries: list[dict],
    manifest_path: Path,
    code_only: bool,
    compile_only: bool,
    generate: bool,
    cann: Path,
) -> list[dict]:
    """Process all operators in a single repo serially. Used by parallel executor."""
    results = []
    for entry in entries:
        result = _process_manifest_entry(entry, manifest_path, code_only,
                                         compile_only, generate, cann)
        results.append(result)
    return results


def _process_manifest_entry(
    entry: dict,
    manifest_path: Path,
    code_only: bool,
    compile_only: bool,
    generate: bool,
    cann: Path,
) -> dict:
    """Process a single manifest entry: snapshot → generate → gate → compare."""
    from .build_install import REPOS

    bm_name = entry["op_name"]
    real_name = entry.get("real_name", bm_name.removeprefix("bm_"))
    repo = entry.get("repo", "ops-nn")
    category = entry.get("category", "")

    print(f"\n{'='*60}")
    print(f" [{bm_name}] -> {real_name} ({repo}/{category})")
    print(f"{'='*60}")

    # Find original code in repo
    repo_path = REPOS.get(repo)
    if not repo_path or not category:
        print(f"  SKIP: repo={repo} category={category} not found")
        return {"op": bm_name, "status": "SKIP", "reason": "repo not found"}

    original_in_repo = repo_path / category / real_name
    if not original_in_repo.is_dir():
        print(f"  SKIP: original not found at {original_in_repo}")
        return {"op": bm_name, "status": "SKIP", "reason": "original not in repo"}

    out_dir = OUTPUT_DIR / real_name
    original_snapshot = out_dir / "original"

    # Step 1: Snapshot original if needed
    if not original_snapshot.is_dir():
        print(f"  Snapshotting original from repo...")
        _snapshot_original(original_in_repo, original_snapshot)

    # Step 2: Generate AI version if requested and not yet generated
    if generate:
        from .code_diff import _list_files
        snap_files = _list_files(original_snapshot)
        repo_files = _list_files(original_in_repo)
        if snap_files == repo_files:
            print(f"  Generating AI version...")
            gen_result = _generate_operator(real_name, manifest_path, cann)
            if gen_result["status"] != "OK":
                print(f"  GENERATE FAILED: {gen_result.get('error', gen_result.get('driver_status', '?'))}")
                return {"op": bm_name, "status": "GEN_FAILED",
                        "reason": gen_result.get("error", "generation failed")}
            print(f"  Generation complete.")

            # Post-generation gates: validate driver output
            _run_post_generation_gates(real_name)
        else:
            print(f"  AI version already exists (repo differs from snapshot).")

    # Original = snapshot, Generated = live repo
    print(f"  Original:  {original_snapshot}")
    print(f"  Generated: {original_in_repo}")

    compare_single(
        real_name,
        code_only=code_only,
        compile_only=compile_only,
        output_dir=out_dir,
        cann=cann,
    )
    return {"op": bm_name, "status": "OK"}


def _run_post_generation_gates(op_name: str):
    """Run post_spec and post_design gates after driver generation.

    Failures are recorded but do not block (compare_single will re-check
    post_implement which is the mandatory gate).
    """
    spec_path = OUTPUT_DIR / op_name / "spec.json"
    design_path = OUTPUT_DIR / op_name / "design.md"

    if spec_path.exists():
        gr = gates.run_post_spec(op_name)
        if not gr["passed"]:
            print(f"  [gate] post_spec FAILED (driver output): {gr['output'].split(chr(10))[0]}")

    if design_path.exists():
        gr = gates.run_post_design(op_name)
        if not gr["passed"]:
            print(f"  [gate] post_design FAILED (driver output): {gr['output'].split(chr(10))[0]}")


def _print_manifest_summary(results: list[dict], total: int):
    """Print summary of manifest comparison results."""
    ok = sum(1 for r in results if r["status"] == "OK")
    skip = sum(1 for r in results if r["status"] == "SKIP")
    gen_fail = sum(1 for r in results if r["status"] == "GEN_FAILED")
    errors = sum(1 for r in results if r["status"] == "ERROR")
    print(f"\n{'='*60}")
    print(f" Summary: {ok} compared, {skip} skipped, {gen_fail} gen-failed, "
          f"{errors} errors (of {total} total)")
    print(f"{'='*60}")
    for r in results:
        if r["status"] != "OK":
            print(f"  {r['status']} {r['op']}: {r.get('reason', '')}")


def compare_run(run_dir: Path, code_only: bool = False, compile_only: bool = False,
                cann: Path = CANN_BENCHMARK):
    """Compare all operators in a benchmark run directory."""
    operators_dir = run_dir / "operators"
    if not operators_dir.is_dir():
        print(f"No operators/ directory in {run_dir}")
        return

    for op_dir in sorted(operators_dir.iterdir()):
        if not op_dir.is_dir():
            continue
        op_name = op_dir.name
        print(f"\n--- Processing: {op_name} ---")
        compare_single(op_name, code_only=code_only, compile_only=compile_only,
                        output_dir=op_dir, cann=cann)
