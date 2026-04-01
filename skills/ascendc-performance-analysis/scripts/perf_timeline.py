#!/usr/bin/env python3
"""Generate ASCII pipeline timeline visualization from cannsim trace files.

Usage:
    python3 perf_timeline.py <cannsim_output_dir> [-w WIDTH] [-c CORE] [--no-parallel] [--top N]

This script reads trace_core*.json files (Chrome Trace format) and renders
a terminal-friendly ASCII Gantt chart showing pipeline parallelism patterns.

Output example:
    Pipeline Timeline (Core 0)    Total: 192.09ms
    Time: 0 ─────────────────────────────────────────────────── 192.09ms

    SCALARLDST │████░░█████████░█████░░░░░████████░███████████│ 55.30ms  28.8%
    SCALAR     │███░░░████████░░████░░░░░░███████░░██████████░│ 46.09ms  24.0%
    RVECEX     │░░░░░░░░████░░░░░░████░░░░░░████░░░░░░████░░░│ 36.30ms  18.9%
    RVECST     │░░░░░░░░░░██░░░░░░░░██░░░░░░░░██░░░░░░░░██░░│ 19.03ms   9.9%
    RVECLD     │░░░░░░░░█░░░░░░░░█░░░░░░░░█░░░░░░░░█░░░░░░░░│ 13.86ms   7.2%
    MTE2       │██░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░│ 10.14ms   5.3%
    MTE3       │░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░██│  2.61ms   1.4%

    Parallelism: ▁▂▃▅▇█▇▅▃▂▁▃▅▇█▇▅▃▁  avg=2.3 units active
    Bubbles: 12 gaps, longest at 45.2ms (23.5%)
"""

import argparse
import glob
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

# Import the shared parsing function
try:
    from perf_analyze import parse_trace_intervals
except ImportError:
    # When run as standalone, use relative import
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "perf_analyze",
        os.path.join(os.path.dirname(__file__), "perf_analyze.py")
    )
    perf_analyze = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(perf_analyze)
    parse_trace_intervals = perf_analyze.parse_trace_intervals

# Unicode block characters for density visualization
DENSITY_CHARS = " ▁▂▃▄▅▆▇█"
ACTIVE_CHAR = "█"
IDLE_CHAR = "░"
BORDER_CHAR = "│"


def format_duration_us(dur_us: float) -> str:
    """Format duration in microseconds with appropriate unit."""
    if dur_us >= 1_000_000:
        return f"{dur_us / 1_000_000:.2f}s"
    if dur_us >= 1_000:
        return f"{dur_us / 1_000:.2f}ms"
    return f"{dur_us:.1f}us"


def compute_activity_grid(
    intervals_by_unit: Dict[str, List[Tuple[float, float]]],
    time_range: Tuple[float, float],
    width: int,
) -> Dict[str, List[bool]]:
    """Compute per-unit activity grid.

    Returns a dict mapping unit_name to a list[bool] of length `width`,
    where True indicates the unit was active during that time bucket.
    """
    min_ts, max_ts = time_range
    if max_ts <= min_ts or width <= 0:
        return {name: [False] * width for name in intervals_by_unit}

    bucket_size = (max_ts - min_ts) / width
    if bucket_size <= 0:
        bucket_size = 1

    result = {}
    for unit_name, intervals in intervals_by_unit.items():
        # Initialize all buckets as inactive
        activity = [False] * width

        for start, end in intervals:
            # Calculate which buckets this interval covers
            start_bucket = int((start - min_ts) / bucket_size)
            end_bucket = int((end - min_ts) / bucket_size)

            # Clamp to valid range
            start_bucket = max(0, min(start_bucket, width - 1))
            end_bucket = max(0, min(end_bucket, width - 1))

            # Mark all covered buckets as active
            for i in range(start_bucket, end_bucket + 1):
                activity[i] = True

        result[unit_name] = activity

    return result


def compute_parallelism(
    activity_grid: Dict[str, List[bool]],
) -> List[int]:
    """Compute per-bucket count of active units.

    Returns a list of integers, one per bucket, indicating how many
    units were active at that time.
    """
    if not activity_grid:
        return []

    width = len(next(iter(activity_grid.values())))
    parallelism = [0] * width

    for unit_name, activity in activity_grid.items():
        for i, active in enumerate(activity):
            if active:
                parallelism[i] += 1

    return parallelism


