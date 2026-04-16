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


def _generate_one(op, exp, sandbox=None):
    """Generate AI version for a single operator (runs in thread pool)."""
    from .generator import snapshot_original, generate_ai_version

    op_output = OUTPUT_DIR / op.op_name
    snapshot_original(op, op_output)
    gen_result = generate_ai_version(op, exp, sandbox=sandbox)
    return op, gen_result


def cmd_run(args):
    """Full experiment: generate + evaluate + report."""
    import shutil as _shutil
    from .manifest import Experiment
    from .evaluator import evaluate_operator
    from .report import write_operator_report, write_experiment_summary
    from .history import create_run_id, capture_system_snapshot, save_run
    from .resume import Progress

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

    # --- History + Resume setup ---
    run_id = create_run_id(exp.experiment_id)
    system_snapshot = capture_system_snapshot()

    exp_dir = OUTPUT_DIR / "experiments" / exp.experiment_id
    run_dir = exp_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    # Save manifest snapshot for resume support
    _shutil.copy2(args.manifest, run_dir / "manifest.json")

    # Initialize progress tracking
    op_names = [op.op_name for op in ops]
    progress = Progress.create(run_id, op_names, run_dir)

    print(f"Run ID: {run_id}")

    # --- Phase 1: Parallel generation ---
    gen_results = _run_generation_with_progress(exp, ops, workers, progress)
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

    # --- Finish progress tracking ---
    progress.finish()

    # --- Save run to history ---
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


def _run_generation_with_progress(exp, ops, workers, progress):
    """Run parallel generation with progress tracking, return gen_results dict."""
    gen_results = {}
    if workers <= 1:
        for op in ops:
            progress.set_current(op.op_name)
            try:
                _, gen_result = _generate_one(op, exp)
                gen_results[op.op_name] = gen_result
                print(f"  [{op.op_name}] Generation: {gen_result['status']}")
                if gen_result.get("status") == "FAILED":
                    progress.mark_failed(op.op_name, gen_result.get("failed_stage", "unknown"))
                else:
                    progress.mark_completed(op.op_name)
            except Exception as e:
                gen_results[op.op_name] = {"status": "FAILED", "error": str(e)}
                progress.mark_failed(op.op_name, str(e))
                print(f"  [{op.op_name}] Generation EXCEPTION: {e}")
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
                    if gen_result.get("status") == "FAILED":
                        progress.mark_failed(op.op_name, gen_result.get("failed_stage", "unknown"))
                    else:
                        progress.mark_completed(op.op_name)
                except Exception as e:
                    gen_results[op.op_name] = {"status": "FAILED", "error": str(e)}
                    progress.mark_failed(op.op_name, str(e))
                    print(f"  [{op.op_name}] Generation EXCEPTION: {e}")
    return gen_results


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


def cmd_qualify(args):
    """Pre-scan operators: compile check + performance baseline."""
    from .manifest_builder import load_catalog, filter_catalog
    from .qualifier import qualify_manifest
    from .manifest import OpEntry, Experiment

    cann_path = Path(args.cann) if args.cann else Path(
        cfg.cann_home if hasattr(cfg, "cann_home") else "/usr/local/Ascend/ascend-toolkit/latest"
    )

    if args.manifest:
        # Manifest mode: load experiment, use its operators
        exp = Experiment.load(Path(args.manifest))
        operators = exp.operators
        platform = exp.target_soc
    else:
        # Filter mode: load catalog, filter, convert to OpEntry list
        catalog = load_catalog()
        complexity_range = None
        if args.complexity:
            parts = args.complexity.split("-")
            if len(parts) == 2:
                complexity_range = (int(parts[0]), int(parts[1]))
            else:
                complexity_range = (0, int(parts[0]))

        patterns = args.pattern.split(",") if args.pattern else None
        repos = args.repo.split(",") if args.repo else None
        platform = args.platform or "ascend950"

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

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2, ensure_ascii=False, default=str)

    total = result["total_scanned"]
    qualified = result["qualified"]
    print(f"Qualified: {qualified}/{total}")
    print(f"Results saved to {out_path}")


def cmd_history(args):
    """List experiment run history."""
    from .history import load_index

    index = load_index()
    runs = index.get("runs", [])

    if args.experiment_id:
        runs = [r for r in runs if r.get("experiment_id") == args.experiment_id]

    if not runs:
        print("No runs found.")
        return

    # Print table header
    header = f"{'run_id':<40}  {'score':>6}  {'ops':>4}  {'commit':<10}  {'timestamp'}"
    print(header)
    print("-" * len(header))

    for run in runs:
        run_id = run.get("run_id", "?")
        score = run.get("avg_score", "?")
        score_str = f"{score:.1f}" if isinstance(score, (int, float)) else str(score)
        ops = run.get("operator_count", "?")
        commit = run.get("git_commit", "?") or "?"
        timestamp = run.get("timestamp", "?")
        print(f"{run_id:<40}  {score_str:>6}  {str(ops):>4}  {commit:<10}  {timestamp}")


