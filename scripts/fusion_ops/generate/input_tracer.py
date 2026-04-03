"""Input tracer — parse GLM JSONL logs and detect knowledge-file gaps.

Three layers:
  1. Data types  (TracedCall, GapItem, GapReport)
  2. Parse primitives  (parse_log_file, filter_relevant_paths)
  3. Gap analysis  (run_gap_analysis, summarize_trace)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .expected_inputs import EXPECTED_INPUTS, ExpectedInput
from scripts.fusion_ops.config import cfg

# ── Layer 1: Data types ──────────────────────────────────────────────

RELEVANT_PREFIXES = (
    "docs/knowledge/",
    "docs/knowledge/950/",
    "docs/knowledge/910b/",
    "agents/ascendc-fusion-ops/",
    str(cfg.workspace_root) + "/ops-",
)

_TOOLS_WITH_FILE_PATH = {"read"}
_TOOLS_WITH_PATH = {"grep", "glob"}
_ALL_TRACE_TOOLS = _TOOLS_WITH_FILE_PATH | _TOOLS_WITH_PATH


@dataclass
class TracedCall:
    """A single file-access event extracted from a JSONL log."""
    tool: str
    path: str
    timestamp: int = 0
    status: str = "completed"


@dataclass
class GapItem:
    """An expected input that was NOT found in the traced calls."""
    name: str
    path_fragment: str
    required: bool = True
    condition: str | None = None


@dataclass
class GapReport:
    """Gap analysis result for one pipeline stage."""
    stage: str
    traced_calls: list[TracedCall] = field(default_factory=list)
    relevant_paths: list[str] = field(default_factory=list)
    gaps: list[GapItem] = field(default_factory=list)
    advisories: list[GapItem] = field(default_factory=list)
    coverage_pct: float = 0.0


# ── Layer 2: Parse primitives ────────────────────────────────────────

def parse_log_file(log_file: str | Path) -> list[TracedCall]:
    """Parse a GLM JSONL log and extract file-access tool_use events.

    Lines that are not valid JSON (e.g. ``#`` comment headers) are
    silently skipped.
    """
    calls: list[TracedCall] = []
    path = Path(log_file)
    if not path.exists():
        return calls

    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                event = json.loads(line)
            except (json.JSONDecodeError, ValueError):
                continue

            if event.get("type") != "tool_use":
                continue

            part = event.get("part", {})
            tool = part.get("tool", "")
            if tool not in _ALL_TRACE_TOOLS:
                continue

            state = part.get("state", {})
            inp = state.get("input", {})

            # Extract path depending on tool type
            if tool in _TOOLS_WITH_FILE_PATH:
                file_path = inp.get("filePath", "")
            else:
                file_path = inp.get("path", "")

            if not file_path:
                continue

            calls.append(TracedCall(
                tool=tool,
                path=file_path,
                timestamp=event.get("timestamp", 0),
                status=state.get("status", ""),
            ))

    return calls


def filter_relevant_paths(calls: list[TracedCall]) -> list[str]:
    """Return de-duplicated paths that match RELEVANT_PREFIXES."""
    seen: set[str] = set()
    result: list[str] = []
    for c in calls:
        if c.path in seen:
            continue
        if any(prefix in c.path for prefix in RELEVANT_PREFIXES):
            seen.add(c.path)
            result.append(c.path)
    return result


# ── Layer 3: Gap analysis ────────────────────────────────────────────

def run_gap_analysis(
    calls: list[TracedCall],
    stage: str,
    target_soc: str,
    backend: str,
) -> GapReport:
    """Compare traced calls against expected inputs for *stage*.

    Returns an empty report for non-GLM backends (no JSONL to parse).
    """
    report = GapReport(stage=stage)

    if backend != "glm":
        return report

    report.traced_calls = calls
    report.relevant_paths = filter_relevant_paths(calls)

    expected: list[ExpectedInput] = EXPECTED_INPUTS.get(stage, [])
    # Filter by platform condition
    expected = [
        ei for ei in expected
        if ei.condition is None or ei.condition == target_soc
    ]

    if not expected:
        report.coverage_pct = 100.0
        return report

    all_paths_joined = "\n".join(c.path for c in calls)
    matched = 0
    for ei in expected:
        if ei.path_fragment in all_paths_joined:
            matched += 1
        else:
            item = GapItem(
                name=ei.name,
                path_fragment=ei.path_fragment,
                required=ei.required,
                condition=ei.condition,
            )
            if ei.required:
                report.gaps.append(item)
            else:
                report.advisories.append(item)

    report.coverage_pct = round(matched / len(expected) * 100, 1)
    return report


def summarize_trace(stage_reports: dict[str, GapReport]) -> dict:
    """Aggregate per-stage GapReports into a JSON-serializable dict."""
    stages: dict[str, dict] = {}
    total_required_gaps = 0

    for stage, rpt in stage_reports.items():
        gap_names = [g.name for g in rpt.gaps]
        total_required_gaps += len(gap_names)
        stages[stage] = {
            "coverage_pct": rpt.coverage_pct,
            "relevant_paths": rpt.relevant_paths,
            "required_gaps": gap_names,
            "advisories": [a.name for a in rpt.advisories],
            "traced_call_count": len(rpt.traced_calls),
        }

    return {
        "stages": stages,
        "total_required_gaps": total_required_gaps,
    }
