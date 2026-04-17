"""Report generation for the op_create benchmark."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from scripts.fusion_ops.config import cfg
from scripts.fusion_ops.experiment.manifest import Experiment


OUTPUT_DIR = cfg.output_dir


def write_operator_report(op_result: dict, output_dir: Path):
    """Write a per-operator report as JSON and Markdown."""

    output_dir.mkdir(parents=True, exist_ok=True)

    report = {
        "op_name": op_result["op_name"],
        "generated_at": datetime.now().isoformat(),
        "score": op_result["score_result"]["score"],
        "milestones": op_result["score_result"]["milestones"],
        "precision": op_result.get("precision"),
        "performance": op_result.get("performance"),
        "test_results": op_result.get("test_results", []),
        "trace": op_result.get("trace"),
    }

    json_path = output_dir / "experiment_report.json"
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)

    md_path = output_dir / "experiment_report.md"
    md_path.write_text(_render_operator_md(report), encoding="utf-8")
    return report


def write_experiment_summary(experiment: Experiment, op_results: list[dict]):
    """Write experiment-level aggregation report."""

    exp_dir = OUTPUT_DIR / "experiments" / experiment.experiment_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    scores = [r["score_result"]["score"] for r in op_results]
    avg_score = sum(scores) / len(scores) if scores else 0

    milestone_names = [
        "M0_spec",
        "M1_design",
        "M2_code",
        "M3_compile",
        "M4_precision",
        "M5_perf_ok",
        "M6_perf_good",
    ]
    funnel = {}
    for milestone in milestone_names:
        funnel[milestone] = sum(
            1 for result in op_results if result["score_result"]["milestones"].get(milestone, False)
        )

    summary = {
        "experiment_id": experiment.experiment_id,
        "generated_at": datetime.now().isoformat(),
        "operator_count": len(op_results),
        "avg_score": round(avg_score, 1),
        "scores": {r["op_name"]: r["score_result"]["score"] for r in op_results},
        "funnel": funnel,
        "thresholds": experiment.thresholds,
        "experiment_passed": avg_score >= experiment.thresholds["experiment_pass"],
    }

    json_path = exp_dir / "experiment_summary.json"
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)

    md_path = exp_dir / "experiment_summary.md"
    md_path.write_text(_render_summary_md(summary, op_results, experiment), encoding="utf-8")

    print(f"\nExperiment summary: {md_path}")
    return summary


def _render_operator_md(report: dict) -> str:
    op_name = report["op_name"]
    score = report["score"]
    milestones = report["milestones"]

    lines = [
        f"# Experiment Report: {op_name}",
        "",
        f"Generated: {report['generated_at']}",
        f"Score: **{score}/100**",
        "",
        "## Milestones",
        "",
        "| Milestone | Status |",
        "|-----------|--------|",
    ]
    for milestone, passed in milestones.items():
        lines.append(f"| {milestone} | {'PASS' if passed else 'FAIL'} |")

    precision = report.get("precision")
    if precision and precision.get("worst_cos_sim") is not None:
        lines += [
            "",
            "## Precision",
            f"- Worst cos_sim: {precision['worst_cos_sim']:.6f}",
            f"- Avg cos_sim: {precision['avg_cos_sim']:.6f}",
            f"- Test cases: {precision['test_count']}",
        ]

    performance = report.get("performance")
    if performance and performance.get("avg_ratio") is not None:
        lines += [
            "",
            "## Performance",
            f"- Avg ratio: {performance['avg_ratio']:.3f}x",
            f"- Best: {performance['best_ratio']:.3f}x, Worst: {performance['worst_ratio']:.3f}x",
            f"- Test cases: {performance['test_count']}",
        ]

    test_results = report.get("test_results", [])
    if test_results:
        lines += [
            "",
            "## Test Details",
            "",
            "| Shape | Dtype | Cycles (orig) | Cycles (gen) | Ratio | cos_sim | Verdict |",
            "|-------|-------|---------------|--------------|-------|---------|---------|",
        ]
        for result in test_results:
            perf = result.get("performance", {})
            prec = result.get("precision", {})
            generated_vs_golden = prec.get("generated_vs_golden", {})
            lines.append(
                f"| {result.get('shape', '')} | {result.get('dtype', '')} | "
                f"{perf.get('original_cycles', '?')} | {perf.get('generated_cycles', '?')} | "
                f"{perf.get('ratio', '?')} | {generated_vs_golden.get('cos_sim', '?')} | "
                f"{prec.get('verdict', '?')} |"
            )

    trace = report.get("trace")
    if trace and trace.get("stages"):
        lines += ["", "## Input Trace Analysis", ""]
        lines += [
            "| Stage | Coverage | Required Gaps | Advisories |",
            "|-------|----------|---------------|------------|",
        ]
        for stage, info in trace["stages"].items():
            gap_names = ", ".join(info.get("required_gaps", [])) or "-"
            advisory_count = len(info.get("advisories", []))
            lines.append(
                f"| {stage} | {info['coverage_pct']}% | {gap_names} | {advisory_count} |"
            )

        for stage, info in trace["stages"].items():
            paths = info.get("relevant_paths", [])
            if paths:
                lines += ["", f"### {stage} — relevant reads ({len(paths)})"]
                for path in paths:
                    lines.append(f"- `{path}`")

    lines.append("")
    return "\n".join(lines)


def _render_summary_md(summary: dict, op_results: list[dict], experiment: Experiment) -> str:
    lines = [
        f"# Experiment: {summary['experiment_id']}",
        "",
        f"Generated: {summary['generated_at']}",
        "",
        "## Overview",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Operators | {summary['operator_count']} |",
        f"| Avg Score | {summary['avg_score']}/100 |",
        (
            "| Experiment Passed | "
            f"{'YES' if summary['experiment_passed'] else 'NO'} "
            f"(threshold: {experiment.thresholds['experiment_pass']}) |"
        ),
        "",
        "## Operator Scores",
        "",
        "| Operator | Score | M0 | M1 | M2 | M3 | M4 | M5 | M6 | Trace Gaps |",
        "|----------|-------|----|----|----|----|----|----|----|------------|",
    ]

    for result in op_results:
        score_result = result["score_result"]
        milestones = score_result["milestones"]
        cells = [result["op_name"], str(score_result["score"])]
        for milestone in [
            "M0_spec",
            "M1_design",
            "M2_code",
            "M3_compile",
            "M4_precision",
            "M5_perf_ok",
            "M6_perf_good",
        ]:
            cells.append("Y" if milestones.get(milestone, False) else "-")
        trace = result.get("trace") or result.get("score_result", {}).get("trace")
        gap_count = trace.get("total_required_gaps", "-") if trace else "-"
        cells.append(str(gap_count))
        lines.append("| " + " | ".join(cells) + " |")

    operator_count = summary["operator_count"]
    lines += ["", "## Funnel Analysis", ""]
    for milestone, count in summary["funnel"].items():
        bar_len = int(count / max(operator_count, 1) * 20)
        bar = "#" * bar_len + "." * (20 - bar_len)
        pct = count / operator_count * 100 if operator_count else 0
        lines.append(f"  {milestone:15s} [{bar}] {count}/{operator_count} ({pct:.0f}%)")

    lines.append("")
    return "\n".join(lines)