def cmd_compare(args):
    """Compare two experiment runs."""
    from .history import compare_runs, render_comparison_md

    diff = compare_runs(args.run1, args.run2)
    md = render_comparison_md(diff)

    print(md)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md)
        print(f"Comparison saved to {out_path}")


def cmd_resume(args):
    """Resume an interrupted experiment run."""
    from .resume import Progress
    from .manifest import Experiment
    from .evaluator import evaluate_operator
    from .report import write_operator_report, write_experiment_summary

    run_dir = Path(args.run_dir)
    if not run_dir.exists():
        print(f"Run directory not found: {run_dir}")
        sys.exit(1)

    progress = Progress.load(run_dir)

    if not progress.is_resumable:
        print(f"Run {progress.run_id!r} has status {progress.status!r} and is not resumable.")
        sys.exit(1)

    print(f"Resuming run: {progress.run_id}")
    print(f"  Phase: {progress.phase}")
    print(f"  Completed: {len(progress.completed_ops)}")
    print(f"  Failed: {len(progress.failed_ops)}")
    print(f"  Pending: {len(progress.pending_ops)}")

    remaining = progress.get_remaining(include_failed=args.retry_failed)
    if not remaining:
        print("No remaining operators to process.")
        progress.finish()
        return

    # Load the experiment manifest
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.exists():
        # Try args.manifest if provided
        if args.manifest:
            manifest_path = Path(args.manifest)
        else:
            print(f"No manifest.json in run dir {run_dir} and --manifest not provided.")
            sys.exit(1)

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
            write_operator_report(result, OUTPUT_DIR / op_name)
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


def cmd_isolate(args):
    """Manage sandbox isolation environments."""
    from .sandbox import Sandbox

    action = args.action
    run_id = args.run_id
    repos = args.repos.split(",") if args.repos else []

    sandbox_root = Path(args.sandbox_root) if args.sandbox_root else None
    sb = Sandbox(run_id=run_id, repos=repos, sandbox_root=sandbox_root)

    if action == "create":
        if not repos:
            print("--repos is required for 'create' action.")
            sys.exit(1)
        path = sb.create()
        print(f"Sandbox created at {path}")
        for repo in repos:
            print(f"  {repo} -> {sb.repo_path(repo)}")

    elif action == "collect":
        if not args.op_name or not args.repo or not args.category:
            print("--op-name, --repo, and --category are required for 'collect' action.")
            sys.exit(1)
        sb.collect(args.op_name, args.repo, args.category)
        print(f"Collected {args.op_name} from sandbox repo {args.repo}/{args.category}")

    elif action == "cleanup":
        # For cleanup, we need to reconstruct worktree list from sandbox_root
        if sandbox_root and sandbox_root.exists():
            # Reconstruct repos from existing dirs if not provided
            if not repos:
                repos = [d.name for d in sandbox_root.iterdir() if d.is_dir()]
                sb.repos = repos
                sb._worktrees = [(cfg.workspace_root / r, sandbox_root / r) for r in repos]
        sb.cleanup()
        print(f"Sandbox {run_id!r} cleaned up.")

    else:
        print(f"Unknown action: {action!r}. Use create, collect, or cleanup.")
        sys.exit(1)


class _BenchmarkSubparsers:
    """Subparser wrapper that defaults benchmark commands to routed dispatch."""

    def __init__(self, subparsers, benchmark_name=None):
        self._subparsers = subparsers
        self._benchmark_name = benchmark_name

    def add_parser(self, name: str, **kwargs):
        parser = self._subparsers.choices.get(name)
        if parser is None:
            parser = self._subparsers.add_parser(name, **kwargs)
        parser.set_defaults(handler=dispatch_benchmark_command)
        if self._benchmark_name is not None:
            parser.set_defaults(benchmark_name=self._benchmark_name)
        return parser


def _resolve_manifest_path(args) -> Path:
    if getattr(args, "command", None) == "resume":
        if getattr(args, "manifest", None):
            return Path(args.manifest)
        return Path(args.run_dir) / "manifest.json"
    return Path(args.manifest)


def _manifest_schema_version(path: Path) -> int:
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    return data.get("schema_version", 1)


def _load_benchmark_from_manifest(args):
    from .benchmarks import load_builtin_benchmarks
    from .manifest_envelope import load_manifest_envelope
    from .registry import get_benchmark

    load_builtin_benchmarks()
    manifest_path = _resolve_manifest_path(args)
    envelope = load_manifest_envelope(manifest_path)
    plugin = get_benchmark(envelope.benchmark)
    spec = plugin.load_spec(manifest_path)
    return manifest_path, envelope, plugin, spec


