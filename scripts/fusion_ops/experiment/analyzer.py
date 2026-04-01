"""Deep post-mortem analysis for experiment runs.

Five-layer architecture:
  Layer 1 — Data structures (CausalLink, ROOT_CAUSE_CATEGORIES)
  Layer 2 — Single-operator analysis (analyze_operator)
  Layer 3 — Cross-operator analysis (_analyze_cross_operator)
  Layer 4 — Top-level entry (analyze_experiment)
  Layer 5 — Report rendering (render_analysis_md)
"""

from __future__ import annotations

import traceback
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from scripts.fusion_ops.config import cfg

PROJECT_ROOT = cfg.project_root
OUTPUT_DIR = cfg.output_dir
WORKSPACE = cfg.workspace_root

REPOS = {
    "ops-math": WORKSPACE / "ops-math",
    "ops-nn": WORKSPACE / "ops-nn",
    "ops-cv": WORKSPACE / "ops-cv",
    "ops-transformer": WORKSPACE / "ops-transformer",
}

# ── Layer 1: Data structures ───────────────────────────────────────

from scripts.fusion_ops.common.analysis_models import (  # noqa: E402
    CausalLink,
    ROOT_CAUSE_CATEGORIES,
    ROOT_CAUSE_PRIORITY as _ROOT_CAUSE_PRIORITY,
)

# Mapping: trace gap name → gate check that would catch it
_GAP_TO_GATE_MAP = {
    "coding conventions": "post_implement:L4-vs-Design",
    "host API reference": "post_implement:L3-Host",
    "regbase API reference": "post_implement:L3-Kernel",
    "op structure guide": "post_implement:L4-vs-Design",
    "spec.json": "post_implement:L4-vs-Spec",
    "design.md": "post_implement:L4-vs-Design",
}

AI_STAGES = ("spec", "design", "implement", "compile_fix")


# ── Layer 2: Single-operator analysis ──────────────────────────────


def _build_timeline(gen_result: dict) -> list[dict]:
    """Reconstruct timeline from gen_result steps."""
    timeline = []
    cumulative = 0.0
    for i, step in enumerate(gen_result.get("steps", [])):
        duration = step.get("duration", 0.0)
        entry = {
            "index": i,
            "stage": step.get("stage", "?"),
            "attempt": 1,
            "success": step.get("success", False),
            "duration": round(duration, 2),
            "start_offset": round(cumulative, 2),
            "errors": step.get("errors", []),
        }
        cumulative += duration

        # Detect retries: count earlier steps with same stage name
        same_stage = [t for t in timeline if t["stage"] == entry["stage"]]
        entry["attempt"] = len(same_stage) + 1

        timeline.append(entry)
    return timeline


def _analyze_trace(gen_result: dict, op, experiment) -> dict | None:
    """Run input trace gap analysis.

    Prefers existing trace in gen_result; falls back to re-parsing logs.
    """
    if experiment.backend != "glm":
        return None

    # Try existing trace summary
    existing_trace = gen_result.get("trace")
    if existing_trace and existing_trace.get("stages"):
        return existing_trace

    # Fallback: re-parse log files from steps
    try:
        from scripts.fusion_ops.generate.input_tracer import (
            parse_log_file, run_gap_analysis, summarize_trace,
        )
    except ImportError:
        return None

    stage_reports = {}
    for step in gen_result.get("steps", []):
        stage = step.get("stage", "")
        log_file = step.get("log_file", "")
        if stage in AI_STAGES and log_file and Path(log_file).exists():
            calls = parse_log_file(log_file)
            report = run_gap_analysis(
                calls, stage, experiment.target_soc, experiment.backend,
            )
            stage_reports[stage] = report

    if stage_reports:
        return summarize_trace(stage_reports)
    return None


def _run_gate_analysis(op, experiment) -> dict:
    """Run gate checks and capture detailed results.

    Gracefully degrades if operator directory was restored by isolation.
    """
    gates = {}

    # post_spec
    try:
        from scripts.fusion_ops.gate.check import gate_post_spec
        passed, output = gate_post_spec(op.op_name)
        gates["post_spec"] = {"passed": passed, "output": output}
    except Exception as e:
        gates["post_spec"] = {"passed": None, "output": f"Error: {e}"}

    # post_design
    try:
        from scripts.fusion_ops.gate.check import gate_post_design
        passed, output = gate_post_design(op.op_name)
        gates["post_design"] = {"passed": passed, "output": output}
    except Exception as e:
        gates["post_design"] = {"passed": None, "output": f"Error: {e}"}

    # post_implement
    try:
        from scripts.fusion_ops.gate.check import gate_post_implement
        passed, output = gate_post_implement(op.op_name, op.repo, op.category)
        gates["post_implement"] = {"passed": passed, "output": output}
    except Exception as e:
        gates["post_implement"] = {"passed": None, "output": f"Error: {e}"}

    return gates