def find_bubbles(
    activity_grid: Dict[str, List[bool]],
    time_range: Tuple[float, float],
    width: int,
    min_gap_buckets: int = 2,
) -> List[Tuple[float, float]]:
    """Find consecutive all-idle buckets (pipeline bubbles).

    Returns a list of (start_time, duration) tuples for each detected bubble.
    Only bubbles at least min_gap_buckets long are reported.
    """
    parallelism = compute_parallelism(activity_grid)
    if not parallelism:
        return []

    min_ts, max_ts = time_range
    bucket_size = (max_ts - min_ts) / width if width > 0 else 1

    bubbles = []
    gap_start = None

    for i, count in enumerate(parallelism):
        if count == 0:
            if gap_start is None:
                gap_start = i
        else:
            if gap_start is not None:
                gap_len = i - gap_start
                if gap_len >= min_gap_buckets:
                    start_time = min_ts + gap_start * bucket_size
                    duration = gap_len * bucket_size
                    bubbles.append((start_time, duration))
                gap_start = None

    # Handle trailing gap
    if gap_start is not None:
        gap_len = width - gap_start
        if gap_len >= min_gap_buckets:
            start_time = min_ts + gap_start * bucket_size
            duration = gap_len * bucket_size
            bubbles.append((start_time, duration))

    return bubbles


def compute_unit_durations(
    intervals_by_unit: Dict[str, List[Tuple[float, float]]],
) -> Dict[str, float]:
    """Compute total duration for each unit."""
    durations = {}
    for unit_name, intervals in intervals_by_unit.items():
        total = sum(end - start for start, end in intervals)
        durations[unit_name] = total
    return durations


