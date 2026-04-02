"""CLI entry point for experiment framework.

Usage:
    python -m scripts.experiment run experiment.json
    python -m scripts.experiment eval experiment.json [--op NAME]
    python -m scripts.experiment report experiment.json
    python -m scripts.experiment status experiment.json
    python -m scripts.experiment analyze experiment.json [--op NAME] [--gen-results PATH]
    python -m scripts.experiment optimize experiment.json [--dry-run] [--auto-only]
    python -m scripts.experiment auto experiment.json [--max-rounds N] [--workers N]
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from scripts.fusion_ops.config import cfg

PROJECT_ROOT = cfg.project_root
OUTPUT_DIR = cfg.output_dir


def _generate_one(op, exp):
    """Generate AI version for a single operator (runs in thread pool)."""
    from .generator import snapshot_original, generate_ai_version

    op_output = OUTPUT_DIR / op.op_name
    snapshot_original(op, op_output)
    gen_result = generate_ai_version(op, exp)
    return op, gen_result


def cmd_run(args):
    """Full experiment: generate + evaluate + report."""
    from .manifest import Experiment
    from .evaluator import evaluate_operator
    from .report import write_operator_report, write_experiment_summary

    exp = Experiment.load(Path(args.manifest))
    skip_compile = args.skip_compile or exp.skip_compile
    if skip_compile:
        exp.skip_compile = True

    ops = [op for op in exp.operators if not args.op or op.op_name == args.op]

    workers = min(args.workers or len(ops), len(ops))
    print(f"Experiment: {exp.experiment_id}")
    print(f"Operators: {[o.op_name for o in ops]}")
    print(f"Test matrix: {len(exp.test_cases)} cases per operator")
    print(f"Generation workers: {workers}")
    if skip_compile:
        print(f"Mode: skip_compile (AI code review)")

    # --- Phase 1: Parallel generation ---
    gen_results = _run_generation(exp, ops, workers)
    _save_gen_results(exp, gen_results)

    if skip_compile:
        # --- AI Code Review (replaces phases 2-3) ---
        from .code_review import review_all_operators
        ok_count = sum(1 for v in gen_results.values() if v.get("status") == "OK")
        print(f"\n--- AI Code Review ({ok_count} candidates) ---")
        reviews = review_all_operators(ops, gen_results,
                                       target_soc=exp.target_soc)
        for op_name, review in reviews.items():
            gen_results[op_name]["review"] = review
            if review["status"] != "OK":
                gen_results[op_name]["status"] = "FAILED"
                gen_results[op_name]["failed_stage"] = "code_review"
        _save_gen_results(exp, gen_results)
        ok_count = sum(1 for v in gen_results.values() if v.get("status") == "OK")
        print(f"  After review: {ok_count}/{len(ops)} OK")
    else:
        # --- Phase 2: Sequential evaluation ---
        all_results = []
        for op in ops:
            gen_result = gen_results.get(op.op_name, {})
            if gen_result.get("status") not in ("OK", "SKIPPED"):
                print(f"  [{op.op_name}] Generation failed, skipping evaluation")
                continue

            result = evaluate_operator(op, exp, gen_result=gen_result)
            write_operator_report(result, OUTPUT_DIR / op.op_name)
            all_results.append(result)

        # --- Phase 3: Summary ---
        if all_results and not args.op:
            summary = write_experiment_summary(exp, all_results)
            print(f"\nExperiment avg score: {summary['avg_score']}/100")
            print(f"Passed: {summary['experiment_passed']}")

    # --- Phase 4: Deep analysis ---
    _run_analysis(exp, ops, gen_results)


def _run_analysis(exp, ops, gen_results):
    """Run deep analysis and write output files."""
    from .analyzer import analyze_experiment, render_analysis_md

    print("\n--- Deep Analysis ---")
    report = analyze_experiment(exp, ops, gen_results)

    exp_dir = OUTPUT_DIR / "experiments" / exp.experiment_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    analysis_json = exp_dir / "analysis.json"
    with open(analysis_json, "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, default=str)

    analysis_md = exp_dir / "analysis.md"
    with open(analysis_md, "w") as f:
        f.write(render_analysis_md(report))

    print(f"  Analysis written to {analysis_md}")


def cmd_analyze(args):
    """Run deep analysis on existing gen_results."""
    from .manifest import Experiment

    exp = Experiment.load(Path(args.manifest))
    ops = [op for op in exp.operators if not args.op or op.op_name == args.op]

    # Load gen_results
    if args.gen_results:
        gr_path = Path(args.gen_results)
    else:
        gr_path = OUTPUT_DIR / "experiments" / exp.experiment_id / "gen_results.json"

    if gr_path.exists():
        with open(gr_path) as f:
            gen_results = json.load(f)
        print(f"Loaded gen_results from {gr_path}")
    else:
        print(f"No gen_results found at {gr_path}, using empty results")
        gen_results = {}

    _run_analysis(exp, ops, gen_results)


def cmd_eval(args):
    """Evaluate only (skip generation, use existing code)."""
    from .manifest import Experiment
    from .evaluator import evaluate_operator
    from .report import write_operator_report, write_experiment_summary

    exp = Experiment.load(Path(args.manifest))
    print(f"Experiment: {exp.experiment_id} [eval-only mode]")

    all_results = []

    for op in exp.operators:
        if args.op and op.op_name != args.op:
            continue

        result = evaluate_operator(op, exp)
        write_operator_report(result, OUTPUT_DIR / op.op_name)
        all_results.append(result)

    if all_results and not args.op:
        write_experiment_summary(exp, all_results)


def cmd_report(args):
    """Regenerate experiment summary from existing per-operator reports."""
    from .manifest import Experiment
    from .report import write_experiment_summary

    exp = Experiment.load(Path(args.manifest))
    print(f"Regenerating summary for {exp.experiment_id}...")

    # Load existing per-operator reports
    all_results = []
    for op in exp.operators:
        report_path = OUTPUT_DIR / op.op_name / "experiment_report.json"
        if report_path.exists():
            with open(report_path) as f:
                report = json.load(f)
            # Reconstruct minimal result for scorer
            all_results.append({
                "op_name": op.op_name,
                "score_result": {
                    "score": report["score"],
                    "milestones": report["milestones"],
                },
            })
        else:
            print(f"  WARNING: No report for {op.op_name}")

    if all_results:
        write_experiment_summary(exp, all_results)


def cmd_optimize(args):
    """Run optimizer agent on analysis results."""
    from .manifest import Experiment
    from .optimizer import optimize_experiment

    exp = Experiment.load(Path(args.manifest))
    exp_dir = OUTPUT_DIR / "experiments" / exp.experiment_id
    analysis_path = exp_dir / "analysis.json"

    if not analysis_path.exists():
        print(f"No analysis.json found at {analysis_path}")
        print("Run 'analyze' first: python -m scripts.experiment analyze <manifest>")
        sys.exit(1)

    print(f"Experiment: {exp.experiment_id} [optimize mode]")
    print(f"  Analysis: {analysis_path}")
    apply_reviewed = getattr(args, 'apply_reviewed', False)
    print(f"  dry-run: {args.dry_run}, auto-only: {args.auto_only}, apply-reviewed: {apply_reviewed}")

    record = optimize_experiment(
        exp, analysis_path,
        dry_run=args.dry_run,
        auto_only=args.auto_only,
        apply_reviewed=apply_reviewed,
    )

    print(f"\nOptimization complete: {record.get('status', '?')}")
    print(f"  Applied: {len(record.get('applied', []))}")
    print(f"  Skipped: {len(record.get('skipped', []))}")
    print(f"  Proposals: {len(record.get('proposals', []))}")


def _run_generation(exp, ops, workers):
    """Run parallel generation, return gen_results dict."""
    gen_results = {}
    if workers <= 1:
        for op in ops:
            op, gen_result = _generate_one(op, exp)
            gen_results[op.op_name] = gen_result
            print(f"  [{op.op_name}] Generation: {gen_result['status']}")
    else:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(_generate_one, op, exp): op
                for op in ops
            }
            for future in as_completed(futures):
                op = futures[future]
                try:
                    _, gen_result = future.result()
                    gen_results[op.op_name] = gen_result
                    print(f"  [{op.op_name}] Generation: {gen_result['status']}")
                except Exception as e:
                    gen_results[op.op_name] = {"status": "FAILED", "error": str(e)}
                    print(f"  [{op.op_name}] Generation EXCEPTION: {e}")
    return gen_results


def _save_gen_results(exp, gen_results):
    """Save gen_results.json to experiment directory."""
    exp_dir = OUTPUT_DIR / "experiments" / exp.experiment_id
    exp_dir.mkdir(parents=True, exist_ok=True)
    gen_results_path = exp_dir / "gen_results.json"
    with open(gen_results_path, "w") as f:
        json.dump(gen_results, f, indent=2, ensure_ascii=False, default=str)
    print(f"  gen_results saved to {gen_results_path}")
    return gen_results_path


def cmd_auto(args):
    """Closed-loop: run → analyze → optimize → validate → accept/rollback."""
    from .manifest import Experiment
    from .optimizer import optimize_experiment, FileSnapshot

    exp = Experiment.load(Path(args.manifest))
    skip_compile = args.skip_compile or exp.skip_compile
    if skip_compile:
        exp.skip_compile = True  # propagate to pipeline via generator

    ops = list(exp.operators)
    workers = min(args.workers or len(ops), len(ops))
    max_rounds = args.max_rounds

    print(f"=== AUTO MODE (sandbox-validated): {exp.experiment_id} ===")
    print(f"Operators: {[o.op_name for o in ops]}")
    print(f"Max rounds: {max_rounds}, Workers: {workers}")
    if skip_compile:
        print(f"Mode: skip_compile (AI code review)")
    print()

    prev_ok_count = -1
    snapshot = None  # tracks pending modifications from previous round
    round_num = 0

    for round_num in range(1, max_rounds + 1):
        print(f"{'='*60}")
        print(f"  ROUND {round_num}/{max_rounds}")
        print(f"{'='*60}")

        # --- Step 1: Run all operators ---
        print(f"\n--- Step 1: Generate ({len(ops)} operators) ---")
        gen_results = _run_generation(exp, ops, workers)
        _save_gen_results(exp, gen_results)

        ok_count = sum(1 for v in gen_results.values() if v.get("status") == "OK")
        fail_count = len(gen_results) - ok_count
        print(f"\n  Results: {ok_count}/{len(ops)} OK, {fail_count} FAILED")

        # --- Code review (skip_compile mode) ---
        if skip_compile and ok_count > 0:
            from .code_review import review_all_operators
            print(f"\n--- AI Code Review ({ok_count} candidates) ---")
            reviews = review_all_operators(ops, gen_results,
                                           target_soc=exp.target_soc)
            for op_name, review in reviews.items():
                gen_results[op_name]["review"] = review
                if review["status"] != "OK":
                    gen_results[op_name]["status"] = "FAILED"
                    gen_results[op_name]["failed_stage"] = "code_review"
            ok_count = sum(1 for v in gen_results.values() if v.get("status") == "OK")
            print(f"  After review: {ok_count}/{len(ops)} OK")

        # --- Step 2: Validate previous round's changes ---
        if round_num > 1 and snapshot:
            if ok_count < prev_ok_count:
                # REGRESSION! Roll back the changes from last round
                rolled = snapshot.rollback_all()
                print(f"\n  REGRESSION DETECTED: {ok_count} OK < {prev_ok_count} OK (previous round)")
                print(f"  Rolled back {rolled} file(s). Stopping auto mode.")
                break
            elif ok_count == prev_ok_count:
                # No improvement — accept changes (they didn't hurt) but stop
                snapshot.discard()
                print(f"\n  No improvement ({ok_count} OK, same as previous round). "
                      f"Changes accepted. Stopping.")
                break
            else:
                # Improvement! Accept changes permanently
                snapshot.discard()
                print(f"\n  Improvement: {prev_ok_count} → {ok_count} OK. "
                      f"Previous round's changes accepted.")

        if ok_count == len(ops):
            if snapshot:
                snapshot.discard()
            print(f"\n  All operators passed! Stopping.")
            break

        prev_ok_count = ok_count

        # --- Step 3: Analyze ---
        print(f"\n--- Step 2: Analyze ---")
        _run_analysis(exp, ops, gen_results)

        # --- Step 4: Optimize ---
        print(f"\n--- Step 3: Optimize (with anti-overfit filter) ---")
        exp_dir = OUTPUT_DIR / "experiments" / exp.experiment_id
        analysis_path = exp_dir / "analysis.json"

        if not analysis_path.exists():
            print("  No analysis.json — skipping optimization.")
            break

        # Create snapshot for this round's changes
        snapshot = FileSnapshot()

        record = optimize_experiment(
            exp, analysis_path,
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

        print(f"  Applied: {applied_count}, Skipped: {skipped_count}, "
              f"Downgraded: {downgraded_count}, Needs review: {review_count}")

        if applied_count == 0:
            snapshot.discard()  # nothing to validate
            if review_count > 0 or downgraded_count > 0:
                pending = review_count  # includes downgraded items
                print(f"\n  No auto_apply items passed filters, "
                      f"but {pending} item(s) need human review.")
                # Show downgraded items
                plan_path = exp_dir / "optimization_plan.json"
                if plan_path.exists():
                    with open(plan_path) as f:
                        plan = json.load(f)
                    for item in plan.get("items", []):
                        if item.get("safety") == "needs_review":
                            reason = item.get("downgrade_reason", "manual review required")
                            print(f"    - [{item.get('priority', '?')}] "
                                  f"{item.get('target_file')}: {reason}")
                print(f"\n  Run 'optimize' without --auto-only to generate proposals.")
            else:
                print(f"\n  No improvements found.")
            print(f"  Stopping auto mode.")
            break

        if round_num == max_rounds:
            # Last round — changes applied but not validated yet
            print(f"\n  Reached max rounds ({max_rounds}). "
                  f"Last round's changes are UNVALIDATED.")
            print(f"  Run one more experiment to validate, or rollback with:")
            print(f"    Snapshot files: {snapshot.files}")
            break

        print(f"\n  {applied_count} optimization(s) applied. "
              f"Next round will validate them...\n")

    # --- Final summary ---
    print(f"\n{'='*60}")
    print(f"  AUTO MODE COMPLETE — {round_num} round(s)")
    print(f"{'='*60}")

    exp_dir = OUTPUT_DIR / "experiments" / exp.experiment_id
    gr_path = exp_dir / "gen_results.json"
    if gr_path.exists():
        with open(gr_path) as f:
            final = json.load(f)
        for name, result in final.items():
            status = result.get("status", "?")
            print(f"  {name:15s}  {status}")


def cmd_status(args):
    """Show experiment progress."""
    from .manifest import Experiment

    exp = Experiment.load(Path(args.manifest))
    print(f"Experiment: {exp.experiment_id}")
    print(f"Operators: {len(exp.operators)}")
    print()

    for op in exp.operators:
        report_path = OUTPUT_DIR / op.op_name / "experiment_report.json"
        if report_path.exists():
            with open(report_path) as f:
                report = json.load(f)
            print(f"  {op.op_name:12s}  score={report['score']:3d}/100  milestones={report['milestones']}")
        else:
            print(f"  {op.op_name:12s}  [not evaluated]")


def main():
    parser = argparse.ArgumentParser(description="Experiment framework for operator benchmarking")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Full experiment: generate + evaluate + report")
    p_run.add_argument("manifest", help="Path to experiment.json")
    p_run.add_argument("--op", default=None, help="Run only this operator")
    p_run.add_argument("--workers", type=int, default=None,
                        help="Max parallel generation workers (default: number of operators)")
    p_run.add_argument("--skip-compile", action="store_true",
                        help="Skip compilation, use AI code review instead")

    p_eval = sub.add_parser("eval", help="Evaluate only (skip generation)")
    p_eval.add_argument("manifest", help="Path to experiment.json")
    p_eval.add_argument("--op", default=None, help="Evaluate only this operator")

    p_report = sub.add_parser("report", help="Regenerate summary from existing reports")
    p_report.add_argument("manifest", help="Path to experiment.json")

    p_status = sub.add_parser("status", help="Show experiment progress")
    p_status.add_argument("manifest", help="Path to experiment.json")

    p_analyze = sub.add_parser("analyze", help="Run deep post-mortem analysis")
    p_analyze.add_argument("manifest", help="Path to experiment.json")
    p_analyze.add_argument("--op", default=None, help="Analyze only this operator")
    p_analyze.add_argument("--gen-results", default=None,
                           help="Path to gen_results.json (default: auto-detect)")

    p_optimize = sub.add_parser("optimize", help="Run optimizer agent on analysis results")
    p_optimize.add_argument("manifest", help="Path to experiment.json")
    p_optimize.add_argument("--dry-run", action="store_true",
                            help="Generate plan only, do not execute")
    p_optimize.add_argument("--auto-only", action="store_true",
                            help="Execute auto_apply items only, skip needs_review proposals")
    p_optimize.add_argument("--apply-reviewed", action="store_true",
                            help="Also execute needs_review items (after human review)")

    p_auto = sub.add_parser("auto", help="Closed-loop: run → analyze → optimize → re-run all")
    p_auto.add_argument("manifest", help="Path to experiment.json")
    p_auto.add_argument("--max-rounds", type=int, default=3,
                        help="Maximum optimization rounds (default: 3)")
    p_auto.add_argument("--workers", type=int, default=None,
                        help="Max parallel generation workers")
    p_auto.add_argument("--skip-compile", action="store_true",
                        help="Skip compilation, use AI code review instead")

    args = parser.parse_args()

    dispatch = {
        "run": cmd_run,
        "eval": cmd_eval,
        "report": cmd_report,
        "status": cmd_status,
        "analyze": cmd_analyze,
        "optimize": cmd_optimize,
        "auto": cmd_auto,
    }
    dispatch[args.command](args)


if __name__ == "__main__":
    main()