def _try_code_diff(op) -> dict | None:
    """Optional: compare original vs generated code."""
    original_dir = OUTPUT_DIR / op.op_name / "original"
    repo_path = REPOS.get(op.repo)
    if not repo_path:
        return None
    generated_dir = repo_path / op.category / op.op_name
    if not original_dir.is_dir() or not generated_dir.is_dir():
        return None

    try:
        from scripts.fusion_ops.benchmark_compare.code_diff import code_diff
        return code_diff(op.op_name, original_dir, generated_dir)
    except Exception:
        return None


def _try_build_verify(op, experiment) -> dict | None:
    """Optional: run build verification."""
    repo_path = REPOS.get(op.repo)
    if not repo_path or not repo_path.is_dir():
        return None

    try:
        from scripts.fusion_ops.gate.build_verify import verify_build
        v = verify_build(
            op_name=op.op_name,
            soc=experiment.target_soc,
            repo=str(repo_path),
            category=op.category,
        )
        return v.to_dict()
    except Exception:
        return None


def _build_causal_chain(analysis: dict) -> list[dict]:
    """Connect trace gaps → gate failures → pipeline failure."""
    chain: list[CausalLink] = []

    trace = analysis.get("trace")
    gates = analysis.get("gates", {})
    timeline = analysis.get("timeline", [])

    # 1. Link trace gaps to gate failures via mapping
    if trace and trace.get("stages"):
        for stage_name, stage_data in trace["stages"].items():
            for gap_name in stage_data.get("required_gaps", []):
                gate_target = _GAP_TO_GATE_MAP.get(gap_name)
                if gate_target:
                    gate_key = gate_target.split(":")[0]
                    gate_result = gates.get(gate_key, {})
                    if gate_result.get("passed") is False:
                        chain.append(CausalLink(
                            source=f"gap:{gap_name}",
                            target=f"gate:{gate_target}",
                            evidence=f"Doc '{gap_name}' not read → gate {gate_target} failed",
                            confidence=0.7,
                        ))

    # 2. Link gate failures to pipeline failure
    failed_stages = [t for t in timeline if not t["success"]]
    if failed_stages:
        failed_stage = failed_stages[-1]["stage"]
        for gate_name, gate_result in gates.items():
            if gate_result.get("passed") is False:
                chain.append(CausalLink(
                    source=f"gate:{gate_name}",
                    target=f"pipeline:{failed_stage}",
                    evidence=f"Gate {gate_name} failed → pipeline stuck at {failed_stage}",
                    confidence=0.8,
                ))

    # 3. Link timeline errors to pipeline failure
    for t in timeline:
        if t["errors"]:
            error_summary = t["errors"][0][:100] if t["errors"] else ""
            chain.append(CausalLink(
                source=f"error:{t['stage']}",
                target=f"pipeline:{t['stage']}",
                evidence=f"Stage {t['stage']} attempt {t['attempt']}: {error_summary}",
                confidence=0.9,
            ))

    return [asdict(link) for link in chain]


def _classify_root_cause(analysis: dict) -> str:
    """Classify root cause by priority."""
    trace = analysis.get("trace")
    gates = analysis.get("gates", {})
    timeline = analysis.get("timeline", [])

    # Check for knowledge_gap: significant trace gaps
    if trace and trace.get("total_required_gaps", 0) >= 2:
        return "knowledge_gap"

    # Check for design_code_gap: design gate passed but implement failed
    if (gates.get("post_design", {}).get("passed") is True and
            gates.get("post_implement", {}).get("passed") is False):
        impl_output = gates.get("post_implement", {}).get("output", "")
        if "L4-vs-Design" in impl_output:
            return "design_code_gap"

    # Check for structural_defect: implement gate has kernel/host issues
    impl_output = gates.get("post_implement", {}).get("output", "")
    if "L3-Kernel" in impl_output or "L3-Host" in impl_output:
        return "structural_defect"

    # Check for build_environment: build verify failures
    build = analysis.get("build_verify")
    if build and not build.get("overall_success", True):
        return "build_environment"

    # Check for cross_file_inconsistency
    if "L4-vs-Spec" in impl_output:
        return "cross_file_inconsistency"

    # Check for missing_api_doc: trace gaps specifically for API docs
    if trace and trace.get("stages"):
        for stage_data in trace["stages"].values():
            for gap in stage_data.get("required_gaps", []):
                if "api" in gap.lower() or "reference" in gap.lower():
                    return "missing_api_doc"

    # Check for prompt_deficiency: no trace gaps, no gate failures, but still failed
    failed_steps = [t for t in timeline if not t["success"]]
    if failed_steps and not trace and all(
        g.get("passed") is not False for g in gates.values()
    ):
        return "prompt_deficiency"

    return "unknown"