def _legacy_handler_for_command(command: str | None):
    return {
        "run": cmd_run,
        "eval": cmd_eval,
        "report": cmd_report,
        "status": cmd_status,
        "analyze": cmd_analyze,
        "optimize": cmd_optimize,
        "auto": cmd_auto,
        "qualify": cmd_qualify,
        "resume": cmd_resume,
    }.get(command)


def dispatch_benchmark_command(args):
    """Dispatch a benchmark command using the manifest envelope registry."""

    from .registry import get_benchmark

    manifest = getattr(args, "manifest", None)
    has_manifest_source = bool(manifest) or (
        getattr(args, "command", None) == "resume" and getattr(args, "run_dir", None)
    )
    if has_manifest_source:
        manifest_path = _resolve_manifest_path(args)
        if _manifest_schema_version(manifest_path) != 2:
            handler = _legacy_handler_for_command(getattr(args, "command", None))
            if handler is None:
                raise ValueError(
                    f"benchmark dispatch requires supported command, got {getattr(args, 'command', None)!r}"
                )
            args.manifest = str(manifest_path)
            args.manifest_path = manifest_path
            args.envelope = None
            args.benchmark_plugin = None
            args.benchmark_spec = None
            return handler(args)
        manifest_path, envelope, plugin, spec = _load_benchmark_from_manifest(args)
        args.manifest = str(manifest_path)
        args.manifest_path = manifest_path
        args.envelope = envelope
        args.benchmark_plugin = plugin
        args.benchmark_spec = spec
    else:
        benchmark_name = getattr(args, "benchmark_name", None)
        if benchmark_name is None:
            raise ValueError("benchmark dispatch requires either a manifest or benchmark_name")
        args.manifest_path = None
        args.envelope = None
        plugin = get_benchmark(benchmark_name)
        args.benchmark_plugin = plugin
        args.benchmark_spec = None
    return plugin.dispatch(args)


def cmd_benchmarks(_args):
    """List registered benchmark plugins."""

    from .benchmarks import load_builtin_benchmarks
    from .registry import list_benchmarks

    load_builtin_benchmarks()
    names = sorted(list_benchmarks())
    if not names:
        print("No benchmarks registered.")
        return 0

    for name in names:
        print(name)
    return 0


def cmd_validate_manifest(args):
    """Validate that a manifest envelope resolves to a registered benchmark."""

    manifest_path, envelope, plugin, spec = _load_benchmark_from_manifest(args)
    print(f"Manifest: {manifest_path}")
    print(f"Schema version: {envelope.schema_version}")
    print(f"Benchmark: {envelope.benchmark}")
    print(f"Runtime provider: {envelope.runtime.provider}")
    print(f"Plugin: {plugin.name}")
    print(f"Spec type: {type(spec).__name__}")
    return 0


