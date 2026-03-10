#!/usr/bin/env python3
"""Parse a cannsim output directory and generate a Markdown performance report.

Usage:
    python3 perf_analyze.py <cannsim_output_dir> [-o <output_file>]

The script reads:
  - cannsim.log  → total cycle count and simulation time
  - report/trace_core*.json → per-unit pipeline utilization (Chrome Trace format)

Output: a Markdown performance report written to <output_file> (default: perf_report.md
in the cannsim output directory).
"""

import argparse
import glob
import json
import os
import re
import sys
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

# Primary pipeline units shown in the report (ordered by typical importance)
PRIMARY_UNITS = ["VEC", "CUBE", "MTE2", "MTE3", "MTE1", "SCALAR"]

# Mapping from unit short name to optimization category hint
UNIT_HINTS = {
    "VEC": "Consider UB fusion to reduce GM round-trips, use low-latency instructions for reductions, minimize unnecessary Cast operations.",
    "CUBE": "Optimize L0A/L0B data reuse, use BT/FP buffer for bias/quant, accumulate results in L0C.",
    "MTE2": "Ensure GM transfer size >= 16KB, verify 512B address alignment, avoid multi-core same-address access.",
    "MTE3": "Batch UB→GM writes, ensure output alignment, consider ping-pong buffering.",
    "MTE1": "Check L1→L0 transfer patterns, verify data layout matches hardware requirements.",
    "SCALAR": "Reduce control-flow overhead, minimize TilingData struct size, move invariant computation to host.",
}


def parse_cannsim_log(log_path: str) -> List[Dict]:
    """Extract simulation results from cannsim.log.

    Returns a list of dicts with keys: cycle, sim_time, speed.
    Multiple entries may exist for multi-core simulations.
    """
    results = []
    pattern = re.compile(
        r"\[Hardware\] parallel simulation finish\.\s*"
        r"sim time:\s*([\d.]+)s,\s*"
        r"cycle:\s*(\d+),\s*"
        r"speed:\s*([\d.]+)KHz"
    )
    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            m = pattern.search(line)
            if m:
                results.append({
                    "sim_time": float(m.group(1)),
                    "cycle": int(m.group(2)),
                    "speed": float(m.group(3)),
                })
    return results


def parse_trace_json(trace_path: str) -> Dict:
    """Parse a Chrome Trace JSON file and return per-unit statistics.

    Returns a dict:
      {
        "pid_names": {pid: name, ...},
        "units": {
            unit_name: {"duration": total_dur, "events": count},
            ...
        }
      }
    """
    with open(trace_path, "r", encoding="utf-8") as f:
        events = json.load(f)

    # Handle both list format and {"traceEvents": [...]} format
    if isinstance(events, dict):
        events = events.get("traceEvents", [])

    # Step 1: build PID → unit name mapping from metadata events
    pid_names = {}
    for e in events:
        if e.get("ph") == "M" and e.get("name") == "process_name":
            raw_name = e.get("args", {}).get("name", "")
            # Names like "05_VEC", "04_MTE2" → extract the unit part
            parts = raw_name.split("_", 1)
            unit_name = parts[1] if len(parts) > 1 else raw_name
            pid_names[e["pid"]] = unit_name

    # Step 2: aggregate duration for "X" (complete) events
    unit_stats = defaultdict(lambda: {"duration": 0.0, "events": 0})
    for e in events:
        if e.get("ph") == "X" and "pid" in e:
            pid = e["pid"]
            name = pid_names.get(pid, f"PID_{pid}")
            dur = e.get("dur", 0)
            unit_stats[name]["duration"] += dur
            unit_stats[name]["events"] += 1

    return {"pid_names": pid_names, "units": dict(unit_stats)}