def _generate_recommendations(analysis: dict) -> list[str]:
    """Generate actionable recommendations based on root cause."""
    recs: list[str] = []
    category = analysis.get("root_cause_category", "unknown")

    rec_map = {
        "knowledge_gap": [
            "Ensure the agent reads all required knowledge docs before generating code",
            "Add missing docs to the expected_inputs definitions for stricter coverage checks",
        ],
        "design_code_gap": [
            "Strengthen the design-to-implementation gate to verify all design decisions are reflected in code",
            "Consider adding design.md content as context during implementation",
        ],
        "structural_defect": [
            "Review kernel/host completeness checks and ensure core AscendC patterns are present",
            "Add more reference examples for this operator pattern",
        ],
        "build_environment": [
            "Verify build toolchain and SoC configuration before running experiments",
            "Check CMakeLists.txt SUPPORT_COMPUTE_UNIT matches target SoC",
        ],
        "cross_file_inconsistency": [
            "Run cross-stage consistency checks earlier in the pipeline",
            "Ensure spec.json I/O definitions match implementation",
        ],
        "missing_api_doc": [
            "Add missing API documentation to docs/knowledge/",
            "Update api_whitelist.md with newly discovered APIs",
        ],
        "prompt_deficiency": [
            "Review and improve agent prompts for clearer instructions",
            "Add more specific examples to agent system prompts",
        ],
        "unknown": [
            "Manually inspect the operator output for specific failure patterns",
        ],
    }

    recs.extend(rec_map.get(category, rec_map["unknown"]))

    # Add trace-specific recommendations
    trace = analysis.get("trace")
    if trace and trace.get("stages"):
        for stage_name, stage_data in trace["stages"].items():
            gaps = stage_data.get("required_gaps", [])
            if gaps:
                recs.append(
                    f"Stage '{stage_name}': agent missed reading {len(gaps)} required doc(s): "
                    + ", ".join(gaps[:3])
                )

    return recs


def analyze_operator(op, experiment, gen_result: dict) -> dict:
    """Full analysis of a single operator's generation result.

    Returns a JSON-serializable dict with timeline, trace, gates,
    causal chain, root cause, and recommendations.
    """
    analysis: dict = {
        "op_name": op.op_name,
        "repo": op.repo,
        "category": op.category,
        "status": gen_result.get("status", "UNKNOWN"),
        "duration": gen_result.get("duration", 0.0),
    }

    # 1. Timeline
    analysis["timeline"] = _build_timeline(gen_result)

    # 2. Input trace
    analysis["trace"] = _analyze_trace(gen_result, op, experiment)

    # 3. Gate analysis
    analysis["gates"] = _run_gate_analysis(op, experiment)

    # 4. Optional: code diff
    analysis["code_diff"] = _try_code_diff(op)

    # 5. Optional: build verify
    analysis["build_verify"] = _try_build_verify(op, experiment)

    # 6. Causal chain
    analysis["causal_chain"] = _build_causal_chain(analysis)

    # 7. Root cause classification
    analysis["root_cause_category"] = _classify_root_cause(analysis)

    # 8. Recommendations
    analysis["recommendations"] = _generate_recommendations(analysis)

    return analysis


# ── Layer 3: Cross-operator analysis ───────────────────────────────