def render_timeline(
    activity_grid: Dict[str, List[bool]],
    parallelism: List[int],
    unit_durations: Dict[str, float],
    time_range: Tuple[float, float],
    width: int,
    top_n: int = 7,
    show_parallel: bool = True,
) -> str:
    """Render the ASCII timeline visualization.

    Returns a formatted string ready for printing.
    """
    min_ts, max_ts = time_range
    total_time = max_ts - min_ts
    total_duration = sum(unit_durations.values())

    lines = []

    # Header
    lines.append(f"Pipeline Timeline    Total: {format_duration_us(total_time)}")
    lines.append(f"Time: 0 {'─' * (width - 12)} {format_duration_us(total_time)}")
    lines.append("")

    # Sort units by duration (descending), filter out zero-duration
    sorted_units = [
        (name, dur) for name, dur in unit_durations.items() if dur > 0
    ]
    sorted_units.sort(key=lambda x: x[1], reverse=True)

    # Take top N units
    if top_n > 0:
        sorted_units = sorted_units[:top_n]

    # Render each unit row
    max_name_len = max(len(name) for name, _ in sorted_units) if sorted_units else 10
    name_len = max(max_name_len, 10)

    for unit_name, duration in sorted_units:
        activity = activity_grid.get(unit_name, [False] * width)
        pct = (duration / total_duration * 100) if total_duration > 0 else 0

        # Build the bar
        bar_chars = []
        for active in activity:
            bar_chars.append(ACTIVE_CHAR if active else IDLE_CHAR)
        bar = "".join(bar_chars)

        # Format the row
        dur_str = format_duration_us(duration)
        pct_str = f"{pct:.1f}%"
        line = f"{unit_name:<{name_len}} {BORDER_CHAR}{bar}{BORDER_CHAR} {dur_str:>10} {pct_str:>6}"
        lines.append(line)

    lines.append("")

    # Parallelism row
    if show_parallel and parallelism:
        max_parallel = max(parallelism) if parallelism else 1
        if max_parallel == 0:
            max_parallel = 1

        # Map parallelism counts to density characters
        para_chars = []
        for count in parallelism:
            if count == 0:
                idx = 0
            else:
                # Scale to 1-7 (skip 0 which is space)
                idx = min(7, max(1, int(count * 7 / max_parallel)))
            para_chars.append(DENSITY_CHARS[idx])
        para_bar = "".join(para_chars)

        avg_parallel = sum(parallelism) / len(parallelism) if parallelism else 0
        lines.append(f"Parallelism: {para_bar}  avg={avg_parallel:.1f} units active")

        # Bubble analysis
        bubbles = find_bubbles(activity_grid, time_range, width)
        if bubbles:
            bubble_count = len(bubbles)
            longest = max(bubbles, key=lambda x: x[1])
            longest_pct = (longest[1] / total_time * 100) if total_time > 0 else 0
            lines.append(
                f"Bubbles: {bubble_count} gaps, longest at "
                f"{format_duration_us(longest[0])} ({longest_pct:.1f}%)"
            )
        else:
            lines.append("Bubbles: None detected")

        # Double Buffer analysis (MTE2 vs RVEC overlap)
        mte2_activity = activity_grid.get("MTE2", [False] * width)
        rvecex_activity = activity_grid.get("RVECEX", [False] * width)
        rvecld_activity = activity_grid.get("RVECLD", [False] * width)

        # Check if we have both MTE2 and RVEC units
        has_mte2 = any(mte2_activity)
        has_rvec = any(rvecex_activity) or any(rvecld_activity)

        if has_mte2 and has_rvec:
            # Combine RVECEX and RVECLD for analysis
            rvec_combined = [
                rvecex_activity[i] or rvecld_activity[i]
                for i in range(width)
            ]
            overlap_count = sum(
                1 for i in range(width)
                if mte2_activity[i] and rvec_combined[i]
            )
            mte2_active = sum(mte2_activity)
            overlap_pct = (overlap_count / mte2_active * 100) if mte2_active > 0 else 0

            # Determine DB status
            if overlap_pct > 30:
                db_status = "Excellent"
            elif overlap_pct > 10:
                db_status = "Partial"
            elif overlap_pct > 0:
                db_status = "Minimal"
            else:
                db_status = "None (serial)"

            lines.append(
                f"DoubleBuffer: MTE2/RVEC overlap {overlap_pct:.1f}% ({db_status})"
            )

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Generate ASCII pipeline timeline visualization from cannsim trace."
    )
    parser.add_argument(
        "cannsim_dir",
        help="Path to cannsim output directory (contains report/trace_core*.json)",
    )
    parser.add_argument(
        "-w", "--width",
        type=int,
        default=60,
        help="Chart width in characters (default: 60)",
    )
    parser.add_argument(
        "-c", "--core",
        type=int,
        default=0,
        help="Core number to analyze (default: 0)",
    )
    parser.add_argument(
        "--no-parallel",
        action="store_true",
        help="Hide the parallelism row at the bottom",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=7,
        metavar="N",
        help="Show only top N units by duration (default: 7, use 0 for all)",
    )
    parser.add_argument(
        "-o", "--output",
        help="Output file path (default: stdout)",
    )
    args = parser.parse_args()

    cannsim_dir = os.path.abspath(args.cannsim_dir)
    if not os.path.isdir(cannsim_dir):
        print(f"Error: '{cannsim_dir}' is not a directory.", file=sys.stderr)
        sys.exit(1)

    # Find trace file for the specified core
    report_dir = os.path.join(cannsim_dir, "report")
    trace_file = os.path.join(report_dir, f"trace_core{args.core}.json")

    if not os.path.exists(trace_file):
        # Try to find any trace file
        trace_pattern = os.path.join(report_dir, "trace_core*.json")
        trace_files = sorted(glob.glob(trace_pattern))
        if not trace_files:
            print(f"Error: No trace_core*.json files found in {report_dir}", file=sys.stderr)
            sys.exit(1)
        if args.core != 0 or len(trace_files) == 1:
            trace_file = trace_files[0]
            print(f"Using {os.path.basename(trace_file)}", file=sys.stderr)
        else:
            print(f"Error: trace_core{args.core}.json not found. Available: {[os.path.basename(f) for f in trace_files]}", file=sys.stderr)
            sys.exit(1)

    # Parse trace intervals
    trace_data = parse_trace_intervals(trace_file)
    intervals_by_unit = trace_data["intervals"]
    time_range = trace_data["time_range"]

    if not intervals_by_unit:
        print("Error: No event intervals found in trace file.", file=sys.stderr)
        sys.exit(1)

    # Compute activity grid
    activity_grid = compute_activity_grid(intervals_by_unit, time_range, args.width)

    # Compute parallelism
    parallelism = compute_parallelism(activity_grid)

    # Compute unit durations
    unit_durations = compute_unit_durations(intervals_by_unit)

    # Render timeline
    output = render_timeline(
        activity_grid,
        parallelism,
        unit_durations,
        time_range,
        args.width,
        top_n=args.top,
        show_parallel=not args.no_parallel,
    )

    # Add core info to header
    core_name = f"Core {args.core}"
    output = output.replace(
        "Pipeline Timeline",
        f"Pipeline Timeline ({core_name})"
    )

    # Output
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
            f.write("\n")
        print(f"Timeline written to: {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()
