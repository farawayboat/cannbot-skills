"""Evaluation pipeline: gates -> build -> cannsim -> precision -> score."""

import json
import shutil
import subprocess
import os
from pathlib import Path

from .manifest import Experiment, OpEntry
from .cannsim import run_cannsim, sync_vendor_files
from .precision import compute_golden, compare_three_way, summarize_precision
from .scorer import compute_score

from scripts.fusion_ops.config import cfg

PROJECT_ROOT = cfg.project_root
OUTPUT_DIR = cfg.output_dir
WORKSPACE = cfg.workspace_root

REPO_VENDOR_MAP = {
    "ops-math": "custom_math_math",
    "ops-nn": "custom_nn",
    "ops-cv": "custom_cv_cv",
    "ops-transformer": "custom_nn_nn",
}


def evaluate_operator(
    op: OpEntry,
    experiment: Experiment,
    gen_result: dict | None = None,
) -> dict:
    """Run full evaluation pipeline for a single operator.

    Returns a complete result dict suitable for scorer and report.
    """
    cann = experiment.cann
    soc = experiment.target_soc
    op_output = OUTPUT_DIR / op.op_name
    op_output.mkdir(parents=True, exist_ok=True)

    result = {"op_name": op.op_name, "repo": op.repo, "category": op.category}
    result["trace"] = (gen_result or {}).get("trace")

    print(f"\n{'='*60}")
    print(f"  Evaluating: {op.op_name}")
    print(f"{'='*60}")

    # --- Phase 1: Static gates ---
    print("\n[Phase 1] Static gates...")
    result["gates"] = _run_gates(op, experiment)

    if not result["gates"].get("post_implement", {}).get("passed", False):
        print("  BLOCKED at post_implement. Scoring partial result.")
        result["precision"] = None
        result["performance"] = None
        result["test_results"] = []
        result["score_result"] = compute_score(result)
        return result

    # --- Phase 2: Build ---
    print("\n[Phase 2] Build & install...")
    build_ok = _build_and_install(op, cann, soc)
    if not build_ok:
        result["gates"]["post_compile"] = {"passed": False}
        result["precision"] = None
        result["performance"] = None
        result["test_results"] = []
        result["score_result"] = compute_score(result)
        return result

    # Verify kernel .o exists in installed CANN path after build+install
    # (gate_post_compile checks build/binary/ which doesn't match --pkg output)
    ai_vendor_name = f"ai_generated_{op.repo.replace('ops-', '')}"
    kernel_dir = cann / "vendors" / ai_vendor_name / "op_impl/ai_core/tbe/kernel" / soc
    kernel_os = list(kernel_dir.rglob("*.o")) if kernel_dir.exists() else []
    compile_passed = len(kernel_os) > 0
    compile_output = (
        f"Found {len(kernel_os)} kernel .o files in {kernel_dir}"
        if compile_passed
        else f"No kernel .o files found in {kernel_dir}"
    )
    result["gates"]["post_compile"] = {"passed": compile_passed, "output": compile_output}
    print(f"  post_compile: {'PASS' if compile_passed else 'FAIL'} ({compile_output})")

    if not compile_passed:
        result["precision"] = None
        result["performance"] = None
        result["test_results"] = []
        result["score_result"] = compute_score(result)
        return result

    # --- Phase 3+4+5: Cannsim x test matrix ---
    print(f"\n[Phase 3-5] Cannsim x {len(experiment.test_cases)} test cases...")
    original_vendor = REPO_VENDOR_MAP.get(op.repo, "custom_nn")
    ai_vendor = f"ai_generated_{op.repo.replace('ops-', '')}"

    test_results = []
    perf_results = []
    precision_results = []

    for shape, dtype in experiment.test_cases:
        label = f"{shape}x{dtype}"
        print(f"\n  [{label}]")

        # Run original
        print(f"    Running original ({original_vendor})...")
        orig = run_cannsim(op.op_name, op.repo, original_vendor, soc=soc, cann=cann, dtype=dtype)

        # Run AI-generated
        print(f"    Running AI ({ai_vendor})...")
        gen = run_cannsim(op.op_name, op.repo, ai_vendor, soc=soc, cann=cann, dtype=dtype)

        # Performance comparison
        perf = _compare_perf(orig, gen)
        perf["shape"] = shape
        perf["dtype"] = dtype
        perf_results.append(perf)
        if perf.get("ratio"):
            print(f"    Perf ratio: {perf['ratio']:.3f}x")

        # Precision comparison
        prec = _compare_precision(op.op_name, orig, gen, dtype)
        prec["shape"] = shape
        prec["dtype"] = dtype
        precision_results.append(prec)
        gvg = prec.get("generated_vs_golden", {})
        if "cos_sim" in gvg:
            print(f"    Precision cos_sim: {gvg['cos_sim']:.6f} [{prec.get('verdict', '?')}]")

        test_results.append({
            "shape": shape,
            "dtype": dtype,
            "performance": perf,
            "precision": prec,
        })

    # Summarize
    result["test_results"] = test_results
    result["precision"] = summarize_precision(precision_results)
    result["performance"] = _summarize_perf(perf_results)

    # Score
    result["score_result"] = compute_score(result)
    score = result["score_result"]["score"]
    print(f"\n  Score: {score}/100")

    return result


