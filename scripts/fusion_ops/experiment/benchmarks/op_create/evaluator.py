"""Evaluation pipeline for op_create: gates -> build -> backend -> precision -> score."""

from __future__ import annotations

import os
import subprocess

from scripts.fusion_ops.config import cfg
from scripts.fusion_ops.experiment.manifest import Experiment, OpEntry

from .eval_backends import EvalBackend, PerfResult, PrecisionResult
from .precision import summarize_precision
from .scorer import compute_score

OUTPUT_DIR = cfg.output_dir


def evaluate_operator(
    op: OpEntry,
    experiment: Experiment,
    gen_result: dict | None = None,
) -> dict:
    """Run full evaluation pipeline for a single operator."""

    if op.invoke_mode == "direct":
        return _evaluate_direct_invoke(op, experiment, gen_result)

    return _evaluate_full(op, experiment, gen_result)


def _evaluate_full(op: OpEntry, experiment: Experiment, gen_result: dict | None = None) -> dict:
    op_output = OUTPUT_DIR / op.op_name
    op_output.mkdir(parents=True, exist_ok=True)

    result = {"op_name": op.op_name, "repo": op.repo, "category": op.category}
    result["trace"] = (gen_result or {}).get("trace")

    print(f"\n{'='*60}")
    print(f"  Evaluating: {op.op_name}")
    print(f"{'='*60}")

    print("\n[Phase 1] Static gates...")
    result["gates"] = _run_gates(op, experiment)

    if not result["gates"].get("post_implement", {}).get("passed", False):
        print("  BLOCKED at post_implement. Scoring partial result.")
        result["precision"] = None
        result["performance"] = None
        result["test_results"] = []
        result["score_result"] = compute_score(result)
        return result

    print("\n[Phase 2] Build & install...")
    backend = EvalBackend.create(experiment)
    build_result = backend.build(op)

    if not build_result.success:
        print(f"  BUILD FAILED: {build_result.log[-500:]}")
        result["gates"]["post_compile"] = {"passed": False, "output": build_result.log}
        result["precision"] = None
        result["performance"] = None
        result["test_results"] = []
        result["score_result"] = compute_score(result)
        return result

    cann = experiment.cann
    soc = experiment.target_soc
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

    print(f"\n[Phase 3-5] Backend x {len(experiment.test_cases)} test cases...")

    test_results = []
    perf_results: list[PerfResult] = []
    precision_results: list[PrecisionResult] = []

    for shape, dtype in experiment.test_cases:
        label = f"{shape}x{dtype}"
        print(f"\n  [{label}]")

        print(f"    Running performance measurement...")
        perf = backend.run_perf(op, shape, dtype)
        perf_results.append(perf)
        if perf.ratio is not None:
            print(f"    Perf ratio: {perf.ratio:.3f}x")
        elif perf.elapsed_ms is not None:
            print(f"    Elapsed: {perf.elapsed_ms:.3f}ms")

        print(f"    Running precision comparison...")
        prec = backend.run_precision(op, shape, dtype)
        precision_results.append(prec)
        gvg = prec.generated_vs_golden
        if "cos_sim" in gvg:
            print(f"    Precision cos_sim: {gvg['cos_sim']:.6f} [{prec.verdict}]")

        test_results.append(
            {
                "shape": shape,
                "dtype": dtype,
                "performance": _perf_to_dict(perf),
                "precision": _precision_to_dict(prec),
            }
        )

    result["test_results"] = test_results
    result["precision"] = summarize_precision([_precision_to_dict(p) for p in precision_results])
    result["performance"] = _summarize_perf(perf_results)
    result["score_result"] = compute_score(result)
    score = result["score_result"]["score"]
    print(f"\n  Score: {score}/100")

    return result


