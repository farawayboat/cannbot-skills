"""Report generator for operator development log analysis.

Produces JSON and Markdown reports from extracted analysis data.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Actionable items builder
# ---------------------------------------------------------------------------

def _build_actionable_items(
    problems: list[dict],
    knowledge: list[dict],
) -> list[dict]:
    """Build actionable items from problems and knowledge issues.

    Rules:
    - knowledge_issue_type `doc_missing_or_outdated` with actionable=True → type="knowledge_fix"
    - knowledge_issue_type `doc_conflict_between_sources` with actionable=True → type="knowledge_fix"
    - knowledge_issue_type `agent_misread_doc` → type="agent_prompt_fix" (NOT knowledge_fix)
    - CONSTRAINT: agent_misread_doc must NOT produce type="knowledge_fix"

    Returns:
        List of actionable item dicts sorted by priority (P1 first).
    """
    items: list[dict] = []

    # Priority map
    _SEVERITY_TO_PRIORITY = {
        "blocking": "P1",
        "error": "P2",
        "warning": "P3",
        "unknown": "P3",
    }

    for ki in knowledge:
        issue_type = ki.get("issue_type", "")
        actionable = ki.get("actionable", False)

        if issue_type == "agent_misread_doc":
            # Always agent_prompt_fix, never knowledge_fix
            items.append({
                "type": "agent_prompt_fix",
                "priority": _SEVERITY_TO_PRIORITY.get(
                    ki.get("severity", "unknown"), "P3"
                ),
                "knowledge_issue_type": issue_type,
                "description": (
                    f"Agent misread documentation: {ki.get('description', '')}"
                ),
                "target_file": ki.get("doc_path", ""),
                "evidence": ki.get("evidence", ""),
                "verified": False,
            })
        elif actionable and issue_type in (
            "doc_missing_or_outdated",
            "doc_conflict_between_sources",
        ):
            items.append({
                "type": "knowledge_fix",
                "priority": _SEVERITY_TO_PRIORITY.get(
                    ki.get("severity", "unknown"), "P2"
                ),
                "knowledge_issue_type": issue_type,
                "description": (
                    f"Knowledge issue ({issue_type}): {ki.get('description', '')}"
                ),
                "target_file": ki.get("doc_path", ""),
                "evidence": ki.get("evidence", ""),
                "verified": False,
            })

    # Sort: P1 first, then P2, then P3
    _PRIORITY_ORDER = {"P1": 0, "P2": 1, "P3": 2}
    items.sort(key=lambda x: _PRIORITY_ORDER.get(x.get("priority", "P3"), 2))

    return items


# ---------------------------------------------------------------------------
# Markdown renderer
# ---------------------------------------------------------------------------

def _icon_for_issue_type(issue_type: str) -> str:
    """Return a text icon for the given knowledge issue type."""
    if issue_type == "doc_missing_or_outdated":
        return "!!"
    if issue_type == "agent_misread_doc":
        return "~"
    if issue_type == "doc_conflict_between_sources":
        return "!!"
    return "?"


def _render_markdown(report: dict) -> str:
    """Render a report dict to Markdown string with 5 sections."""
    op_name = report.get("op_name", "unknown")
    analysis_time = report.get("analysis_time", "")
    lines: list[str] = []

    lines.append(f"# Log Analysis Report: {op_name}")
    lines.append(f"")
    lines.append(f"**Analysis time**: {analysis_time}")
    lines.append(f"**LLM enhanced**: {report.get('llm_enhanced', False)}")
    data_sources = report.get("data_sources", [])
    lines.append(f"**Data sources**: {', '.join(data_sources) if data_sources else 'none'}")
    lines.append(f"")

    # --- Section 1: Problems and Solutions ---
    lines.append("## Problems and Solutions")
    lines.append("")
    problems = report.get("problems_and_solutions", [])
    if not problems:
        lines.append("_No problems found._")
    else:
        for i, p in enumerate(problems, start=1):
            severity = p.get("severity", "unknown")
            source = p.get("source_agent", p.get("origin", ""))
            ptype = p.get("type", "")
            problem_text = p.get("problem", "")
            fix = p.get("suggested_action", "")
            status = p.get("resolution_status", "UNRESOLVED")
            lines.append(
                f"{i}. **[{severity.upper()}]** {problem_text}"
            )
            if source or ptype:
                meta_parts = []
                if source:
                    meta_parts.append(f"source: {source}")
                if ptype:
                    meta_parts.append(f"type: {ptype}")
                lines.append(f"   - _{'  |  '.join(meta_parts)}_")
            if fix:
                lines.append(f"   - Fix: {fix}")
            lines.append(f"   - Status: **{status}**")
            lines.append("")

    # --- Section 2: Knowledge Issues ---
    lines.append("## Knowledge Issues")
    lines.append("")
    knowledge = report.get("knowledge_issues", [])
    if not knowledge:
        lines.append("_No knowledge issues found._")
    else:
        for ki in knowledge:
            issue_type = ki.get("issue_type", "")
            icon = _icon_for_issue_type(issue_type)
            desc = ki.get("description", "")
            doc_path = ki.get("doc_path", "")
            section = ki.get("section_hint", "")
            confidence = ki.get("confidence", 0.0)
            note = ki.get("note", "")
            source = ki.get("source_agent", "")
            lines.append(f"- {icon} **{issue_type}**: {desc}")
            if doc_path:
                ref = doc_path
                if section:
                    ref += f" {section}"
                lines.append(f"  - Doc: `{ref}`")
            if note:
                lines.append(f"  - Note: {note}")
            lines.append(f"  - Confidence: {confidence:.0%}  |  Source: {source}")
    lines.append("")

    # --- Section 3: Failure Summaries ---
    lines.append("## Failure Summaries")
    lines.append("")
    failures = report.get("failure_summaries", [])
    if not failures:
        lines.append("_No blocking failures found._")
    else:
        for f in failures:
            resolved = f.get("resolved", False)
            status_label = "RESOLVED" if resolved else "UNRESOLVED"
            symptom = f.get("symptom", "")
            fix = f.get("suggested_fix", "")
            resolution_source = f.get("resolution_source", "")
            root_cause = f.get("root_cause_category", "")
            lines.append(f"- **[{status_label}]** {symptom}")
            if fix:
                lines.append(f"  - Fix: {fix}")
            if root_cause:
                lines.append(f"  - Root cause: {root_cause}")
            if resolution_source and resolution_source != "unresolved":
                lines.append(f"  - Resolved via: {resolution_source}")
    lines.append("")

    # --- Section 4: Process Efficiency ---
    lines.append("## Process Efficiency")
    lines.append("")
    eff = report.get("process_efficiency", {})
    if not eff:
        lines.append("_No process efficiency data available._")
    else:
        issue_stats = eff.get("issue_stats", {})
        lines.append("**Issue Statistics**")
        lines.append("")
        lines.append(f"| Severity | Count |")
        lines.append(f"|----------|-------|")
        for sev in ("blocking", "error", "warning", "total"):
            count = issue_stats.get(sev, 0)
            lines.append(f"| {sev.capitalize()} | {count} |")
        lines.append("")

        validation_fixes = eff.get("validation_fixes", 0)
        lines.append(f"**Validation fixes**: {validation_fixes}")
        lines.append("")

        completeness = eff.get("pipeline_completeness", {})
        if completeness:
            lines.append("**Pipeline Completeness**")
            lines.append("")
            for artifact, present in completeness.items():
                mark = "yes" if present else "no"
                lines.append(f"- {artifact}: {mark}")
        lines.append("")

        reviews = eff.get("review_snapshots_present", {})
        if reviews:
            lines.append("**Review Snapshots Present**")
            lines.append("")
            for review_name, present in reviews.items():
                mark = "yes" if present else "no"
                lines.append(f"- {review_name}: {mark}")
    lines.append("")

    # --- Section 5: Actionable Items ---
    lines.append("## Actionable Items")
    lines.append("")
    actionable = report.get("actionable_items", [])
    if not actionable:
        lines.append("_No actionable items._")
    else:
        for item in actionable:
            priority = item.get("priority", "P3")
            itype = item.get("type", "")
            desc = item.get("description", "")
            target = item.get("target_file", "")
            evidence = item.get("evidence", "")
            verified = item.get("verified", False)
            lines.append(f"- **[{priority}] {itype}**: {desc}")
            if target:
                lines.append(f"  - Target: `{target}`")
            if evidence:
                lines.append(f"  - Evidence: `{evidence}`")
            lines.append(f"  - Verified: {verified}")
    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_report(
    op_name: str,
    problems: list[dict],
    knowledge: list[dict],
    failures: list[dict],
    efficiency: dict,
    output_dir: Path,
) -> Path:
    """Generate a JSON + Markdown analysis report and write to disk.

    Args:
        op_name: Operator name (used as subdirectory and report field).
        problems: Output from problem_solution.extract().
        knowledge: Output from knowledge_issue.extract().
        failures: Output from failure_summary.extract().
        efficiency: Output from process_efficiency.extract().
        output_dir: Root output directory (e.g. cfg.output_dir).

    Returns:
        Path to the generated JSON file (timestamped).
    """
    # Create output subdirectory
    op_output = output_dir / op_name
    op_output.mkdir(parents=True, exist_ok=True)

    # Timestamp
    now = datetime.now(tz=timezone.utc)
    timestamp_str = now.strftime("%Y%m%d_%H%M%S")
    iso_time = now.isoformat()

    # Build actionable items
    actionable_items = _build_actionable_items(problems, knowledge)

    # Build report dict
    report: dict[str, Any] = {
        "op_name": op_name,
        "analysis_time": iso_time,
        "llm_enhanced": False,
        "data_sources": ["artifacts"],
        "problems_and_solutions": problems,
        "knowledge_issues": knowledge,
        "failure_summaries": failures,
        "process_efficiency": efficiency,
        "actionable_items": actionable_items,
    }

    # Write timestamped JSON
    json_filename = f"analysis_{timestamp_str}.json"
    json_path = op_output / json_filename
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Write timestamped Markdown
    md_filename = f"analysis_{timestamp_str}.md"
    md_path = op_output / md_filename
    md_path.write_text(_render_markdown(report), encoding="utf-8")

    # Write latest.json (copy, not symlink)
    latest_path = op_output / "latest.json"
    shutil.copy2(json_path, latest_path)

    return json_path
