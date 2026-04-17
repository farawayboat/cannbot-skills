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
from pathlib import Path

from scripts.fusion_ops.config import cfg

PROJECT_ROOT = cfg.project_root
OUTPUT_DIR = cfg.output_dir


def _op_create_cli():
    from .benchmarks.op_create import cli as op_create_cli

    return op_create_cli


def _compat_op_create_spec(manifest_path: Path):
    from .benchmarks.op_create.types import OpCreateManifest, OpCreateSpec, OperatorSpec, TestMatrixSpec
    from .manifest import Experiment
    from .manifest_envelope import ManifestEnvelope, RuntimeConfig
    from scripts.fusion_ops.generate.pipeline import OPENCODE_MODELS

    experiment = Experiment.load(manifest_path)
    legacy_backend = (experiment.backend or "").strip().lower()
    if legacy_backend in {"codex", "claude", "opencode"}:
        provider = legacy_backend
        model = experiment.model or ""
    elif legacy_backend in OPENCODE_MODELS:
        provider = "opencode"
        model = experiment.model or OPENCODE_MODELS[legacy_backend]
    else:
        # Legacy eval backends like cannsim/pytorch previously fell back to Claude.
        provider = "claude"
        model = experiment.model or ""

    envelope = ManifestEnvelope(
        schema_version=1,
        benchmark="op_create",
        meta={
            "experiment_id": experiment.experiment_id,
            "description": experiment.description,
        },
        runtime=RuntimeConfig(
            provider=provider,
            model=model,
        ),
        spec={},
        source_path=manifest_path,
    )
    spec = OpCreateSpec(
        cann=experiment.cann,
        target_soc=experiment.target_soc,
        operators=[
            OperatorSpec(
                op_name=op.op_name,
                repo=op.repo,
                category=op.category,
                pattern=op.pattern,
                complexity=op.complexity,
                kernel_mode=op.kernel_mode,
                invoke_mode=op.invoke_mode,
            )
            for op in experiment.operators
        ],
        test_matrix=TestMatrixSpec(
            shapes=[list(shape) for shape in experiment.test_matrix.shapes],
            dtypes=list(experiment.test_matrix.dtypes),
        ),
        scoring=dict(experiment.scoring),
        thresholds=dict(experiment.thresholds),
        skip_compile=experiment.skip_compile,
    )
    return OpCreateManifest(envelope=envelope, spec=spec)


def _prepare_op_create_args(args, *, need_benchmark_spec: bool = False):
    manifest_path = _resolve_manifest_path(args)
    args.manifest = str(manifest_path)
    args.manifest_path = manifest_path

    if _manifest_schema_version(manifest_path) == 2:
        _, envelope, plugin, spec = _load_benchmark_from_manifest(args)
        args.envelope = envelope
        args.benchmark_plugin = plugin
        args.benchmark_spec = spec if need_benchmark_spec else None
        return args

    args.envelope = None
    args.benchmark_plugin = None
    args.benchmark_spec = _compat_op_create_spec(manifest_path) if need_benchmark_spec else None
    return args


def cmd_run(args):
    """Full experiment: delegate to benchmark-local op_create CLI."""

    _prepare_op_create_args(args, need_benchmark_spec=True)
    return _op_create_cli().cmd_run(args)


def cmd_analyze(args):
    """Run deep analysis on existing gen_results."""

    _prepare_op_create_args(args)
    return _op_create_cli().cmd_analyze(args)


def _run_analysis(exp, ops, gen_results):
    """Run deep analysis through the benchmark-local analyzer."""

    return _op_create_cli()._run_analysis(exp, ops, gen_results)


def cmd_eval(args):
    """Evaluate only (skip generation, use existing code)."""

    _prepare_op_create_args(args)
    return _op_create_cli().cmd_eval(args)


def cmd_report(args):
    """Regenerate experiment summary from existing per-operator reports."""

    _prepare_op_create_args(args)
    return _op_create_cli().cmd_report(args)


def cmd_optimize(args):
    """Run optimizer agent on analysis results."""

    _prepare_op_create_args(args)
    return _op_create_cli().cmd_optimize(args)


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

    _prepare_op_create_args(args, need_benchmark_spec=True)
    return _op_create_cli().cmd_auto(args)


def cmd_status(args):
    """Show experiment progress."""

    _prepare_op_create_args(args)
    return _op_create_cli().cmd_status(args)


def cmd_qualify(args):
    """Pre-scan operators: compile check + performance baseline."""

    if getattr(args, "manifest", None):
        _prepare_op_create_args(args)
    return _op_create_cli().cmd_qualify(args)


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

    return _op_create_cli().cmd_resume(args)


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
        if (
            getattr(args, "command", None) == "resume"
            and not manifest
            and not (Path(args.run_dir) / "manifest.json").exists()
        ):
            handler = _legacy_handler_for_command("resume")
            if handler is None:
                raise ValueError("benchmark dispatch requires supported command, got 'resume'")
            return handler(args)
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