def _detect_systematic_patterns(
    op_analyses: list[dict],
) -> list[dict]:
    """Detect 4 types of systematic patterns across operators."""
    patterns: list[dict] = []
    n = len(op_analyses)
    if n == 0:
        return patterns
    majority = max(5, n * 0.6)

    # Pattern 1: Same doc missed by majority of operators
    doc_miss_counter: Counter = Counter()
    doc_miss_ops: dict[str, list[str]] = {}
    for a in op_analyses:
        trace = a.get("trace")
        if not trace or not trace.get("stages"):
            continue
        for stage_data in trace["stages"].values():
            for gap in stage_data.get("required_gaps", []):
                doc_miss_counter[gap] += 1
                doc_miss_ops.setdefault(gap, []).append(a["op_name"])

    for doc, count in doc_miss_counter.items():
        if count >= majority:
            patterns.append({
                "type": "doc_missed_by_majority",
                "severity": "high",
                "description": f"Document '{doc}' not read by {count}/{n} operators",
                "affected_ops": doc_miss_ops[doc],
                "evidence": f"{doc} missed {count} times",
            })

    # Pattern 2: Same gate blocks majority of operators
    gate_fail_counter: Counter = Counter()
    gate_fail_ops: dict[str, list[str]] = {}
    for a in op_analyses:
        for gate_name, gate_result in a.get("gates", {}).items():
            if gate_result.get("passed") is False:
                gate_fail_counter[gate_name] += 1
                gate_fail_ops.setdefault(gate_name, []).append(a["op_name"])

    for gate, count in gate_fail_counter.items():
        if count >= majority:
            patterns.append({
                "type": "gate_blocks_majority",
                "severity": "high",
                "description": f"Gate '{gate}' failed for {count}/{n} operators",
                "affected_ops": gate_fail_ops[gate],
                "evidence": f"{gate} blocked {count} operators",
            })

    # Pattern 3: All operators stuck at same stage
    failed_stages: Counter = Counter()
    for a in op_analyses:
        timeline = a.get("timeline", [])
        failed = [t for t in timeline if not t["success"]]
        if failed:
            failed_stages[failed[-1]["stage"]] += 1

    for stage, count in failed_stages.items():
        if count >= majority:
            patterns.append({
                "type": "all_stuck_same_stage",
                "severity": "critical",
                "description": f"{count}/{n} operators failed at stage '{stage}'",
                "affected_ops": [
                    a["op_name"] for a in op_analyses
                    if any(not t["success"] and t["stage"] == stage
                           for t in a.get("timeline", []))
                ],
                "evidence": f"Stage '{stage}' is the common bottleneck",
            })

    # Pattern 4: Same root cause affects majority
    cause_counter: Counter = Counter()
    cause_ops: dict[str, list[str]] = {}
    for a in op_analyses:
        cat = a.get("root_cause_category", "unknown")
        cause_counter[cat] += 1
        cause_ops.setdefault(cat, []).append(a["op_name"])

    for cause, count in cause_counter.items():
        if count >= majority and cause != "unknown":
            patterns.append({
                "type": "same_root_cause_majority",
                "severity": "high",
                "description": f"Root cause '{cause}' affects {count}/{n} operators",
                "affected_ops": cause_ops[cause],
                "evidence": f"{cause} is the dominant root cause",
            })

    return patterns


def _analyze_cross_operator(op_analyses: list[dict], experiment) -> dict:
    """Cross-operator aggregation and pattern detection."""
    n = len(op_analyses)

    # Knowledge gap frequency
    knowledge_gaps: Counter = Counter()
    for a in op_analyses:
        trace = a.get("trace")
        if not trace or not trace.get("stages"):
            continue
        for stage_data in trace["stages"].values():
            for gap in stage_data.get("required_gaps", []):
                knowledge_gaps[gap] += 1

    # Stage funnel: count pass/fail + attempts per stage
    stage_stats: dict[str, dict] = {}
    for stage in AI_STAGES:
        stage_stats[stage] = {"passed": 0, "failed": 0, "attempts": 0}

    for a in op_analyses:
        seen_stages: set[str] = set()
        for t in a.get("timeline", []):
            stage = t["stage"]
            if stage not in stage_stats:
                stage_stats[stage] = {"passed": 0, "failed": 0, "attempts": 0}
            stage_stats[stage]["attempts"] += 1
            if t["success"] and stage not in seen_stages:
                stage_stats[stage]["passed"] += 1
                seen_stages.add(stage)
        # Mark final failures
        for stage in AI_STAGES:
            if stage not in seen_stages:
                # Check if this stage was attempted at all
                attempted = any(
                    t["stage"] == stage for t in a.get("timeline", [])
                )
                if attempted:
                    stage_stats[stage]["failed"] += 1

    # Time breakdown by stage
    time_by_stage: dict[str, float] = {}
    for a in op_analyses:
        for t in a.get("timeline", []):
            stage = t["stage"]
            time_by_stage[stage] = time_by_stage.get(stage, 0.0) + t["duration"]

    # Root cause distribution
    root_causes: Counter = Counter()
    for a in op_analyses:
        root_causes[a.get("root_cause_category", "unknown")] += 1

    # Systematic patterns
    patterns = _detect_systematic_patterns(op_analyses)

    return {
        "operator_count": n,
        "knowledge_gap_frequency": dict(knowledge_gaps.most_common()),
        "stage_funnel": stage_stats,
        "time_breakdown": {k: round(v, 2) for k, v in time_by_stage.items()},
        "overall_root_causes": dict(root_causes.most_common()),
        "systematic_patterns": patterns,
    }