def parse_trace_intervals(trace_path: str) -> Dict:
    """Parse trace JSON and return per-unit event intervals.

    This function is used by perf_timeline.py to generate ASCII Gantt charts.

    Returns:
      {
        "pid_names": {pid: name, ...},
        "intervals": {
            unit_name: [(start, end), (start, end), ...],
            ...
        },
        "time_range": (min_ts, max_ts)
      }
    """
    with open(trace_path, "r", encoding="utf-8") as f:
        events = json.load(f)

    # Handle both list format and {"traceEvents": [...]} format
    if isinstance(events, dict):
        events = events.get("traceEvents", [])

    # Step 1: build PID → unit name mapping from metadata events
    pid_names = {}
    for e in events:
        if e.get("ph") == "M" and e.get("name") == "process_name":
            raw_name = e.get("args", {}).get("name", "")
            # Names like "05_VEC", "04_MTE2" → extract the unit part
            parts = raw_name.split("_", 1)
            unit_name = parts[1] if len(parts) > 1 else raw_name
            pid_names[e["pid"]] = unit_name

    # Step 2: collect intervals for "X" (complete) events
    intervals_by_unit = defaultdict(list)
    all_times = []

    for e in events:
        if e.get("ph") == "X" and "pid" in e:
            pid = e["pid"]
            name = pid_names.get(pid, f"PID_{pid}")
            ts = e.get("ts", 0)
            dur = e.get("dur", 0)
            start = ts
            end = ts + dur
            intervals_by_unit[name].append((start, end))
            all_times.append(start)
            all_times.append(end)

    # Step 3: compute global time range
    if all_times:
        time_range = (min(all_times), max(all_times))
    else:
        time_range = (0, 0)

    return {
        "pid_names": pid_names,
        "intervals": dict(intervals_by_unit),
        "time_range": time_range,
    }


def format_duration(dur_us: float) -> str:
    """Format duration with appropriate unit."""
    if dur_us >= 1_000_000:
        return f"{dur_us / 1_000_000:.2f}s"
    if dur_us >= 1_000:
        return f"{dur_us / 1_000:.2f}ms"
    return f"{dur_us:.1f}\u03bcs"


