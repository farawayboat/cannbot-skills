#!/usr/bin/env python3
"""Compare two cannsim simulation results and generate a difference report.

Usage:
    python3 perf_compare.py <baseline_dir> <optimized_dir> [-o <output_file>]

Reuses parsing logic from perf_analyze.py.
Output: a Markdown comparison report.
"""

import argparse
import os
import sys

# Import shared parsing functions from perf_analyze
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from perf_analyze import parse_cannsim_log, parse_trace_json, format_duration

import glob
import re


def make_bar(value: float, max_value: float, width: int = 20) -> str:
    """Create a text bar chart segment."""
    if max_value <= 0:
        return ""
    filled = int(round(value / max_value * width))
    filled = min(filled, width)
    return "\u2588" * filled


def generate_comparison_report(
    baseline_dir: str,
    optimized_dir: str,
    baseline_sim: list,
    optimized_sim: list,
    baseline_traces: dict,
    optimized_traces: dict,
) -> str:
    """Generate a Markdown comparison report."""
    lines = []
    lines.append("# Performance Comparison")
    lines.append("")

    # Extract op names
    def extract_name(d):
        name = os.path.basename(d.rstrip("/"))
        m = re.search(r"test_aclnn_(.+)$", name)
        return m.group(1) if m else name

    baseline_name = extract_name(baseline_dir)
    optimized_name = extract_name(optimized_dir)

    lines.append(f"- **Baseline**: `{os.path.basename(baseline_dir.rstrip('/'))}`")
    lines.append(f"- **Optimized**: `{os.path.basename(optimized_dir.rstrip('/'))}`")
    lines.append("")

    # Overview table
    lines.append("## Overview")
    lines.append("")
    lines.append("| Metric | Baseline | Optimized | Delta | Change |")
    lines.append("|--------|----------|-----------|-------|--------|")

    # Cycles comparison
    b_cycle = baseline_sim[-1]["cycle"] if baseline_sim else None
    o_cycle = optimized_sim[-1]["cycle"] if optimized_sim else None
    if b_cycle is not None and o_cycle is not None:
        delta = o_cycle - b_cycle
        pct = (delta / b_cycle * 100) if b_cycle > 0 else 0
        sign = "+" if delta > 0 else ""
        lines.append(
            f"| Total Cycles | {b_cycle} | {o_cycle} | {sign}{delta} | {sign}{pct:.1f}% |"
        )

    # Per-unit comparison (use first core from each)
    b_core = list(baseline_traces.values())[0] if baseline_traces else None
    o_core = list(optimized_traces.values())[0] if optimized_traces else None

    unit_rows = []
    if b_core and o_core:
        all_units = set(b_core["units"].keys()) | set(o_core["units"].keys())
        for unit_name in sorted(all_units):
            b_dur = b_core["units"].get(unit_name, {}).get("duration", 0)
            o_dur = o_core["units"].get(unit_name, {}).get("duration", 0)
            if b_dur == 0 and o_dur == 0:
                continue
            delta = o_dur - b_dur
            pct = (delta / b_dur * 100) if b_dur > 0 else (100.0 if o_dur > 0 else 0)
            sign = "+" if delta > 0 else ""
            lines.append(
                f"| {unit_name} | {format_duration(b_dur)} | {format_duration(o_dur)} "
                f"| {sign}{format_duration(delta)} | {sign}{pct:.1f}% |"
            )
            unit_rows.append((unit_name, b_dur, o_dur, delta, pct))

    lines.append("")

    # Bottleneck shift analysis
    if b_core and o_core:
        lines.append("## Bottleneck Shift")
        lines.append("")

        b_total = sum(u["duration"] for u in b_core["units"].values())
        o_total = sum(u["duration"] for u in o_core["units"].values())

        if b_total > 0:
            b_top = max(b_core["units"].items(), key=lambda x: x[1]["duration"])
            b_pct = b_top[1]["duration"] / b_total * 100
            lines.append(f"- **Baseline bottleneck**: {b_top[0]} ({b_pct:.1f}%)")

        if o_total > 0:
            o_top = max(o_core["units"].items(), key=lambda x: x[1]["duration"])
            o_pct = o_top[1]["duration"] / o_total * 100
            lines.append(f"- **Optimized bottleneck**: {o_top[0]} ({o_pct:.1f}%)")

        if b_total > 0 and o_total > 0:
            if b_top[0] != o_top[0]:
                lines.append(
                    f"- Bottleneck shifted from **{b_top[0]}** to **{o_top[0]}**"
                )
            else:
                lines.append(f"- Bottleneck unchanged: **{b_top[0]}**")
        lines.append("")

    # Text bar chart
    if unit_rows:
        lines.append("## Per-Unit Comparison")
        lines.append("")
        lines.append("```")
        max_dur = max(max(r[1], r[2]) for r in unit_rows)
        for name, b_dur, o_dur, delta, pct in unit_rows:
            b_bar = make_bar(b_dur, max_dur)
            o_bar = make_bar(o_dur, max_dur)
            sign = "+" if delta > 0 else ""
            lines.append(
                f"{name:>10}: {b_bar} {format_duration(b_dur):>10} -> "
                f"{o_bar} {format_duration(o_dur):>10}  ({sign}{pct:.1f}%)"
            )
        lines.append("```")
        lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Compare two cannsim simulation results."
    )
    parser.add_argument("baseline_dir", help="Path to baseline cannsim output directory")
    parser.add_argument("optimized_dir", help="Path to optimized cannsim output directory")
    parser.add_argument(
        "-o", "--output",
        help="Output report file path (default: perf_comparison.md in current directory)",
    )
    args = parser.parse_args()

    for label, d in [("Baseline", args.baseline_dir), ("Optimized", args.optimized_dir)]:
        if not os.path.isdir(d):
            print(f"Error: {label} directory '{d}' does not exist.", file=sys.stderr)
            sys.exit(1)

    results = {}
    for label, d in [("baseline", args.baseline_dir), ("optimized", args.optimized_dir)]:
        d = os.path.abspath(d)
        log_path = os.path.join(d, "cannsim.log")
        sim = parse_cannsim_log(log_path) if os.path.exists(log_path) else []
        if not sim:
            print(f"Warning: No simulation results in {label} cannsim.log", file=sys.stderr)

        report_dir = os.path.join(d, "report")
        trace_files = sorted(glob.glob(os.path.join(report_dir, "trace_core*.json")))
        if not trace_files:
            print(f"Error: No trace files found in {label} {report_dir}", file=sys.stderr)
            sys.exit(1)

        traces = {}
        for tf in trace_files:
            base = os.path.basename(tf)
            m = re.search(r"trace_core(\d+)", base)
            core_name = f"Core {m.group(1)}" if m else base
            traces[core_name] = parse_trace_json(tf)

        results[label] = {"dir": d, "sim": sim, "traces": traces}

    report = generate_comparison_report(
        args.baseline_dir,
        args.optimized_dir,
        results["baseline"]["sim"],
        results["optimized"]["sim"],
        results["baseline"]["traces"],
        results["optimized"]["traces"],
    )

    output_path = args.output or "perf_comparison.md"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"Comparison report written to: {output_path}")


if __name__ == "__main__":
    main()
