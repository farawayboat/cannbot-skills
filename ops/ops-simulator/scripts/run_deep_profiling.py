#!/usr/bin/env python3
"""
run_deep_profiling.py — 深度 profiling 分析编排脚本 (精简版 v2)

使用 trace_bubble_analyzer.py 统一替代 T1-T9 分散工具，
保留与 wm_ops.py 兼容的 JSON 输出格式。

用法:
    python3 run_deep_profiling.py \
        --work-dir output/{op_name}_evo_{ts}/{solution_ref} \
        --op-name {op_name} \
        [--simulator-dir <path>]   # 可选：已有 trace 数据时跳过 profiling_runner
        [--output <path>]          # 可选：输出 JSON 到文件

输出:
    合并 JSON，含 profiling_analysis + profiling_evidence + trace_reports
"""

import argparse
import json
import os
import sys
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _SCRIPT_DIR)

from trace_bubble_analyzer import _resolve_input, to_dict

from profiling_runner import run_simulator_profiling

_EVOLUTION_WM_SCRIPTS = os.path.abspath(
    os.path.join(_SCRIPT_DIR, "..", "..", "evolution-world-model", "scripts")
)
if _EVOLUTION_WM_SCRIPTS not in sys.path:
    sys.path.insert(0, _EVOLUTION_WM_SCRIPTS)

try:
    from profiling_evidence import extract_profiling_evidence
except ImportError:
    extract_profiling_evidence = None


def _build_profiling_analysis(reports):
    """将 trace_bubble_analyzer 报告转换为 profiling_analysis 格式。"""
    slowest_report = max(reports, key=lambda r: r.total_duration_us)

    durations = [r.total_duration_us for r in reports]
    imbalance_ratio = (
        max(durations) / min(durations)
        if len(durations) > 1 and min(durations) > 0 else 1.0
    )

    bubbles = slowest_report.bubbles
    total_bubble_us = sum(b.gap_us for b in bubbles)
    total_duration = slowest_report.total_duration_us

    category_durations = {}
    subtype_durations = {}
    for b in bubbles:
        category_durations[b.category] = category_durations.get(b.category, 0.0) + b.gap_us
        subtype_durations[b.sub_type] = subtype_durations.get(b.sub_type, 0.0) + b.gap_us

    d_class_pct = 0.0
    c_class_pct = 0.0
    pure_compute_pct = 100.0
    if total_duration > 0:
        bubble_pct = total_bubble_us / total_duration * 100
        pure_compute_pct = max(0.0, 100.0 - bubble_pct)
        d_class_pct = (
            category_durations.get("data_stall", 0.0)
            + category_durations.get("cube_vector", 0.0)
        ) / total_duration * 100
        c_class_pct = category_durations.get("scalar_overhead", 0.0) / total_duration * 100

    primary_bottleneck = slowest_report.top_bottleneck

    dominant_subtype = None
    if subtype_durations:
        dominant_subtype = max(subtype_durations, key=subtype_durations.get)

    overlap_status = "good"
    if total_duration > 0:
        no_overlap_pct = subtype_durations.get("d_no_overlap", 0.0) / total_duration * 100
        partial_overlap_pct = subtype_durations.get("d_partial_overlap", 0.0) / total_duration * 100
        if no_overlap_pct > 5:
            overlap_status = "none"
        elif partial_overlap_pct > 5:
            overlap_status = "partial"

    return {
        "imbalance_ratio": imbalance_ratio,
        "d_class_pct": d_class_pct,
        "c_class_pct": c_class_pct,
        "primary_bottleneck": primary_bottleneck,
        "pure_compute_pct": pure_compute_pct,
        "c_class_primary_cause": None,
        "overlap_status": overlap_status,
        "dominant_subtype": dominant_subtype,
        "pattern_type": None,
        "dma_efficiency": {},
        "_trace_reports": [to_dict(r) for r in reports],
    }


def run_deep_profiling(
    work_dir: str,
    op_name: str,
    simulator_dir: str = None,
    timeout: int = 3600,
    test_case_csv: str = None,
    case_id: str = None,
) -> dict:
    work_dir = str(Path(work_dir).resolve())
    result = {"success": False, "work_dir": work_dir, "op_name": op_name}

    # Step 0: 获取 simulator trace 目录
    if simulator_dir and os.path.isdir(simulator_dir):
        result["simulator_dir"] = simulator_dir
        result["trace_source"] = "reused"
    else:
        runner_result = run_simulator_profiling(
            work_dir=work_dir,
            op_name=op_name,
            timeout=timeout,
            test_case_csv=test_case_csv,
            case_id=case_id,
        )
        if not runner_result.get("success"):
            result["error"] = f"profiling_runner failed: {runner_result.get('error', 'unknown')}"
            return result
        simulator_dir = runner_result["simulator_dir"]
        result["simulator_dir"] = simulator_dir
        result["trace_source"] = "generated"

    # Step 1: 运行 trace_bubble_analyzer 统一分析
    try:
        reports = _resolve_input(simulator_dir, "all")
    except Exception as e:
        result["error"] = f"trace_bubble_analyzer failed: {e}"
        return result

    if not reports:
        result["error"] = "trace_bubble_analyzer produced no reports"
        return result

    # Step 2: 构建 profiling_analysis
    profiling_analysis = _build_profiling_analysis(reports)
    result["profiling_analysis"] = profiling_analysis

    # Step 3: 调用 profiling_evidence 生成策略映射
    if extract_profiling_evidence is not None:
        evidence = extract_profiling_evidence({"profiling_analysis": profiling_analysis})
        result["profiling_evidence"] = evidence
    else:
        result["profiling_evidence"] = None
        result["warning"] = "profiling_evidence module not available"

    result["success"] = True
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Deep profiling orchestrator (v2, using trace_bubble_analyzer)"
    )
    parser.add_argument("--work-dir", required=True, help="Operator work directory")
    parser.add_argument("--op-name", required=True, help="Operator name")
    parser.add_argument("--simulator-dir", help="Existing simulator trace directory (skip profiling_runner)")
    parser.add_argument("--output", help="Output JSON file path (default: stdout)")
    parser.add_argument("--timeout", type=int, default=3600,
                        help="msprof simulator timeout in seconds (default: 3600)")
    parser.add_argument("--test-case-csv", default=None,
                        help="Path to test_cases.csv; when provided, use its shapes for profiling")
    parser.add_argument("--case-id", default=None,
                        help="Specific case_id from test_cases.csv (default: largest case)")
    args = parser.parse_args()

    result = run_deep_profiling(
        work_dir=args.work_dir,
        op_name=args.op_name,
        simulator_dir=args.simulator_dir,
        timeout=args.timeout,
        test_case_csv=args.test_case_csv,
        case_id=args.case_id,
    )

    output_json = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w") as f:
            f.write(output_json)
        print(f"Deep profiling result written to {args.output}")
    else:
        print(output_json)


if __name__ == "__main__":
    main()
