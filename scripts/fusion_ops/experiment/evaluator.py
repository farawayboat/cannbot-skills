"""Evaluation pipeline: gates -> build -> backend -> precision -> score."""

from pathlib import Path

from .manifest import Experiment, OpEntry
from .backends import EvalBackend, PerfResult, PrecisionResult
from .precision import summarize_precision
from .scorer import compute_score

from scripts.fusion_ops.config import cfg

PROJECT_ROOT = cfg.project_root
OUTPUT_DIR = cfg.output_dir


def evaluate_operator(
    op: OpEntry,
    experiment: Experiment,
    gen_result: dict | None = None,
) -> dict:
    """Run full evaluation pipeline for a single operator.

    Returns a complete result dict suitable for scorer and report.
    """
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

    # Verify kernel .o exists in installed CANN path after build+install
    # (gate_post_compile checks build/binary/ which doesn't match --pkg output)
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

    # --- Phase 3+4+5: Backend x test matrix ---
    print(f"\n[Phase 3-5] Backend x {len(experiment.test_cases)} test cases...")

    test_results = []
    perf_results: list[PerfResult] = []
    precision_results: list[PrecisionResult] = []

    for shape, dtype in experiment.test_cases:
        label = f"{shape}x{dtype}"
        print(f"\n  [{label}]")

        # Performance measurement
        print(f"    Running performance measurement...")
        perf = backend.run_perf(op, shape, dtype)
        perf_results.append(perf)
        if perf.ratio is not None:
            print(f"    Perf ratio: {perf.ratio:.3f}x")
        elif perf.elapsed_ms is not None:
            print(f"    Elapsed: {perf.elapsed_ms:.3f}ms")

        # Precision comparison
        print(f"    Running precision comparison...")
        prec = backend.run_precision(op, shape, dtype)
        precision_results.append(prec)
        gvg = prec.generated_vs_golden
        if "cos_sim" in gvg:
            print(f"    Precision cos_sim: {gvg['cos_sim']:.6f} [{prec.verdict}]")

        test_results.append({
            "shape": shape,
            "dtype": dtype,
            "performance": _perf_to_dict(perf),
            "precision": _precision_to_dict(prec),
        })

    # Summarize
    result["test_results"] = test_results
    result["precision"] = summarize_precision([_precision_to_dict(p) for p in precision_results])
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

    # post_implement — skip in direct invoke mode (no op_kernel/ structure)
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
    """Convert a PerfResult dataclass to a plain dict for serialisation."""
    return {
        "original_cycles": perf.original_cycles,
        "generated_cycles": perf.generated_cycles,
        "ratio": perf.ratio,
        "elapsed_ms": perf.elapsed_ms,
        "shape": perf.shape,
        "dtype": perf.dtype,
        "status": perf.status,
    }


def _precision_to_dict(prec: PrecisionResult) -> dict:
    """Convert a PrecisionResult dataclass to a plain dict for serialisation."""
    return {
        "verdict": prec.verdict,
        "generated_vs_golden": prec.generated_vs_golden,
        "original_vs_golden": prec.original_vs_golden,
        "generated_vs_original": prec.generated_vs_original,
        "shape": prec.shape,
        "dtype": prec.dtype,
    }


def _summarize_perf(results: list[PerfResult]) -> dict:
    """Aggregate performance across test cases.

    Handles both cycle-based (cannsim / 950) and elapsed_ms-based (pytorch / 910b)
    performance results.
    """
    # Cycle-based aggregation
    ratios = [r.ratio for r in results if r.ratio is not None]
    if ratios:
        return {
            "avg_ratio": round(sum(ratios) / len(ratios), 3),
            "best_ratio": round(min(ratios), 3),
            "worst_ratio": round(max(ratios), 3),
            "test_count": len(ratios),
        }

    # Elapsed-ms-based aggregation (pytorch backend)
    ms_values = [r.elapsed_ms for r in results if r.elapsed_ms is not None]
    if ms_values:
        return {
            "avg_elapsed_ms": round(sum(ms_values) / len(ms_values), 3),
            "best_elapsed_ms": round(min(ms_values), 3),
            "worst_elapsed_ms": round(max(ms_values), 3),
            "test_count": len(ms_values),
        }

    return {"avg_ratio": None, "test_count": 0}
