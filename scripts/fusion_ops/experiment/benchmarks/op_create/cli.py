"""Benchmark CLI registration for op_create."""

from __future__ import annotations

import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from scripts.fusion_ops.config import cfg

from .generator import generate_ai_version
from .manifest import load_spec


_COMMANDS = {
    "run": "Full experiment: generate + evaluate + report",
    "eval": "Evaluate only (skip generation)",
    "report": "Regenerate summary from existing reports",
    "status": "Show experiment progress",
    "analyze": "Run deep analysis on existing gen_results",
    "optimize": "Run optimizer agent on analysis results",
    "auto": "Closed-loop: run → analyze → optimize → re-run all",
    "qualify": "Pre-scan operators: compile check + performance baseline",
    "resume": "Resume an interrupted experiment run",
}

_LEGACY_AGENT_COMMANDS = {"auto", "resume"}
_LEGACY_SUPPORTED_RUNTIME_PROVIDER = "claude"


def _generate_one(op, manifest):
    """Generate a single operator through the benchmark-local path."""

    result = generate_ai_version(op, manifest, output_dir=cfg.output_dir / op.op_name)
    return op, result


def _run_generation_with_progress(exp, manifest, ops, workers, progress):
    """Run generation with worker isolation and progress tracking."""

    gen_results: dict[str, dict[str, Any]] = {}
    if workers <= 1:
        for op in ops:
            progress.set_current(op.op_name)
            try:
                _, gen_result = _generate_one(op, manifest)
                gen_results[op.op_name] = gen_result
                print(f"  [{op.op_name}] Generation: {gen_result['status']}")
                if gen_result.get("status") == "FAILED":
                    progress.mark_failed(op.op_name, gen_result.get("failed_stage", "unknown"))
                else:
                    progress.mark_completed(op.op_name)
            except Exception as exc:
                gen_results[op.op_name] = {"status": "FAILED", "error": str(exc)}
                progress.mark_failed(op.op_name, str(exc))
                print(f"  [{op.op_name}] Generation EXCEPTION: {exc}")
        return gen_results

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_generate_one, op, manifest): op for op in ops}
        for future in as_completed(futures):
            op = futures[future]
            try:
                _, gen_result = future.result()
                gen_results[op.op_name] = gen_result
                print(f"  [{op.op_name}] Generation: {gen_result['status']}")
                if gen_result.get("status") == "FAILED":
                    progress.mark_failed(op.op_name, gen_result.get("failed_stage", "unknown"))
                else:
                    progress.mark_completed(op.op_name)
            except Exception as exc:
                gen_results[op.op_name] = {"status": "FAILED", "error": str(exc)}
                progress.mark_failed(op.op_name, str(exc))
                print(f"  [{op.op_name}] Generation EXCEPTION: {exc}")
    return gen_results


def _save_gen_results(exp, gen_results):
    from scripts.fusion_ops.experiment import __main__ as legacy_main

    return legacy_main._save_gen_results(exp, gen_results)


def _run_analysis(exp, ops, gen_results):
    from scripts.fusion_ops.experiment import __main__ as legacy_main

    return legacy_main._run_analysis(exp, ops, gen_results)


