#!/usr/bin/env python3
"""Module 5: Report generation — JSON + Markdown comparison reports."""

import json
from datetime import datetime
from pathlib import Path


def generate_comparison_report(
    op_name: str,
    code_diff_result: dict,
    perf_results: list[dict] | None,
    precision_results: list[dict] | None,
    output_dir: Path,
    build_result: dict | None = None,
    pre_test_result: dict | None = None,
    gate_results: list[dict] | None = None,
) -> dict:
    """Generate combined comparison report. Writes JSON + Markdown."""
    report = {
        "op_name": op_name,
        "generated_at": datetime.now().isoformat(),
        "code_diff": code_diff_result,
        "build": build_result,
        "build_verify": build_result.get("build_verify") if build_result else None,
        "pre_test": pre_test_result,
        "gates": gate_results or [],
        "performance": perf_results,
        "precision": precision_results,
        "grades": _compute_grades(code_diff_result, perf_results, precision_results,
                                   build_result),
        "improvement_suggestions": _generate_suggestions(
            code_diff_result, perf_results, precision_results
        ),
    }

    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / "comparison_report.json"
    with open(json_path, "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    md_path = output_dir / "comparison_report.md"
    md_path.write_text(_render_markdown(report))

    return report


def _compute_grades(code_diff: dict, perf: list | None, precision: list | None,
                    build: dict | None = None) -> dict:
    grades = {}

    fc = code_diff.get("file_completeness", {})
    orig_count = fc.get("original_count", 0)
    missing = len(fc.get("missing_in_generated", []))
    if orig_count == 0:
        grades["code"] = "N/A"
    else:
        pct = (orig_count - missing) / orig_count
        if pct >= 1.0:
            grades["code"] = "A"
        elif pct >= 0.8:
            grades["code"] = "B"
        elif pct >= 0.6:
            grades["code"] = "C"
        else:
            grades["code"] = "D"

    if build is not None:
        bv = build.get("build_verify", {})
        if build.get("status") == "OK" and bv.get("overall_success", True):
            grades["build"] = "PASS"
        else:
            grades["build"] = "FAIL"
    else:
        grades["build"] = "N/A"

    if perf:
        ratios = [r.get("ratio") for r in perf if r.get("ratio") is not None]
        if ratios:
            avg = sum(ratios) / len(ratios)
            if avg < 1.05: grades["performance"] = "A"
            elif avg < 1.20: grades["performance"] = "B"
            elif avg < 1.50: grades["performance"] = "C"
            else: grades["performance"] = "D"
        else:
            grades["performance"] = "N/A"
    else:
        grades["performance"] = "N/A"

    if precision:
        cos_sims = []
        for r in precision:
            gvg = r.get("generated_vs_golden", {})
            if "cos_sim" in gvg:
                cos_sims.append(gvg["cos_sim"])
        if cos_sims:
            worst = min(cos_sims)
            if worst >= 0.9999: grades["precision"] = "A"
            elif worst >= 0.999: grades["precision"] = "B"
            elif worst >= 0.99: grades["precision"] = "C"
            else: grades["precision"] = "D"
        else:
            grades["precision"] = "N/A"
    else:
        grades["precision"] = "N/A"

    return grades


def _generate_suggestions(code_diff: dict, perf: list | None, precision: list | None) -> list[str]:
    suggestions = []

    fc = code_diff.get("file_completeness", {})
    missing = fc.get("missing_in_generated", [])
    if missing:
        tiling_missing = [f for f in missing if "tiling" in f.lower() or "arch35" in f.lower()]
        kernel_missing = [f for f in missing if "kernel" in f.lower() or "regbase" in f.lower()]
        if tiling_missing:
            suggestions.append(
                f"Missing tiling strategies: {tiling_missing}. "
                "Consider adding multi-tiling knowledge to designer/implementer prompts."
            )
        if kernel_missing:
            suggestions.append(
                f"Missing kernel files: {kernel_missing}. "
                "Check if implementer is generating all required kernel variants."
            )

    metrics = code_diff.get("metrics", {})
    orig_apis = set(metrics.get("original", {}).get("unique_apis", []))
    gen_apis = set(metrics.get("generated", {}).get("unique_apis", []))
    missing_apis = orig_apis - gen_apis
    if missing_apis:
        suggestions.append(
            f"AI version does not use these APIs from original: {sorted(missing_apis)}. "
            "May indicate suboptimal implementation approach."
        )

    if perf:
        ratios = [r["ratio"] for r in perf if r.get("ratio")]
        if ratios and max(ratios) > 1.5:
            suggestions.append(
                f"Worst-case performance ratio is {max(ratios):.2f}x slower. "
                "Investigate pipeline utilization gaps — likely vector/MTE underutilization."
            )

    return suggestions


def _render_markdown(report: dict) -> str:
    op = report["op_name"]
    grades = report["grades"]
    suggestions = report["improvement_suggestions"]

    lines = [
        f"# Benchmark Comparison: {op}",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "## Grades",
        "",
        "| Dimension | Grade |",
        "|-----------|-------|",
    ]
    for dim, grade in grades.items():
        lines.append(f"| {dim} | {grade} |")

    fc = report.get("code_diff", {}).get("file_completeness", {})
    lines += [
        "",
        "## Code Structure",
        "",
        f"- Original files: {fc.get('original_count', '?')}",
        f"- Generated files: {fc.get('generated_count', '?')}",
        f"- Missing: {fc.get('missing_in_generated', [])}",
        f"- Extra: {fc.get('extra_in_generated', [])}",
    ]

    build = report.get("build")
    if build is not None:
        lines += [
            "",
            "## Build",
            "",
            f"- Status: **{build.get('status', '?')}**",
        ]
        build_info = build.get("build", {})
        if build_info.get("error"):
            lines.append(f"- Error: {build_info['error']}")
        install_info = build.get("install", {})
        if install_info.get("vendor_path"):
            lines.append(f"- Installed to: {install_info['vendor_path']}")
        if install_info.get("kernel_count"):
            lines.append(f"- Kernel objects: {install_info['kernel_count']}")

    # Build verification details (post_compile gate)
    bv = report.get("build_verify")
    if bv and isinstance(bv, dict) and "log_errors" in bv:
        status = "PASS" if bv.get("overall_success") else "FAIL"
        lines += ["", f"### Build Verification [{status}]", ""]
        lines.append(f"- Kernel compiled: {bv.get('kernel_compiled', '?')}")
        lines.append(f"- Package exists: {bv.get('package_exists', '?')}")
        if bv.get("expected_binaries"):
            lines.append(f"- Expected binaries: {len(bv['expected_binaries'])}")
            lines.append(f"- Missing binaries: {bv.get('missing_binaries', [])}")
        if bv.get("log_errors"):
            lines.append(f"- Log errors: {bv['log_errors'][:5]}")
        if bv.get("opc_failures"):
            lines.append(f"- OPC failures: {bv['opc_failures'][:5]}")

    # Pre-test check details (pre_test gate) — legacy format
    pre_test = report.get("pre_test")
    if pre_test and isinstance(pre_test, dict) and "checks" in pre_test:
        status = "PASS" if pre_test.get("passed") else "FAIL"
        lines += ["", f"### Pre-Test Check [{status}]", ""]
        for check_id in sorted(pre_test.get("checks", {}).keys()):
            passed = pre_test["checks"][check_id]
            msg = pre_test.get("messages", {}).get(check_id, "")
            icon = "PASS" if passed else "FAIL"
            lines.append(f"- [{icon}] {check_id}: {msg}")

    # Gate Checks (unified gate results)
    gate_results = report.get("gates")
    if gate_results:
        lines += ["", "## Gate Checks", ""]
        lines += [
            "| Gate | Status | Details |",
            "|------|--------|---------|",
        ]
        for gr in gate_results:
            gate_name = gr.get("gate", "?")
            passed = gr.get("passed", False)
            status_str = "PASSED" if passed else "FAILED"
            # Extract summary from first line of output
            output_text = gr.get("output", "")
            first_line = output_text.split("\n")[0] if output_text else ""
            # Remove the [GATE ...] prefix for the table
            summary = first_line.split(" — ")[-1] if " — " in first_line else first_line
            lines.append(f"| {gate_name} | {status_str} | {summary} |")

        # Show details for failed gates
        failed_gates = [gr for gr in gate_results if not gr.get("passed", False)]
        for gr in failed_gates:
            gate_name = gr.get("gate", "?")
            output_text = gr.get("output", "")
            detail_lines = output_text.split("\n")
            lines += [f"", f"### {gate_name} Details", ""]
            for dl in detail_lines:
                dl = dl.strip()
                if dl and not dl.startswith("[GATE"):
                    icon = "PASS" if "\u2713" in dl else "FAIL" if "\u2717" in dl else "-"
                    # Clean up the unicode for markdown
                    clean = dl.replace("\u2713", "PASS").replace("\u2717", "FAIL")
                    lines.append(f"- {clean}")

    perf = report.get("performance")
    if perf:
        lines += [
            "", "## Performance", "",
            "| Shape | Dtype | Original Cycles | Generated Cycles | Ratio | Verdict |",
            "|-------|-------|----------------|-----------------|-------|---------|",
        ]
        for r in perf:
            lines.append(
                f"| {r.get('shape','')} | {r.get('dtype','')} | "
                f"{r.get('original_cycles','?')} | {r.get('generated_cycles','?')} | "
                f"{r.get('ratio','?')} | {r.get('verdict','?')} |"
            )

    prec = report.get("precision")
    if prec:
        lines += [
            "", "## Precision", "",
            "| Test | Gen vs Golden cos_sim | Verdict |",
            "|------|----------------------|---------|",
        ]
        for r in prec:
            gvg = r.get("generated_vs_golden", {})
            lines.append(
                f"| {r.get('shape','')} {r.get('dtype','')} | "
                f"{gvg.get('cos_sim','?')} | {r.get('verdict','?')} |"
            )

    if suggestions:
        lines += ["", "## Improvement Suggestions", ""]
        for i, s in enumerate(suggestions, 1):
            lines.append(f"{i}. {s}")

    lines.append("")
    return "\n".join(lines)


def generate_summary(run_dir: Path):
    """Generate cross-operator summary for an entire benchmark run."""
    operators_dir = run_dir / "operators"
    if not operators_dir.is_dir():
        print(f"No operators/ directory in {run_dir}")
        return

    all_reports = []
    for op_dir in sorted(operators_dir.iterdir()):
        report_file = op_dir / "comparison_report.json"
        if report_file.exists():
            with open(report_file) as f:
                all_reports.append(json.load(f))

    if not all_reports:
        print("No comparison reports found")
        return

    lines = [
        "# Benchmark Comparison Summary",
        "",
        f"Run: {run_dir.name}",
        f"Operators: {len(all_reports)}",
        "",
        "| Operator | Code | Performance | Precision |",
        "|----------|------|-------------|-----------|",
    ]
    for r in all_reports:
        g = r.get("grades", {})
        lines.append(
            f"| {r['op_name']} | {g.get('code','?')} | "
            f"{g.get('performance','?')} | {g.get('precision','?')} |"
        )

    summary_path = run_dir / "comparison_summary.md"
    summary_path.write_text("\n".join(lines) + "\n")
    print(f"Summary written to {summary_path}")