def _evaluate_direct_invoke(op: OpEntry, experiment: Experiment, gen_result: dict | None = None) -> dict:
    op_name = op.op_name
    op_dir = OUTPUT_DIR / op_name

    result = {"op_name": op_name, "repo": op.repo, "category": op.category}
    result["trace"] = (gen_result or {}).get("trace")

    print(f"\n{'='*60}")
    print(f"  Evaluating (direct invoke): {op_name}")
    print(f"{'='*60}")

    print("\n[Phase 1] Static gates...")
    result["gates"] = _run_gates(op, experiment)

    print("\n[Phase 2] Direct-invoke build...")
    binary = op_dir / "build" / op_name
    build_sh = op_dir / "build.sh"

    if binary.is_file():
        print(f"  Binary already exists: {binary}")
        compile_passed = True
        compile_output = f"Binary exists: {binary}"
    elif build_sh.is_file():
        print(f"  Running: bash build.sh in {op_dir}")
        env = {**os.environ}
        cann_path = str(experiment.cann)
        env.setdefault("ASCEND_HOME_PATH", cann_path)
        try:
            proc = subprocess.run(
                ["bash", "build.sh"],
                cwd=str(op_dir),
                capture_output=True,
                text=True,
                timeout=300,
                env=env,
            )
            if proc.returncode == 0 and binary.is_file():
                compile_passed = True
                compile_output = f"Build succeeded: {binary}"
            else:
                compile_passed = False
                log = (proc.stdout + proc.stderr)[-2000:]
                compile_output = f"Build failed (rc={proc.returncode}): {log}"
        except subprocess.TimeoutExpired:
            compile_passed = False
            compile_output = "Build timed out (300s)"
        except Exception as e:
            compile_passed = False
            compile_output = f"Build error: {e}"
    else:
        compile_passed = False
        compile_output = f"No build.sh found in {op_dir}"

    result["gates"]["post_compile"] = {"passed": compile_passed, "output": compile_output}
    print(f"  post_compile: {'PASS' if compile_passed else 'FAIL'}")

    if not compile_passed:
        print(f"  {compile_output}")
        result["precision"] = None
        result["performance"] = None
        result["test_results"] = []
        result["score_result"] = compute_score(result)
        return result

    print(f"\n[Phase 3] Direct-invoke test...")
    gen_data = op_dir / "scripts" / "gen_data.py"
    verify_script = op_dir / "scripts" / "verify_result.py"

    env = {**os.environ}
    env.setdefault("ASCEND_HOME_PATH", str(experiment.cann))

    if gen_data.is_file():
        print("  Running gen_data.py...")
        try:
            proc = subprocess.run(
                ["python", str(gen_data)],
                cwd=str(op_dir),
                capture_output=True,
                text=True,
                timeout=60,
                env=env,
            )
            if proc.returncode != 0:
                print(f"  gen_data.py failed (rc={proc.returncode}): {proc.stderr[-500:]}")
        except Exception as e:
            print(f"  gen_data.py error: {e}")
    else:
        print("  No scripts/gen_data.py found, skipping data generation.")

    print(f"  Running binary: {binary.name}...")
    run_ok = False
    run_output = ""
    try:
        proc = subprocess.run(
            [str(binary)],
            cwd=str(op_dir),
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        run_output = proc.stdout + proc.stderr
        run_ok = proc.returncode == 0
        if not run_ok:
            print(f"  Binary exited with rc={proc.returncode}")
            print(f"  {run_output[-500:]}")
    except subprocess.TimeoutExpired:
        print("  Binary timed out (120s)")
    except Exception as e:
        print(f"  Binary error: {e}")

    verify_passed = False
    verify_output = ""
    if verify_script.is_file() and run_ok:
        print("  Running verify_result.py...")
        try:
            proc = subprocess.run(
                ["python", str(verify_script)],
                cwd=str(op_dir),
                capture_output=True,
                text=True,
                timeout=60,
                env=env,
            )
            verify_output = proc.stdout + proc.stderr
            verify_passed = proc.returncode == 0
            status = "PASS" if verify_passed else "FAIL"
            print(f"  verify_result.py: {status}")
            if not verify_passed:
                print(f"  {verify_output[-500:]}")
        except Exception as e:
            print(f"  verify_result.py error: {e}")
            verify_output = str(e)
    elif not verify_script.is_file():
        print("  No scripts/verify_result.py found, cannot verify precision.")
    elif not run_ok:
        print("  Skipping verification (binary execution failed).")

    if verify_passed:
        precision_summary = {
            "worst_cos_sim": 1.0,
            "avg_cos_sim": 1.0,
            "all_pass": True,
            "verdict": "PASS",
        }
    elif run_ok and verify_script.is_file():
        precision_summary = {
            "worst_cos_sim": 0.0,
            "avg_cos_sim": 0.0,
            "all_pass": False,
            "verdict": "FAIL",
        }
    else:
        precision_summary = None

    result["test_results"] = [{
        "shape": [],
        "dtype": "",
        "performance": {"status": "N/A (direct invoke)"},
        "precision": {
            "verdict": "PASS" if verify_passed else "FAIL",
            "verify_output": verify_output[-1000:] if verify_output else "",
        },
    }] if run_ok else []

    result["precision"] = precision_summary
    result["performance"] = {"avg_ratio": None, "test_count": 0}

    result["score_result"] = compute_score(result)
    score = result["score_result"]["score"]
    print(f"\n  Score: {score}/100")

    return result


def _run_gates(op: OpEntry, experiment: Experiment) -> dict:
    """Run static gates (post_spec, post_design, post_implement)."""
    gates = {}

    from scripts.fusion_ops.gate.check import gate_post_design, gate_post_implement, gate_post_spec

    try:
        passed, output = gate_post_spec(op.op_name)
        gates["post_spec"] = {"passed": passed, "output": output}
    except Exception as e:
        gates["post_spec"] = {"passed": False, "output": str(e)}
    print(f"  post_spec: {'PASS' if gates['post_spec']['passed'] else 'FAIL'}")

    try:
        passed, output = gate_post_design(op.op_name)
        gates["post_design"] = {"passed": passed, "output": output}
    except Exception as e:
        gates["post_design"] = {"passed": False, "output": str(e)}
    print(f"  post_design: {'PASS' if gates['post_design']['passed'] else 'FAIL'}")

    if op.invoke_mode == "direct":
        gates["post_implement"] = {"passed": True, "output": "Skipped (direct invoke mode)"}
        print(f"  post_implement: SKIP (direct invoke)")
    else:
        try:
            passed, output = gate_post_implement(op.op_name, op.repo, op.category)
            gates["post_implement"] = {"passed": passed, "output": output}
        except Exception as e:
            gates["post_implement"] = {"passed": False, "output": str(e)}
        print(f"  post_implement: {'PASS' if gates['post_implement']['passed'] else 'FAIL'}")

    return gates


def _perf_to_dict(perf: PerfResult) -> dict:
    return {
        "original_cycles": perf.original_cycles,
        "generated_cycles": perf.generated_cycles,
        "ratio": perf.ratio,
        "shape": perf.shape,
        "dtype": perf.dtype,
        "elapsed_ms": perf.elapsed_ms,
        "status": perf.status,
    }


def _precision_to_dict(prec: PrecisionResult) -> dict:
    return {
        "verdict": prec.verdict,
        "generated_vs_golden": prec.generated_vs_golden,
        "original_vs_golden": prec.original_vs_golden,
        "generated_vs_original": prec.generated_vs_original,
        "shape": prec.shape,
        "dtype": prec.dtype,
    }


def _summarize_perf(perf_results: list[PerfResult]) -> dict:
    """Aggregate performance across test cases."""
    ratios = [r.ratio for r in perf_results if r.ratio is not None]
    if ratios:
        return {
            "avg_ratio": round(sum(ratios) / len(ratios), 3),
            "best_ratio": round(min(ratios), 3),
            "worst_ratio": round(max(ratios), 3),
            "test_count": len(ratios),
        }

    ms_values = [r.elapsed_ms for r in perf_results if r.elapsed_ms is not None]
    if ms_values:
        return {
            "avg_elapsed_ms": round(sum(ms_values) / len(ms_values), 3),
            "best_elapsed_ms": round(min(ms_values), 3),
            "worst_elapsed_ms": round(max(ms_values), 3),
            "test_count": len(ms_values),
        }

    return {"avg_ratio": None, "test_count": 0}