def cmd_run(args) -> int:
    """Run the full experiment flow with benchmark-local generation."""

    from scripts.fusion_ops.experiment.code_review import review_all_operators
    from scripts.fusion_ops.experiment.benchmarks.op_create.evaluator import (
        evaluate_operator,
    )
    from scripts.fusion_ops.experiment.history import (
        capture_system_snapshot,
        create_run_id,
        save_run,
    )
    from scripts.fusion_ops.experiment.manifest import Experiment
    from scripts.fusion_ops.experiment.report import (
        write_experiment_summary,
        write_operator_report,
    )
    from scripts.fusion_ops.experiment.resume import Progress

    manifest = getattr(args, "benchmark_spec", None)
    if manifest is None:
        manifest = load_spec(Path(args.manifest))

    exp = Experiment.load(Path(args.manifest))
    ops = [op for op in exp.operators if not getattr(args, "op", None) or op.op_name == args.op]
    if not ops:
        print("No operators selected.")
        return 0

    workers = min(args.workers or len(ops), len(ops))
    workers = max(workers, 1)
    skip_compile = bool(getattr(args, "skip_compile", False) or exp.skip_compile)
    if skip_compile:
        exp.skip_compile = True

    print(f"Experiment: {exp.experiment_id}")
    print(f"Operators: {[op.op_name for op in ops]}")
    print(f"Test matrix: {len(exp.test_cases)} cases per operator")
    print(f"Generation workers: {workers}")
    if skip_compile:
        print("Mode: skip_compile (AI code review)")

    run_id = create_run_id(exp.experiment_id)
    system_snapshot = capture_system_snapshot()

    exp_dir = cfg.output_dir / "experiments" / exp.experiment_id
    run_dir = exp_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(args.manifest, run_dir / "manifest.json")

    op_names = [op.op_name for op in ops]
    progress = Progress.create(run_id, op_names, run_dir)
    print(f"Run ID: {run_id}")

    gen_results = _run_generation_with_progress(exp, manifest, ops, workers, progress)
    _save_gen_results(exp, gen_results)

    if skip_compile:
        ok_count = sum(1 for v in gen_results.values() if v.get("status") == "OK")
        print(f"\n--- AI Code Review ({ok_count} candidates) ---")
        reviews = review_all_operators(ops, gen_results, target_soc=exp.target_soc)
        for op_name, review in reviews.items():
            gen_results[op_name]["review"] = review
            if review["status"] != "OK":
                gen_results[op_name]["status"] = "FAILED"
                gen_results[op_name]["failed_stage"] = "code_review"
        _save_gen_results(exp, gen_results)
        ok_count = sum(1 for v in gen_results.values() if v.get("status") == "OK")
        print(f"  After review: {ok_count}/{len(ops)} OK")
    else:
        all_results = []
        for op in ops:
            gen_result = gen_results.get(op.op_name, {})
            if gen_result.get("status") not in ("OK", "SKIPPED"):
                print(f"  [{op.op_name}] Generation failed, skipping evaluation")
                continue

            result = evaluate_operator(op, exp, gen_result=gen_result)
            write_operator_report(result, cfg.output_dir / op.op_name)
            all_results.append(result)

        if all_results and not getattr(args, "op", None):
            summary = write_experiment_summary(exp, all_results)
            print(f"\nExperiment avg score: {summary['avg_score']}/100")
            print(f"Passed: {summary['experiment_passed']}")

    _run_analysis(exp, ops, gen_results)
    progress.finish()

    ok_count_final = sum(1 for v in gen_results.values() if v.get("status") == "OK")
    avg_score_final = (ok_count_final / len(ops) * 100) if ops else 0.0
    operator_scores = {
        op_name: {"status": gr.get("status", "FAILED")}
        for op_name, gr in gen_results.items()
    }
    run_data = {
        "run_id": run_id,
        "experiment_id": exp.experiment_id,
        "platform": exp.target_soc,
        "operator_count": len(ops),
        "avg_score": avg_score_final,
        "operators": operator_scores,
        "system_snapshot": system_snapshot,
        "git_commit": system_snapshot.get("git_commit", ""),
        "tags": [],
    }
    save_run(run_data)
    print(f"\nRun {run_id!r} saved to history.")
    return 0


def register_commands(subparsers) -> None:
    """Bind the benchmark command names to routed dispatch."""

    for name, help_text in _COMMANDS.items():
        subparsers.add_parser(name, help=help_text)


def dispatch(args) -> int:
    """Route run to the benchmark package and bridge the rest for now."""

    from scripts.fusion_ops.experiment import __main__ as legacy_main

    handlers = {
        "run": cmd_run,
        "eval": legacy_main.cmd_eval,
        "report": legacy_main.cmd_report,
        "status": legacy_main.cmd_status,
        "analyze": legacy_main.cmd_analyze,
        "optimize": legacy_main.cmd_optimize,
        "auto": legacy_main.cmd_auto,
        "qualify": legacy_main.cmd_qualify,
        "resume": legacy_main.cmd_resume,
    }
    command = getattr(args, "command", None)
    envelope = getattr(args, "envelope", None)
    if command in _LEGACY_AGENT_COMMANDS and envelope is not None:
        provider = envelope.runtime.provider.strip().lower()
        if provider != _LEGACY_SUPPORTED_RUNTIME_PROVIDER:
            raise ValueError(
                "legacy bridge only supports runtime.provider='claude' "
                f"for {command}; got {envelope.runtime.provider!r}"
            )
    handler = handlers.get(command)
    if handler is None:
        raise ValueError(f"unsupported op_create command: {command!r}")
    return handler(args)
