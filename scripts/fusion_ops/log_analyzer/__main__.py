"""CLI entry point for the log analyzer.

Usage:
    python -m scripts.log_analyzer analyze [op_name] [--all]
    python -m scripts.log_analyzer list
    python -m scripts.log_analyzer show <op_name>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scripts.fusion_ops.config import cfg
from scripts.fusion_ops.log_analyzer.artifact_loader import ArtifactLoader
from scripts.fusion_ops.log_analyzer.extractors import (
    failure_summary,
    knowledge_issue,
    problem_solution,
    process_efficiency,
)
from scripts.fusion_ops.log_analyzer.report import generate_report


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_EXCLUDED_DIRS = {"log_analysis", "experiments"}


def _op_dirs_with_issues(output_dir: Path) -> list[Path]:
    """Return all op dirs under output_dir that contain op_issues.json.

    Excludes directories listed in _EXCLUDED_DIRS.
    """
    results: list[Path] = []
    if not output_dir.is_dir():
        return results
    for child in output_dir.iterdir():
        if not child.is_dir():
            continue
        if child.name in _EXCLUDED_DIRS:
            continue
        if (child / "op_issues.json").exists():
            results.append(child)
    return results


def _most_recently_modified_op_dir(output_dir: Path) -> Path | None:
    """Return the most recently modified op dir (by st_mtime)."""
    candidates: list[Path] = []
    if not output_dir.is_dir():
        return None
    for child in output_dir.iterdir():
        if not child.is_dir():
            continue
        if child.name in _EXCLUDED_DIRS:
            continue
        candidates.append(child)
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _run_analysis_for_op(op_dir: Path) -> Path:
    """Run all extractors for a single op dir and generate a report.

    Prints available artifacts and returns path to generated JSON.
    """
    loader = ArtifactLoader(op_dir)
    op_name = loader.op_name

    print(f"\n[{op_name}] Available artifacts:")
    for filename, status in loader.available_artifacts().items():
        print(f"  {filename}: {status}")

    print(f"[{op_name}] Running extractors...")
    problems = problem_solution.extract(loader)
    print(f"  problems_and_solutions: {len(problems)} records")

    knowledge = knowledge_issue.extract(loader)
    print(f"  knowledge_issues: {len(knowledge)} records")

    failures = failure_summary.extract(loader)
    print(f"  failure_summaries: {len(failures)} records")

    efficiency = process_efficiency.extract(loader)
    print(f"  process_efficiency: extracted")

    print(f"[{op_name}] Generating report...")
    json_path = generate_report(
        op_name=op_name,
        problems=problems,
        knowledge=knowledge,
        failures=failures,
        efficiency=efficiency,
        output_dir=cfg.output_dir / "log_analysis",
    )
    print(f"[{op_name}] Report written: {json_path}")
    return json_path


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_analyze(args: argparse.Namespace) -> int:
    """Handle the 'analyze' subcommand."""
    output_dir = cfg.output_dir

    if args.all:
        op_dirs = _op_dirs_with_issues(output_dir)
        if not op_dirs:
            print(
                f"No op directories with op_issues.json found under {output_dir}",
                file=sys.stderr,
            )
            return 1
        for op_dir in op_dirs:
            _run_analysis_for_op(op_dir)
        return 0

    if args.op_name:
        op_dir = output_dir / args.op_name
        if not op_dir.is_dir():
            print(f"Op directory not found: {op_dir}", file=sys.stderr)
            return 1
        _run_analysis_for_op(op_dir)
        return 0

    # Auto-select most recently modified op dir
    op_dir = _most_recently_modified_op_dir(output_dir)
    if op_dir is None:
        print(
            f"No op directories found under {output_dir}. "
            "Specify an op_name or use --all.",
            file=sys.stderr,
        )
        return 1
    print(f"Auto-selected most recently modified op: {op_dir.name}")
    _run_analysis_for_op(op_dir)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """Handle the 'list' subcommand."""
    analysis_root = cfg.output_dir / "log_analysis"
    if not analysis_root.is_dir():
        print("No reports found. Run 'analyze' first.")
        return 0

    found_any = False
    for child in sorted(analysis_root.iterdir()):
        if not child.is_dir():
            continue
        # Look for analysis_*.json files
        analysis_files = sorted(child.glob("analysis_*.json"))
        # Exclude latest.json from count
        analysis_files = [f for f in analysis_files if f.name != "latest.json"]
        if not analysis_files:
            continue
        found_any = True
        latest = analysis_files[-1]
        stem = latest.stem  # e.g. "analysis_20240101_120000"
        timestamp_part = stem.replace("analysis_", "")
        print(f"  {child.name}  {timestamp_part}  ({len(analysis_files)} report(s))")

    if not found_any:
        print("No reports found.")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    """Handle the 'show' subcommand."""
    op_dir = cfg.output_dir / "log_analysis" / args.op_name
    if not op_dir.is_dir():
        print(f"No analysis found for '{args.op_name}'. Run 'analyze' first.",
              file=sys.stderr)
        return 1

    # Find the latest markdown report
    md_files = sorted(op_dir.glob("analysis_*.md"))
    if not md_files:
        print(
            f"No analysis markdown reports found for '{args.op_name}'. "
            "Run 'analyze' first.",
            file=sys.stderr,
        )
        return 1

    latest_md = md_files[-1]
    print(latest_md.read_text(encoding="utf-8"))
    return 0


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.log_analyzer",
        description="Analyze operator development artifacts and generate reports.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # analyze
    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Run analysis for an operator (or all operators).",
    )
    analyze_parser.add_argument(
        "op_name",
        nargs="?",
        default=None,
        help="Operator name (subdirectory of output/). "
             "Omit to auto-select the most recently modified op dir.",
    )
    analyze_parser.add_argument(
        "--all",
        action="store_true",
        help="Analyze all op directories that contain op_issues.json.",
    )

    # list
    subparsers.add_parser("list", help="List existing analysis reports.")

    # show
    show_parser = subparsers.add_parser(
        "show",
        help="Show the latest markdown report for an operator.",
    )
    show_parser.add_argument("op_name", help="Operator name.")

    args = parser.parse_args()

    if args.command == "analyze":
        return cmd_analyze(args)
    if args.command == "list":
        return cmd_list(args)
    if args.command == "show":
        return cmd_show(args)

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