# ── Layer 4: Top-level entry ───────────────────────────────────────


def analyze_experiment(
    experiment,
    ops: list,
    gen_results: dict,
) -> dict:
    """Analyze an entire experiment.

    Args:
        experiment: Experiment manifest object
        ops: List of OpEntry objects
        gen_results: Dict of op_name → gen_result

    Returns:
        JSON-serializable analysis report dict
    """
    op_analyses = []
    for op in ops:
        gen_result = gen_results.get(op.op_name, {})
        try:
            analysis = analyze_operator(op, experiment, gen_result)
        except Exception as e:
            analysis = {
                "op_name": op.op_name,
                "error": f"Analysis failed: {e}",
                "traceback": traceback.format_exc(),
            }
        op_analyses.append(analysis)

    cross = _analyze_cross_operator(op_analyses, experiment)

    return {
        "experiment_id": experiment.experiment_id,
        "description": experiment.description,
        "backend": experiment.backend,
        "target_soc": experiment.target_soc,
        "operator_count": len(ops),
        "operators": op_analyses,
        "cross_operator": cross,
    }


# ── Layer 5: Report rendering ─────────────────────────────────────


def render_analysis_md(report: dict) -> str:
    """Render analysis report as Markdown."""
    lines: list[str] = []
    exp_id = report.get("experiment_id", "?")
    cross = report.get("cross_operator", {})

    # ── Executive Summary ──
    lines.append(f"# Experiment Analysis: {exp_id}")
    lines.append("")
    lines.append(f"**Description**: {report.get('description', '')}")
    lines.append(f"**Backend**: {report.get('backend', '?')}  |  "
                 f"**SoC**: {report.get('target_soc', '?')}  |  "
                 f"**Operators**: {report.get('operator_count', 0)}")
    lines.append("")

    # Root cause distribution table
    root_causes = cross.get("overall_root_causes", {})
    if root_causes:
        lines.append("## Root Cause Distribution")
        lines.append("")
        lines.append("| Category | Count |")
        lines.append("|----------|-------|")
        for cat, count in root_causes.items():
            lines.append(f"| {cat} | {count} |")
        lines.append("")

    # ── Stage Success Funnel ──
    funnel = cross.get("stage_funnel", {})
    if funnel:
        lines.append("## Stage Success Funnel")
        lines.append("")
        lines.append("| Stage | Passed | Failed | Attempts | Pass Rate |")
        lines.append("|-------|--------|--------|----------|-----------|")
        for stage in AI_STAGES:
            stats = funnel.get(stage, {})
            p = stats.get("passed", 0)
            f = stats.get("failed", 0)
            a = stats.get("attempts", 0)
            rate = f"{p}/{p+f}" if (p + f) > 0 else "N/A"
            lines.append(f"| {stage} | {p} | {f} | {a} | {rate} |")

        # ASCII bar chart
        lines.append("")
        lines.append("```")
        n = report.get("operator_count", 1) or 1
        for stage in AI_STAGES:
            stats = funnel.get(stage, {})
            p = stats.get("passed", 0)
            bar_len = int(p / n * 30)
            bar = "█" * bar_len + "░" * (30 - bar_len)
            lines.append(f"  {stage:12s} |{bar}| {p}/{n}")
        lines.append("```")
        lines.append("")

    # ── Systematic Patterns ──
    patterns = cross.get("systematic_patterns", [])
    if patterns:
        lines.append("## Systematic Patterns")
        lines.append("")
        lines.append("| Pattern | Severity | Affected Operators | Evidence |")
        lines.append("|---------|----------|--------------------|----------|")
        for p in patterns:
            affected = ", ".join(p.get("affected_ops", []))
            lines.append(
                f"| {p.get('type', '?')} | {p.get('severity', '?')} | "
                f"{affected} | {p.get('evidence', '')} |"
            )
        lines.append("")

    # ── Per-Operator Analysis ──
    lines.append("## Per-Operator Analysis")
    lines.append("")
    for op_a in report.get("operators", []):
        op_name = op_a.get("op_name", "?")
        status = op_a.get("status", "?")
        lines.append(f"### {op_name} — {status}")
        lines.append("")

        if "error" in op_a:
            lines.append(f"**Analysis error**: {op_a['error']}")
            lines.append("")
            continue

        # Timeline table
        timeline = op_a.get("timeline", [])
        if timeline:
            lines.append("**Timeline**:")
            lines.append("")
            lines.append("| # | Stage | Attempt | Success | Duration (s) | Errors |")
            lines.append("|---|-------|---------|---------|--------------|--------|")
            for t in timeline:
                err_count = len(t.get("errors", []))
                err_str = f"{err_count} error(s)" if err_count else "-"
                succ = "✓" if t["success"] else "✗"
                lines.append(
                    f"| {t['index']} | {t['stage']} | {t['attempt']} | "
                    f"{succ} | {t['duration']} | {err_str} |"
                )
            lines.append("")

        # Trace gaps
        trace = op_a.get("trace")
        if trace and trace.get("stages"):
            lines.append("**Input Trace Gaps**:")
            lines.append("")
            for stage_name, stage_data in trace["stages"].items():
                cov = stage_data.get("coverage_pct", 0)
                gaps = stage_data.get("required_gaps", [])
                lines.append(f"- **{stage_name}** (coverage: {cov}%)")
                if gaps:
                    for g in gaps:
                        lines.append(f"  - ❌ {g}")
            lines.append("")

        # Gate results
        gates = op_a.get("gates", {})
        if gates:
            lines.append("**Gate Results**:")
            lines.append("")
            for gate_name, gate_result in gates.items():
                passed = gate_result.get("passed")
                icon = "✓" if passed else ("✗" if passed is False else "?")
                lines.append(f"- {icon} **{gate_name}**")
            lines.append("")

        # Causal chain
        chain = op_a.get("causal_chain", [])
        if chain:
            lines.append("**Causal Chain**:")
            lines.append("")
            for link in chain:
                lines.append(
                    f"- {link['source']} → {link['target']}  "
                    f"*(confidence: {link['confidence']})*"
                )
                lines.append(f"  {link['evidence']}")
            lines.append("")

        # Root cause + recommendations
        rc = op_a.get("root_cause_category", "unknown")
        lines.append(f"**Root Cause**: `{rc}`")
        lines.append("")

        recs = op_a.get("recommendations", [])
        if recs:
            lines.append("**Recommendations**:")
            lines.append("")
            for r in recs:
                lines.append(f"- {r}")
            lines.append("")

        lines.append("---")
        lines.append("")

    # ── Knowledge Gap Frequency ──
    kgf = cross.get("knowledge_gap_frequency", {})
    if kgf:
        lines.append("## Knowledge Gap Frequency")
        lines.append("")
        lines.append("| Document | Times Missed |")
        lines.append("|----------|-------------|")
        for doc, count in sorted(kgf.items(), key=lambda x: -x[1]):
            lines.append(f"| {doc} | {count} |")
        lines.append("")

    # ── Time Breakdown ──
    time_breakdown = cross.get("time_breakdown", {})
    if time_breakdown:
        lines.append("## Time Breakdown by Stage")
        lines.append("")
        lines.append("| Stage | Total Time (s) |")
        lines.append("|-------|---------------|")
        for stage, total in sorted(time_breakdown.items(), key=lambda x: -x[1]):
            lines.append(f"| {stage} | {total} |")
        lines.append("")

    # ── Top Recommendations ──
    all_recs: Counter = Counter()
    for op_a in report.get("operators", []):
        for r in op_a.get("recommendations", []):
            all_recs[r] += 1

    if all_recs:
        lines.append("## Top Recommendations")
        lines.append("")
        for rec, count in all_recs.most_common(10):
            freq = f" (×{count})" if count > 1 else ""
            lines.append(f"1. {rec}{freq}")
        lines.append("")

    return "\n".join(lines)