def generate_report(
    cannsim_dir: str,
    sim_results: List[Dict],
    core_traces: Dict[str, Dict],
) -> str:
    """Generate a Markdown performance report."""
    op_name = os.path.basename(cannsim_dir.rstrip("/"))
    # Try to extract a cleaner op name from the directory name
    # Format: cannsim_<timestamp>_test_aclnn_<op_name>
    m = re.search(r"test_aclnn_(.+)$", op_name)
    if m:
        op_name = m.group(1)

    lines = []
    lines.append(f"# Performance Report: {op_name}")
    lines.append("")

    # Summary
    lines.append("## Summary")
    lines.append("")
    if sim_results:
        last = sim_results[-1]
        lines.append(f"- **Total cycles**: {last['cycle']}")
        lines.append(f"- **Simulation time**: {last['sim_time']:.3f}s")
        lines.append(f"- **Simulation speed**: {last['speed']:.3f} KHz")
    else:
        lines.append("- *(No simulation results found in cannsim.log)*")
    lines.append(f"- **Cores analyzed**: {len(core_traces)}")
    lines.append("")

    # Per-core utilization
    for core_name in sorted(core_traces.keys()):
        trace = core_traces[core_name]
        units = trace["units"]

        lines.append(f"## Pipeline Utilization ({core_name})")
        lines.append("")

        # Calculate total duration across all units
        total_dur = sum(u["duration"] for u in units.values())

        # Build rows: primary units first, then others
        rows = []
        seen = set()
        for unit_name in PRIMARY_UNITS:
            if unit_name in units:
                seen.add(unit_name)
                u = units[unit_name]
                pct = (u["duration"] / total_dur * 100) if total_dur > 0 else 0
                rows.append((unit_name, u["duration"], pct, u["events"]))
        # Add remaining units not in PRIMARY_UNITS
        for unit_name in sorted(units.keys()):
            if unit_name not in seen:
                u = units[unit_name]
                pct = (u["duration"] / total_dur * 100) if total_dur > 0 else 0
                rows.append((unit_name, u["duration"], pct, u["events"]))

        # Add primary units with 0 if not present
        for unit_name in PRIMARY_UNITS:
            if unit_name not in units:
                rows.append((unit_name, 0.0, 0.0, 0))

        # Sort by duration descending
        rows.sort(key=lambda r: r[1], reverse=True)

        lines.append("| Unit | Duration | Percentage | Events |")
        lines.append("|------|----------|------------|--------|")
        for name, dur, pct, evts in rows:
            lines.append(f"| {name} | {format_duration(dur)} | {pct:.1f}% | {evts} |")
        lines.append("")

        # Bottleneck analysis
        lines.append("## Bottleneck Analysis")
        lines.append("")
        if rows and rows[0][1] > 0:
            primary = rows[0]
            lines.append(
                f"**Primary bottleneck**: **{primary[0]}** — "
                f"{primary[2]:.1f}% of total pipeline time"
            )
            if len(rows) > 1 and rows[1][1] > 0:
                secondary = rows[1]
                lines.append(
                    f"**Secondary**: **{secondary[0]}** — "
                    f"{secondary[2]:.1f}%"
                )

            # Check for pipeline bubble pattern
            active_units = [r for r in rows if r[2] > 5.0]
            if len(active_units) >= 3:
                max_pct = active_units[0][2]
                if max_pct < 40.0:
                    lines.append("")
                    lines.append(
                        "**Warning**: No single unit dominates (max {:.1f}%). "
                        "This may indicate pipeline bubbles or synchronization overhead.".format(max_pct)
                    )
        else:
            lines.append("*(No pipeline activity detected)*")
        lines.append("")

        # Recommendations
        lines.append("## Recommendations")
        lines.append("")
        for name, dur, pct, evts in rows[:3]:
            if pct > 5.0 and name in UNIT_HINTS:
                lines.append(f"- **{name}** ({pct:.1f}%): {UNIT_HINTS[name]}")
        lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Analyze cannsim simulation output and generate a performance report."
    )
    parser.add_argument(
        "cannsim_dir",
        help="Path to cannsim output directory (contains cannsim.log and report/)",
    )
    parser.add_argument(
        "-o", "--output",
        help="Output report file path (default: <cannsim_dir>/perf_report.md)",
    )
    args = parser.parse_args()

    cannsim_dir = os.path.abspath(args.cannsim_dir)
    if not os.path.isdir(cannsim_dir):
        print(f"Error: '{cannsim_dir}' is not a directory.", file=sys.stderr)
        sys.exit(1)

    # Parse cannsim.log
    log_path = os.path.join(cannsim_dir, "cannsim.log")
    sim_results = []
    if os.path.exists(log_path):
        sim_results = parse_cannsim_log(log_path)
        if not sim_results:
            print("Warning: No simulation results found in cannsim.log", file=sys.stderr)
    else:
        print("Warning: cannsim.log not found", file=sys.stderr)

    # Parse trace files
    report_dir = os.path.join(cannsim_dir, "report")
    trace_pattern = os.path.join(report_dir, "trace_core*.json")
    trace_files = sorted(glob.glob(trace_pattern))

    if not trace_files:
        print(f"Error: No trace_core*.json files found in {report_dir}", file=sys.stderr)
        sys.exit(1)

    core_traces = {}
    for tf in trace_files:
        # Extract core name from filename: trace_core0.json → Core 0
        base = os.path.basename(tf)
        m = re.search(r"trace_core(\d+)", base)
        core_name = f"Core {m.group(1)}" if m else base
        core_traces[core_name] = parse_trace_json(tf)

    # Generate report
    report = generate_report(cannsim_dir, sim_results, core_traces)

    # Write output
    output_path = args.output or os.path.join(cannsim_dir, "perf_report.md")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"Performance report written to: {output_path}")

    # Also print a brief summary to stdout
    if sim_results:
        last = sim_results[-1]
        print(f"Total cycles: {last['cycle']}, sim time: {last['sim_time']:.3f}s")
    if core_traces:
        first_core = list(core_traces.values())[0]
        units = first_core["units"]
        total_dur = sum(u["duration"] for u in units.values())
        if total_dur > 0:
            top = max(units.items(), key=lambda x: x[1]["duration"])
            pct = top[1]["duration"] / total_dur * 100
            print(f"Primary bottleneck: {top[0]} ({pct:.1f}%)")


if __name__ == "__main__":
    main()
