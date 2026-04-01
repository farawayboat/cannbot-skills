"""Process-efficiency extractor for operator development artifacts.

Provides a snapshot of the operator development pipeline's completeness
and issue statistics without deep semantic analysis.

Output structure:
{
  "issue_stats": {"blocking": N, "warning": N, "error": N, "total": N},
  "review_snapshots_present": {
      "spec_review": bool,
      "cross_review_design": bool,
      "cross_review_code": bool
  },
  "validation_fixes": N,
  "pipeline_completeness": {
      "spec": bool,
      "design": bool,
      "implementation_plan": bool,
      "validation": bool,
      "spec_review": bool,
      "cross_review": bool
  }
}
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.fusion_ops.log_analyzer.artifact_loader import ArtifactLoader


# ---------------------------------------------------------------------------
# Sub-extractors
# ---------------------------------------------------------------------------

def _issue_stats(loader: "ArtifactLoader") -> dict:
    """Count op_issues by severity."""
    counts: dict[str, int] = {"blocking": 0, "warning": 0, "error": 0, "total": 0}
    for issue in loader.op_issues:
        sev = issue.get("severity", "").lower()
        counts["total"] += 1
        if sev in counts:
            counts[sev] += 1
    return counts


def _review_presence(loader: "ArtifactLoader") -> dict:
    """Check whether each review artifact is present and parseable.

    Values: true (loaded OK), false (missing), "corrupt" (exists but parse failed).
    """
    avail = loader.available_artifacts()
    return {
        "spec_review": avail.get("spec_review.json", "no"),
        "cross_review_design": avail.get("cross_review_design.json", "no"),
        "cross_review_code": avail.get("cross_review_code.json", "no"),
    }


def _count_validation_fixes(loader: "ArtifactLoader") -> int:
    """Count 'Fix N:' occurrences in validation_report.md."""
    report = loader.validation_report
    if not report:
        return 0
    # Match "Fix N:" with optional markdown heading prefix
    return len(re.findall(r"Fix\s+\d+\s*:", report))


def _pipeline_completeness(loader: "ArtifactLoader") -> dict:
    """Check existence of key pipeline artifacts."""
    op_dir = loader.op_dir
    return {
        "spec": (op_dir / "spec.json").exists(),
        "design": (op_dir / "design.md").exists(),
        "implementation_plan": (op_dir / "implementation_plan.md").exists(),
        "validation": (op_dir / "validation_report.md").exists(),
        "spec_review": (op_dir / "spec_review.json").exists(),
        "cross_review": (
            (op_dir / "cross_review_design.json").exists()
            or (op_dir / "cross_review_code.json").exists()
        ),
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract(loader: "ArtifactLoader") -> dict:
    """Extract process-efficiency metrics for the operator development run.

    Returns:
        Dict with keys:
          issue_stats, review_snapshots_present, validation_fixes,
          pipeline_completeness
    """
    return {
        "issue_stats": _issue_stats(loader),
        "review_snapshots_present": _review_presence(loader),
        "validation_fixes": _count_validation_fixes(loader),
        "pipeline_completeness": _pipeline_completeness(loader),
    }
