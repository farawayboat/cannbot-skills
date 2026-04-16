"""Benchmark CLI registration for op_create."""

from __future__ import annotations

import json
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from scripts.fusion_ops.config import cfg

from .evaluator import evaluate_operator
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
    exp_dir = cfg.output_dir / "experiments" / exp.experiment_id
    exp_dir.mkdir(parents=True, exist_ok=True)
    gen_results_path = exp_dir / "gen_results.json"
    gen_results_path.write_text(
        json.dumps(gen_results, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    print(f"  gen_results saved to {gen_results_path}")
    return gen_results_path


def _run_analysis(exp, ops, gen_results):
    from .analyzer import analyze_experiment, render_analysis_md

    exp_dir = cfg.output_dir / "experiments" / exp.experiment_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    report = analyze_experiment(exp, ops, gen_results)
    (exp_dir / "analysis.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    (exp_dir / "analysis.md").write_text(
        render_analysis_md(report),
        encoding="utf-8",
    )
    print(f"  Analysis written to {exp_dir / 'analysis.md'}")
    return report


def cmd_run(args) -> int:
    """Run the full experiment flow with benchmark-local generation."""

    from .code_review import review_all_operators
    from scripts.fusion_ops.experiment.history import (
        capture_system_snapshot,
        create_run_id,
        save_run,
    )
    from scripts.fusion_ops.experiment.manifest import Experiment
    from .report import (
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


def cmd_eval(args) -> int:
    """Evaluate only using benchmark-local evaluator/reporting."""

    from scripts.fusion_ops.experiment.manifest import Experiment
    from .report import write_experiment_summary, write_operator_report

    exp = Experiment.load(Path(args.manifest))
    print(f"Experiment: {exp.experiment_id} [eval-only mode]")

    all_results = []
    for op in exp.operators:
        if getattr(args, "op", None) and op.op_name != args.op:
            continue

        result = evaluate_operator(op, exp)
        write_operator_report(result, cfg.output_dir / op.op_name)
        all_results.append(result)

    if all_results and not getattr(args, "op", None):
        write_experiment_summary(exp, all_results)
    return 0


def cmd_analyze(args) -> int:
    """Run deep analysis on existing gen_results."""

    from .analyzer import analyze_experiment, render_analysis_md
    from scripts.fusion_ops.experiment.manifest import Experiment

    exp = Experiment.load(Path(args.manifest))
    ops = [op for op in exp.operators if not getattr(args, "op", None) or op.op_name == args.op]

    if getattr(args, "gen_results", None):
        gr_path = Path(args.gen_results)
    else:
        gr_path = cfg.output_dir / "experiments" / exp.experiment_id / "gen_results.json"

    if gr_path.exists():
        gen_results = json.loads(gr_path.read_text(encoding="utf-8"))
        print(f"Loaded gen_results from {gr_path}")
    else:
        print(f"No gen_results found at {gr_path}, using empty results")
        gen_results = {}

    report = analyze_experiment(exp, ops, gen_results)
    exp_dir = cfg.output_dir / "experiments" / exp.experiment_id
    exp_dir.mkdir(parents=True, exist_ok=True)
    (exp_dir / "analysis.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    (exp_dir / "analysis.md").write_text(render_analysis_md(report), encoding="utf-8")
    print(f"  Analysis written to {exp_dir / 'analysis.md'}")
    return 0


def cmd_report(args) -> int:
    """Regenerate experiment summary from existing per-operator reports."""

    from scripts.fusion_ops.experiment.manifest import Experiment
    from .report import write_experiment_summary

    exp = Experiment.load(Path(args.manifest))
    print(f"Regenerating summary for {exp.experiment_id}...")

    all_results = []
    for op in exp.operators:
        report_path = cfg.output_dir / op.op_name / "experiment_report.json"
        if report_path.exists():
            report = json.loads(report_path.read_text(encoding="utf-8"))
            all_results.append(
                {
                    "op_name": op.op_name,
                    "score_result": {
                        "score": report["score"],
                        "milestones": report["milestones"],
                    },
                }
            )
        else:
            print(f"  WARNING: No report for {op.op_name}")

    if all_results:
        write_experiment_summary(exp, all_results)
    return 0


def cmd_status(args) -> int:
    """Show experiment progress."""

    from scripts.fusion_ops.experiment.manifest import Experiment

    exp = Experiment.load(Path(args.manifest))
    print(f"Experiment: {exp.experiment_id}")
    print(f"Operators: {len(exp.operators)}")
    print()

    for op in exp.operators:
        report_path = cfg.output_dir / op.op_name / "experiment_report.json"
        if report_path.exists():
            report = json.loads(report_path.read_text(encoding="utf-8"))
            print(f"  {op.op_name:12s}  score={report['score']:3d}/100  milestones={report['milestones']}")
        else:
            print(f"  {op.op_name:12s}  [not evaluated]")
    return 0


def cmd_optimize(args) -> int:
    """Run optimizer agent on analysis results."""

    from scripts.fusion_ops.experiment.manifest import Experiment
    from .optimizer import optimize_experiment

    exp = Experiment.load(Path(args.manifest))
    exp_dir = cfg.output_dir / "experiments" / exp.experiment_id
    analysis_path = exp_dir / "analysis.json"

    if not analysis_path.exists():
        print(f"No analysis.json found at {analysis_path}")
        print("Run 'analyze' first: python -m scripts.experiment analyze <manifest>")
        return 1

    print(f"Experiment: {exp.experiment_id} [optimize mode]")
    print(f"  Analysis: {analysis_path}")
    apply_reviewed = getattr(args, "apply_reviewed", False)
    print(f"  dry-run: {args.dry_run}, auto-only: {args.auto_only}, apply-reviewed: {apply_reviewed}")

    record = optimize_experiment(
        exp,
        analysis_path,
        dry_run=args.dry_run,
        auto_only=args.auto_only,
        apply_reviewed=apply_reviewed,
    )

    print(f"\nOptimization complete: {record.get('status', '?')}")
    print(f"  Applied: {len(record.get('applied', []))}")
    print(f"  Skipped: {len(record.get('skipped', []))}")
    print(f"  Proposals: {len(record.get('proposals', []))}")
    return 0


def cmd_qualify(args) -> int:
    """Pre-scan operators: compile check + performance baseline."""

    from .manifest_builder import filter_catalog, load_catalog
    from scripts.fusion_ops.experiment.manifest import Experiment, OpEntry
    from .qualifier import qualify_manifest

    cann_arg = getattr(args, "cann", None)
    cann_path = Path(cann_arg) if cann_arg else Path(
        cfg.cann_home if hasattr(cfg, "cann_home") else "/usr/local/Ascend/ascend-toolkit/latest"
    )

    if getattr(args, "manifest", None):
        exp = Experiment.load(Path(args.manifest))
        operators = exp.operators
        platform = exp.target_soc
    else:
        catalog = load_catalog()
        complexity_range = None
        complexity = getattr(args, "complexity", None)
        if complexity:
            parts = complexity.split("-")
            if len(parts) == 2:
                complexity_range = (int(parts[0]), int(parts[1]))
            else:
                complexity_range = (0, int(parts[0]))

        pattern_arg = getattr(args, "pattern", None)
        repo_arg = getattr(args, "repo", None)
        platform = getattr(args, "platform", None) or "ascend950"
        patterns = pattern_arg.split(",") if pattern_arg else None
        repos = repo_arg.split(",") if repo_arg else None

        filtered = filter_catalog(
            catalog,
            platform=platform,
            patterns=patterns,
            repos=repos,
            complexity_range=complexity_range,
        )
        operators = [
            OpEntry(
                op_name=op["op_name"],
                repo=op.get("repo", ""),
                category=op.get("category", ""),
                pattern=op.get("pattern_type", "elementwise"),
                complexity=op.get("complexity", 0),
            )
            for op in filtered
        ]

    print(f"Qualifying {len(operators)} operator(s) on {platform}...")
    result = qualify_manifest(operators, platform=platform, cann=cann_path)

    out_path = Path(getattr(args, "out", "qualified.json"))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    total = result["total_scanned"]
    qualified = result["qualified"]
    print(f"Qualified: {qualified}/{total}")
    print(f"Results saved to {out_path}")
    return 0


def cmd_auto(args) -> int:
    """Closed-loop: run -> analyze -> optimize -> validate -> accept/rollback."""

    from .code_review import review_all_operators
    from scripts.fusion_ops.experiment.manifest import Experiment
    from .manifest import load_spec
    from .optimizer import FileSnapshot, optimize_experiment
    from scripts.fusion_ops.experiment.resume import Progress

    exp = Experiment.load(Path(args.manifest))
    manifest = getattr(args, "benchmark_spec", None)
    if manifest is None:
        manifest = load_spec(Path(args.manifest))
    skip_compile = args.skip_compile or exp.skip_compile
    if skip_compile:
        exp.skip_compile = True

    ops = list(exp.operators)
    if not ops:
        print("No operators selected.")
        return 0

    workers = min(args.workers or len(ops), len(ops))
    workers = max(workers, 1)
    max_rounds = args.max_rounds

    print(f"=== AUTO MODE (sandbox-validated): {exp.experiment_id} ===")
    print(f"Operators: {[o.op_name for o in ops]}")
    print(f"Max rounds: {max_rounds}, Workers: {workers}")
    if skip_compile:
        print("Mode: skip_compile (AI code review)")
    print()

    prev_ok_count = -1
    snapshot = None
    round_num = 0

    for round_num in range(1, max_rounds + 1):
        print(f"{'='*60}")
        print(f"  ROUND {round_num}/{max_rounds}")
        print(f"{'='*60}")

        run_dir = cfg.output_dir / "experiments" / exp.experiment_id / f"auto_{round_num}"
        progress = Progress.create(f"auto-{round_num}", [o.op_name for o in ops], run_dir)

        try:
            print(f"\n--- Step 1: Generate ({len(ops)} operators) ---")
            gen_results = _run_generation_with_progress(exp, manifest, ops, workers, progress)
            _save_gen_results(exp, gen_results)

            ok_count = sum(1 for v in gen_results.values() if v.get("status") == "OK")
            fail_count = len(gen_results) - ok_count
            print(f"\n  Results: {ok_count}/{len(ops)} OK, {fail_count} FAILED")

            if skip_compile and ok_count > 0:
                print(f"\n--- AI Code Review ({ok_count} candidates) ---")
                reviews = review_all_operators(ops, gen_results, target_soc=exp.target_soc)
                for op_name, review in reviews.items():
                    gen_results[op_name]["review"] = review
                    if review["status"] != "OK":
                        gen_results[op_name]["status"] = "FAILED"
                        gen_results[op_name]["failed_stage"] = "code_review"
                ok_count = sum(1 for v in gen_results.values() if v.get("status") == "OK")
                print(f"  After review: {ok_count}/{len(ops)} OK")
                _save_gen_results(exp, gen_results)

            if round_num > 1 and snapshot:
                if ok_count < prev_ok_count:
                    rolled = snapshot.rollback_all()
                    print(f"\n  REGRESSION DETECTED: {ok_count} OK < {prev_ok_count} OK (previous round)")
                    print(f"  Rolled back {rolled} file(s). Stopping auto mode.")
                    break
                elif ok_count == prev_ok_count:
                    snapshot.discard()
                    print(f"\n  No improvement ({ok_count} OK, same as previous round). Changes accepted. Stopping.")
                    break
                else:
                    snapshot.discard()
                    print(f"\n  Improvement: {prev_ok_count} -> {ok_count} OK. Previous round's changes accepted.")

            if ok_count == len(ops):
                if snapshot:
                    snapshot.discard()
                print(f"\n  All operators passed! Stopping.")
                break

            prev_ok_count = ok_count

            print(f"\n--- Step 2: Analyze ---")
            _run_analysis(exp, ops, gen_results)

            print(f"\n--- Step 3: Optimize (with anti-overfit filter) ---")
            exp_dir = cfg.output_dir / "experiments" / exp.experiment_id
            analysis_path = exp_dir / "analysis.json"

            if not analysis_path.exists():
                print("  No analysis.json — skipping optimization.")
                break

            snapshot = FileSnapshot()
            record = optimize_experiment(
                exp,
                analysis_path,
                dry_run=False,
                auto_only=True,
                ops=ops,
                gen_results=gen_results,
                snapshot=snapshot,
            )

            applied_count = len(record.get("applied", []))
            skipped_count = len(record.get("skipped", []))
            review_count = record.get("review_items_count", 0)
            downgraded_count = len(record.get("downgraded", []))

            print(
                f"  Applied: {applied_count}, Skipped: {skipped_count}, "
                f"Downgraded: {downgraded_count}, Needs review: {review_count}"
            )

            if applied_count == 0:
                snapshot.discard()
                if review_count > 0 or downgraded_count > 0:
                    pending = review_count
                    print(
                        f"\n  No auto_apply items passed filters, but {pending} item(s) need human review."
                    )
                    plan_path = exp_dir / "optimization_plan.json"
                    if plan_path.exists():
                        plan = json.loads(plan_path.read_text(encoding="utf-8"))
                        for item in plan.get("items", []):
                            if item.get("safety") == "needs_review":
                                reason = item.get("downgrade_reason", "manual review required")
                                print(
                                    f"    - [{item.get('priority', '?')}] "
                                    f"{item.get('target_file')}: {reason}"
                                )
                    print(f"\n  Run 'optimize' without --auto-only to generate proposals.")
                else:
                    print(f"\n  No improvements found.")
                print(f"  Stopping auto mode.")
                break

            if round_num == max_rounds:
                print(f"\n  Reached max rounds ({max_rounds}). Last round's changes are UNVALIDATED.")
                print(f"  Run one more experiment to validate, or rollback with:")
                print(f"    Snapshot files: {snapshot.files}")
                break

            print(f"\n  {applied_count} optimization(s) applied. Next round will validate them...\n")
        finally:
            progress.finish()

    print(f"\n{'='*60}")
    print(f"  AUTO MODE COMPLETE — {round_num} round(s)")
    print(f"{'='*60}")

    exp_dir = cfg.output_dir / "experiments" / exp.experiment_id
    gr_path = exp_dir / "gen_results.json"
    if gr_path.exists():
        final = json.loads(gr_path.read_text(encoding="utf-8"))
        for name, result in final.items():
            status = result.get("status", "?")
            print(f"  {name:15s}  {status}")

    return 0


def cmd_resume(args) -> int:
    """Resume an interrupted op_create experiment run."""

    from scripts.fusion_ops.experiment.manifest import Experiment
    from scripts.fusion_ops.experiment.resume import Progress
    from .report import write_experiment_summary, write_operator_report

    run_dir = Path(args.run_dir)
    if not run_dir.exists():
        print(f"Run directory not found: {run_dir}")
        return 1

    progress = Progress.load(run_dir)
    if not progress.is_resumable:
        print(f"Run {progress.run_id!r} has status {progress.status!r} and is not resumable.")
        return 1

    print(f"Resuming run: {progress.run_id}")
    print(f"  Phase: {progress.phase}")
    print(f"  Completed: {len(progress.completed_ops)}")
    print(f"  Failed: {len(progress.failed_ops)}")
    print(f"  Pending: {len(progress.pending_ops)}")

    remaining = progress.get_remaining(include_failed=getattr(args, "retry_failed", False))
    if not remaining:
        print("No remaining operators to process.")
        progress.finish()
        return 0

    manifest_path = run_dir / "manifest.json"
    if not manifest_path.exists():
        if getattr(args, "manifest", None):
            manifest_path = Path(args.manifest)
        else:
            print(f"No manifest.json in run dir {run_dir} and --manifest not provided.")
            return 1

    exp = Experiment.load(manifest_path)
    op_map = {op.op_name: op for op in exp.operators}

    print(f"\nProcessing {len(remaining)} remaining operator(s)...")
    all_results = []
    for op_name in remaining:
        op = op_map.get(op_name)
        if op is None:
            print(f"  [{op_name}] Not found in manifest, skipping.")
            progress.mark_failed(op_name, "not found in manifest")
            continue

        progress.set_current(op_name)
        print(f"  [{op_name}] Evaluating...")
        try:
            result = evaluate_operator(op, exp)
            write_operator_report(result, cfg.output_dir / op_name)
            all_results.append(result)
            progress.mark_completed(op_name)
            print(f"  [{op_name}] Done.")
        except Exception as exc:
            reason = str(exc)
            progress.mark_failed(op_name, reason)
            print(f"  [{op_name}] FAILED: {reason}")

    if all_results:
        write_experiment_summary(exp, all_results)

    progress.finish()
    print(f"\nRun {progress.run_id!r} completed.")
    print(f"  Completed: {len(progress.completed_ops)}")
    print(f"  Failed: {len(progress.failed_ops)}")
    return 0


def register_commands(subparsers) -> None:
    """Bind the benchmark command names to routed dispatch."""

    for name, help_text in _COMMANDS.items():
        subparsers.add_parser(name, help=help_text)


def dispatch(args) -> int:
    """Route commands to the benchmark-local implementation."""

    handlers = {
        "run": cmd_run,
        "eval": cmd_eval,
        "report": cmd_report,
        "status": cmd_status,
        "analyze": cmd_analyze,
        "optimize": cmd_optimize,
        "auto": cmd_auto,
        "qualify": cmd_qualify,
        "resume": cmd_resume,
    }
    command = getattr(args, "command", None)
    handler = handlers.get(command)
    if handler is None:
        raise ValueError(f"unsupported op_create command: {command!r}")
    return handler(args)
