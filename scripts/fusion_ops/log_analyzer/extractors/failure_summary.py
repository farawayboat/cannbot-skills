"""Failure-summary extractor for operator development artifacts.

Only processes *blocking* issues from op_issues.json. For each blocking issue:
  - Infers root_cause_category
  - Checks resolution status from spec_review.op_issues_resolution
  - Also checks cross_review_code.passed_checks by matching pitfall_ref keywords

Output fields per record:
  symptom, suggested_fix, resolved (bool), resolution_source (str),
  root_cause_category, doc_ref (dict)
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.fusion_ops.log_analyzer.artifact_loader import ArtifactLoader


# ---------------------------------------------------------------------------
# Root-cause inference
# ---------------------------------------------------------------------------

def _infer_root_cause(issue: dict) -> str:
    """Infer root_cause_category from issue fields."""
    issue_type = issue.get("type", "")
    desc = (issue.get("description", "") + " " + issue.get("pitfall_ref", "")).lower()

    if issue_type == "pitfall_violation" or "pitfall" in desc:
        return "knowledge_gap"
    if "compile" in desc or "include" in desc or "build" in desc:
        return "build_environment"
    if "precision" in desc or "cos_sim" in desc or "accuracy" in desc:
        return "runtime_logic"
    return "unknown"


# ---------------------------------------------------------------------------
# Resolution helpers
# ---------------------------------------------------------------------------

def _extract_key_terms(key: str) -> list[str]:
    """Extract meaningful terms from a resolution key like 'issue_1_cast_trait_style'.

    Returns the words after the 'issue_N_' prefix, filtered to length > 2.
    """
    m = re.match(r"^issue_\d+_(.+)$", key)
    if m:
        raw_terms = m.group(1).split("_")
    else:
        raw_terms = key.split("_")
    return [t.lower() for t in raw_terms if len(t) > 2]


def _matches_resolution(issue: dict, terms: list[str]) -> bool:
    """Return True if ≥1 meaningful term from the key appears in the issue haystack."""
    if not terms:
        return False
    haystack = (
        (issue.get("pitfall_ref") or "") + " " +
        (issue.get("description") or "")
    ).lower()
    return any(t in haystack for t in terms)


def _check_spec_review_resolution(
    issue: dict, resolution_map: dict[str, str]
) -> tuple[bool, str]:
    """Return (resolved, resolution_source) from spec_review.op_issues_resolution."""
    for key, status in resolution_map.items():
        terms = _extract_key_terms(key)
        if _matches_resolution(issue, terms):
            status_upper = status.upper() if isinstance(status, str) else ""
            resolved = "RESOLVED" in status_upper or "FIXED" in status_upper
            return resolved, "spec_review"
    return False, ""


def _check_passed_checks(issue: dict, passed_checks: list[dict]) -> tuple[bool, str]:
    """Return (resolved, resolution_source) from cross_review_code.passed_checks.

    Matches pitfall_ref keywords against check evidence text.
    """
    pitfall_ref = (issue.get("pitfall_ref") or "").lower()
    if not pitfall_ref:
        return False, ""

    # Extract meaningful words from pitfall_ref (skip file path separators)
    ref_words = [w.lower() for w in re.findall(r"\w+", pitfall_ref) if len(w) > 3]
    # Remove very generic words
    generic = {"docs", "knowledge", "regbase", "membase", "pitfalls", "reference"}
    ref_words = [w for w in ref_words if w not in generic]

    if not ref_words:
        return False, ""

    for check in passed_checks:
        evidence = (check.get("evidence") or "").lower()
        if any(w in evidence for w in ref_words):
            return True, "cross_review_code"

    return False, ""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract(loader: "ArtifactLoader") -> list[dict]:
    """Extract failure summaries for all blocking issues in op_issues.json.

    Returns:
        List of dicts with fields:
          symptom, suggested_fix, resolved (bool), resolution_source (str),
          root_cause_category, doc_ref (dict)
    """
    blocking_issues = [
        issue for issue in loader.op_issues
        if issue.get("severity", "").lower() == "blocking"
    ]
    if not blocking_issues:
        return []

    # Gather resolution data
    spec_review = loader.spec_review
    resolution_map: dict[str, str] = {}
    if spec_review is not None:
        resolution_map = spec_review.get("op_issues_resolution", {}) or {}

    code_review = loader.cross_review_code
    passed_checks: list[dict] = []
    if code_review is not None:
        passed_checks = code_review.get("passed_checks", []) or []

    records: list[dict] = []
    for issue in blocking_issues:
        pitfall_ref = issue.get("pitfall_ref", "")
        from scripts.fusion_ops.common.analysis_models import DocRef
        doc_ref_obj = DocRef.parse(pitfall_ref) if pitfall_ref else DocRef(path="", section_hint="")

        # Determine resolution
        resolved = False
        resolution_source = "unresolved"

        if resolution_map:
            resolved, resolution_source = _check_spec_review_resolution(
                issue, resolution_map
            )

        if not resolved and passed_checks:
            resolved, resolution_source = _check_passed_checks(issue, passed_checks)

        if not resolved:
            resolution_source = "unresolved"

        record: dict = {
            "symptom": issue.get("description", ""),
            "suggested_fix": issue.get("suggested_action", ""),
            "resolved": resolved,
            "resolution_source": resolution_source,
            "root_cause_category": _infer_root_cause(issue),
            "doc_ref": {
                "path": doc_ref_obj.path,
                "section_hint": doc_ref_obj.section_hint,
            },
        }
        records.append(record)

    return records