def _register_fallback_benchmark_commands(subparsers):
    benchmark_subparsers = _BenchmarkSubparsers(subparsers)

    p_run = benchmark_subparsers.add_parser("run", help="Full experiment: generate + evaluate + report")
    p_run.add_argument("manifest", help="Path to experiment.json")
    p_run.add_argument("--op", default=None, help="Run only this operator")
    p_run.add_argument("--workers", type=int, default=None,
                       help="Max parallel generation workers (default: number of operators)")
    p_run.add_argument("--skip-compile", action="store_true",
                       help="Skip compilation, use AI code review instead")

    p_eval = benchmark_subparsers.add_parser("eval", help="Evaluate only (skip generation)")
    p_eval.add_argument("manifest", help="Path to experiment.json")
    p_eval.add_argument("--op", default=None, help="Evaluate only this operator")

    p_report = benchmark_subparsers.add_parser("report", help="Regenerate summary from existing reports")
    p_report.add_argument("manifest", help="Path to experiment.json")

    p_status = benchmark_subparsers.add_parser("status", help="Show experiment progress")
    p_status.add_argument("manifest", help="Path to experiment.json")

    p_analyze = benchmark_subparsers.add_parser("analyze", help="Run deep post-mortem analysis")
    p_analyze.add_argument("manifest", help="Path to experiment.json")
    p_analyze.add_argument("--op", default=None, help="Analyze only this operator")
    p_analyze.add_argument("--gen-results", default=None,
                           help="Path to gen_results.json (default: auto-detect)")

    p_optimize = benchmark_subparsers.add_parser("optimize", help="Run optimizer agent on analysis results")
    p_optimize.add_argument("manifest", help="Path to experiment.json")
    p_optimize.add_argument("--dry-run", action="store_true",
                            help="Generate plan only, do not execute")
    p_optimize.add_argument("--auto-only", action="store_true",
                            help="Execute auto_apply items only, skip needs_review proposals")
    p_optimize.add_argument("--apply-reviewed", action="store_true",
                            help="Also execute needs_review items (after human review)")

    p_auto = benchmark_subparsers.add_parser("auto", help="Closed-loop: run → analyze → optimize → re-run all")
    p_auto.add_argument("manifest", help="Path to experiment.json")
    p_auto.add_argument("--max-rounds", type=int, default=3,
                        help="Maximum optimization rounds (default: 3)")
    p_auto.add_argument("--workers", type=int, default=None,
                        help="Max parallel generation workers")
    p_auto.add_argument("--skip-compile", action="store_true",
                        help="Skip compilation, use AI code review instead")

    p_qualify = benchmark_subparsers.add_parser("qualify", help="Pre-scan operators: compile check + performance baseline")
    p_qualify.add_argument("manifest", nargs="?", default=None,
                           help="Path to experiment.json (manifest mode). Omit to use filter mode.")
    p_qualify.add_argument("--platform", default=None,
                           help="Target platform, e.g. ascend950 or ascend910b (filter mode)")
    p_qualify.add_argument("--pattern", default=None,
                           help="Comma-separated pattern types, e.g. elementwise,activation (filter mode)")
    p_qualify.add_argument("--repo", default=None,
                           help="Comma-separated repo names, e.g. ops-math,ops-nn (filter mode)")
    p_qualify.add_argument("--complexity", default=None,
                           help="Complexity range, e.g. 0-2 (filter mode)")
    p_qualify.add_argument("--cann", default=None,
                           help="Path to CANN installation root (default: from config or $ASCEND_HOME_PATH)")
    p_qualify.add_argument("--out", default="qualified.json",
                           help="Output path for qualified manifest JSON (default: qualified.json)")

    p_resume = benchmark_subparsers.add_parser("resume", help="Resume an interrupted experiment run")
    p_resume.add_argument("run_dir", help="Path to the run directory (contains progress.json)")
    p_resume.add_argument("--manifest", default=None,
                          help="Path to experiment.json (required if manifest.json not in run_dir)")
    p_resume.add_argument("--retry-failed", action="store_true",
                          help="Retry previously failed operators")


def build_parser():
    parser = argparse.ArgumentParser(description="Experiment framework root CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_benchmarks = sub.add_parser("benchmarks", help="List available benchmark plugins")
    p_benchmarks.set_defaults(handler=cmd_benchmarks)

    p_validate = sub.add_parser("validate-manifest", help="Validate a benchmark manifest envelope")
    p_validate.add_argument("manifest", help="Path to benchmark manifest JSON")
    p_validate.set_defaults(handler=cmd_validate_manifest)

    p_history = sub.add_parser("history", help="List experiment run history")
    p_history.add_argument("--experiment-id", default=None,
                           help="Filter by experiment ID")
    p_history.set_defaults(handler=cmd_history)

    p_compare = sub.add_parser("compare", help="Compare two experiment runs")
    p_compare.add_argument("run1", help="First run ID")
    p_compare.add_argument("run2", help="Second run ID")
    p_compare.add_argument("--out", default=None,
                           help="Save comparison Markdown to this file")
    p_compare.set_defaults(handler=cmd_compare)

    p_isolate = sub.add_parser("isolate", help="Manage sandbox isolation environments")
    p_isolate.add_argument("action", choices=["create", "collect", "cleanup"],
                           help="Action to perform")
    p_isolate.add_argument("run_id", help="Experiment run ID for the sandbox")
    p_isolate.add_argument("--repos", default=None,
                           help="Comma-separated repo names (required for create)")
    p_isolate.add_argument("--sandbox-root", default=None,
                           help="Override sandbox root directory (default: /tmp/experiment_{run_id})")
    p_isolate.add_argument("--op-name", default=None,
                           help="Operator name (required for collect)")
    p_isolate.add_argument("--repo", default=None,
                           help="Repo name for the operator (required for collect)")
    p_isolate.add_argument("--category", default=None,
                           help="Category subdirectory (required for collect)")
    p_isolate.set_defaults(handler=cmd_isolate)

    from .benchmarks import load_builtin_benchmarks
    from .registry import list_benchmarks

    load_builtin_benchmarks()
    _register_fallback_benchmark_commands(sub)

    for plugin in list_benchmarks().values():
        plugin_subparsers = _BenchmarkSubparsers(sub, benchmark_name=plugin.name)
        plugin.register_commands(plugin_subparsers)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.error(f"no handler configured for command: {args.command}")

    result = handler(args)
    if result is None:
        return 0
    return int(result)


if __name__ == "__main__":
    raise SystemExit(main())