def _run_gates(op: OpEntry, experiment: Experiment) -> dict:
    """Run static gates (post_spec, post_design, post_implement)."""
    gates = {}

    from scripts.fusion_ops.gate.check import gate_post_spec, gate_post_design, gate_post_implement

    # post_spec
    try:
        passed, output = gate_post_spec(op.op_name)
        gates["post_spec"] = {"passed": passed, "output": output}
    except Exception as e:
        gates["post_spec"] = {"passed": False, "output": str(e)}
    print(f"  post_spec: {'PASS' if gates['post_spec']['passed'] else 'FAIL'}")

    # post_design
    try:
        passed, output = gate_post_design(op.op_name)
        gates["post_design"] = {"passed": passed, "output": output}
    except Exception as e:
        gates["post_design"] = {"passed": False, "output": str(e)}
    print(f"  post_design: {'PASS' if gates['post_design']['passed'] else 'FAIL'}")

    # post_implement
    try:
        passed, output = gate_post_implement(op.op_name, op.repo, op.category)
        gates["post_implement"] = {"passed": passed, "output": output}
    except Exception as e:
        gates["post_implement"] = {"passed": False, "output": str(e)}
    print(f"  post_implement: {'PASS' if gates['post_implement']['passed'] else 'FAIL'}")

    return gates


def _build_and_install(op: OpEntry, cann: Path, soc: str) -> bool:
    """Build and install operator. Returns True on success."""
    repo_path = WORKSPACE / op.repo
    ai_vendor = f"ai_generated_{op.repo.replace('ops-', '')}"

    # Build
    cmd = f"bash build.sh --pkg --soc={soc} --ops={op.op_name} --vendor_name=ai_generated -j16"
    env = {**os.environ, "ASCEND_HOME_PATH": str(cann)}
    print(f"  Building {op.op_name}...")
    proc = subprocess.run(
        cmd, shell=True, cwd=str(repo_path),
        capture_output=True, text=True, timeout=600, env=env,
    )
    if proc.returncode != 0:
        print(f"  BUILD FAILED: {(proc.stderr or '')[-500:]}")
        return False

    # Install
    run_pkgs = sorted(repo_path.glob("build_out/*.run"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not run_pkgs:
        print("  No .run package found in build_out/")
        return False

    cmd = f"bash {run_pkgs[0]} --install-path={cann} --quiet"
    proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        print(f"  INSTALL FAILED: {(proc.stderr or '')[-500:]}")
        return False

    # Sync (cannsim skill Step 4)
    print(f"  Syncing vendor files...")
    sync_vendor_files(op.op_name, op.repo, ai_vendor, cann)

    print(f"  Build + install OK")
    return True


def _compare_perf(orig: dict, gen: dict) -> dict:
    """Compare cannsim cycle counts."""
    orig_cycles = orig.get("cycles") if orig.get("status") == "OK" else None
    gen_cycles = gen.get("cycles") if gen.get("status") == "OK" else None

    result = {"original_cycles": orig_cycles, "generated_cycles": gen_cycles}

    if orig_cycles and gen_cycles and orig_cycles > 0:
        ratio = gen_cycles / orig_cycles
        result["ratio"] = round(ratio, 3)
    else:
        result["ratio"] = None

    return result


def _compare_precision(
    op_name: str, orig: dict, gen: dict, dtype: str,
) -> dict:
    """Compare precision using output tensors from cannsim.

    Uses input_array to compute golden reference, then compares:
      - generated output vs golden
      - original output vs golden
      - generated output vs original output
    """
    gen_input = gen.get("input_array") if gen.get("status") == "OK" else None
    gen_output = gen.get("output_array") if gen.get("status") == "OK" else None
    orig_output = orig.get("output_array") if orig.get("status") == "OK" else None

    # Compute golden from the input tensor (prefer gen's input; both should be identical)
    golden = None
    input_for_golden = gen_input
    if input_for_golden is None:
        input_for_golden = orig.get("input_array") if orig.get("status") == "OK" else None
    if input_for_golden is not None:
        golden = compute_golden(op_name, input_for_golden)

    return compare_three_way(gen_output, orig_output, golden)


def _summarize_perf(results: list[dict]) -> dict:
    """Aggregate performance across test cases."""
    ratios = [r["ratio"] for r in results if r.get("ratio") is not None]
    if not ratios:
        return {"avg_ratio": None, "test_count": 0}
    return {
        "avg_ratio": round(sum(ratios) / len(ratios), 3),
        "best_ratio": round(min(ratios), 3),
        "worst_ratio": round(max(ratios), 3),
        "test_count": len(ratios),
    }
