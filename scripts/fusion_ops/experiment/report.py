"""Report generation: per-operator + experiment-level aggregation."""

import json
from datetime import datetime
from pathlib import Path

from .manifest import Experiment
from scripts.fusion_ops.config import cfg

PROJECT_ROOT = cfg.project_root
OUTPUT_DIR = cfg.output_dir


def write_operator_report(op_result: dict, output_dir: Path):
    """Write per-operator experiment report (JSON + Markdown)."""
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
    with open(json_path, "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    md_path = output_dir / "experiment_report.md"
    md_path.write_text(_render_operator_md(report))

    return report


def write_experiment_summary(
    experiment: Experiment,
    op_results: list[dict],
):
    """Write experiment-level aggregation report."""
    exp_dir = OUTPUT_DIR / "experiments" / experiment.experiment_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    scores = [r["score_result"]["score"] for r in op_results]
    avg_score = sum(scores) / len(scores) if scores else 0

    # Funnel: count how many ops pass each milestone
    milestone_names = ["M0_spec", "M1_design", "M2_code", "M3_compile",
                       "M4_precision", "M5_perf_ok", "M6_perf_good"]
    funnel = {}
    for m in milestone_names:
        count = sum(
            1 for r in op_results
            if r["score_result"]["milestones"].get(m, False)
        )
        funnel[m] = count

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
    with open(json_path, "w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    md_path = exp_dir / "experiment_summary.md"
    md_path.write_text(_render_summary_md(summary, op_results, experiment))

    print(f"\nExperiment summary: {md_path}")
    return summary


def _render_operator_md(report: dict) -> str:
    op = report["op_name"]
    score = report["score"]
    ms = report["milestones"]

    lines = [
        f"# Experiment Report: {op}",
        "",
        f"Generated: {report['generated_at']}",
        f"Score: **{score}/100**",
        "",
        "## Milestones",
        "",
        "| Milestone | Status |",
        "|-----------|--------|",
    ]
    for m, passed in ms.items():
        icon = "PASS" if passed else "FAIL"
        lines.append(f"| {m} | {icon} |")

    prec = report.get("precision")
    if prec and prec.get("worst_cos_sim") is not None:
        lines += [
            "",
            "## Precision",
            f"- Worst cos_sim: {prec['worst_cos_sim']:.6f}",
            f"- Avg cos_sim: {prec['avg_cos_sim']:.6f}",
            f"- Test cases: {prec['test_count']}",
        ]

    perf = report.get("performance")
    if perf and perf.get("avg_ratio") is not None:
        lines += [
            "",
            "## Performance",
            f"- Avg ratio: {perf['avg_ratio']:.3f}x",
            f"- Best: {perf['best_ratio']:.3f}x, Worst: {perf['worst_ratio']:.3f}x",
            f"- Test cases: {perf['test_count']}",
        ]

    tests = report.get("test_results", [])
    if tests:
        lines += [
            "",
            "## Test Details",
            "",
            "| Shape | Dtype | Cycles (orig) | Cycles (gen) | Ratio | cos_sim | Verdict |",
            "|-------|-------|---------------|--------------|-------|---------|---------|",
        ]
        for t in tests:
            p = t.get("performance", {})
            pr = t.get("precision", {})
            gvg = pr.get("generated_vs_golden", {})
            lines.append(
                f"| {t.get('shape','')} | {t.get('dtype','')} | "
                f"{p.get('original_cycles','?')} | {p.get('generated_cycles','?')} | "
                f"{p.get('ratio','?')} | {gvg.get('cos_sim','?')} | {pr.get('verdict','?')} |"
            )

    # --- Input Trace Analysis ---
    trace = report.get("trace")
    if trace and trace.get("stages"):
        lines += ["", "## Input Trace Analysis", ""]
        lines += [
            "| Stage | Coverage | Required Gaps | Advisories |",
            "|-------|----------|---------------|------------|",
        ]
        for stage, info in trace["stages"].items():
            gap_names = ", ".join(info.get("required_gaps", [])) or "-"
            adv_count = len(info.get("advisories", []))
            lines.append(
                f"| {stage} | {info['coverage_pct']}% | {gap_names} | {adv_count} |"
            )

        for stage, info in trace["stages"].items():
            paths = info.get("relevant_paths", [])
            if paths:
                lines += [f"", f"### {stage} — relevant reads ({len(paths)})"]
                for p in paths:
                    lines.append(f"- `{p}`")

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
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Operators | {summary['operator_count']} |",
        f"| Avg Score | {summary['avg_score']}/100 |",
        f"| Experiment Passed | {'YES' if summary['experiment_passed'] else 'NO'} (threshold: {experiment.thresholds['experiment_pass']}) |",
        "",
        "## Operator Scores",
        "",
        "| Operator | Score | M0 | M1 | M2 | M3 | M4 | M5 | M6 | Trace Gaps |",
        "|----------|-------|----|----|----|----|----|----|----|------------|",
    ]

    for r in op_results:
        sr = r["score_result"]
        ms = sr["milestones"]
        cells = [
            r["op_name"],
            str(sr["score"]),
        ]
        for m in ["M0_spec", "M1_design", "M2_code", "M3_compile",
                   "M4_precision", "M5_perf_ok", "M6_perf_good"]:
            cells.append("Y" if ms.get(m, False) else "-")
        trace = r.get("trace") or r.get("score_result", {}).get("trace")
        gap_count = trace.get("total_required_gaps", "-") if trace else "-"
        cells.append(str(gap_count))
        lines.append("| " + " | ".join(cells) + " |")

    # Funnel
    n = summary["operator_count"]
    lines += ["", "## Funnel Analysis", ""]
    for m, count in summary["funnel"].items():
        bar_len = int(count / max(n, 1) * 20)
        bar = "#" * bar_len + "." * (20 - bar_len)
        pct = count / n * 100 if n else 0
        lines.append(f"  {m:15s} [{bar}] {count}/{n} ({pct:.0f}%)")

    lines.append("")
    return "\n".join(lines)
