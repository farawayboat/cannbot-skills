"""Problem-solution extractor for operator development artifacts.

Extracts problem records from:
  - op_issues.json        (issues found during review)
  - spec_review.json      (deviations[] only)
  - cross_review_design / cross_review_code (failed check issues)
  - validation_report.md  (Fix N: sections)

Each extracted record is enriched with resolution status from
spec_review.op_issues_resolution where applicable.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.fusion_ops.log_analyzer.artifact_loader import ArtifactLoader


# ---------------------------------------------------------------------------
# Root-cause inference
# ---------------------------------------------------------------------------

def _infer_root_cause(record: dict) -> str:
    """Infer root_cause_category from record fields."""
    issue_type = record.get("type", "")
    desc = (record.get("problem", "") + " " + record.get("description", "")).lower()

    if issue_type == "pitfall_violation" or "pitfall" in desc:
        return "knowledge_gap"
    if "compile" in desc or "include" in desc:
        return "build_environment"
    if "precision" in desc or "cos_sim" in desc:
        return "runtime_logic"
    if "inconsisten" in desc:
        return "cross_file_inconsistency"
    return "unknown"


# ---------------------------------------------------------------------------
# Resolution enrichment
# ---------------------------------------------------------------------------

def _enrich_resolution(records: list[dict], spec_review: dict | None) -> None:
    """Match op_issues records to spec_review.op_issues_resolution.

    Resolution keys look like "issue_1_cast_trait_style".
    We extract the terms after "issue_N_" (e.g. ["cast", "trait", "style"])
    and match them against pitfall_ref + problem text (lowercase).
    Only modifies records that came from op_issues (origin == "op_issues").
    """
    if spec_review is None:
        return

    resolution_map: dict[str, str] = spec_review.get("op_issues_resolution", {})
    if not resolution_map:
        return

    # Parse each resolution key into search terms
    parsed_resolutions: list[tuple[list[str], str]] = []
    for key, status in resolution_map.items():
        # key format: "issue_N_term1_term2_..."
        m = re.match(r"^issue_\d+_(.+)$", key)
        if m:
            terms = m.group(1).split("_")
        else:
            terms = key.split("_")
        parsed_resolutions.append((terms, status))

    for record in records:
        if record.get("origin") != "op_issues":
            continue
        haystack = (
            (record.get("pitfall_ref") or "") + " " +
            (record.get("problem") or "")
        ).lower()

        for terms, status in parsed_resolutions:
            # At least one term must appear in the haystack to match.
            # Using OR logic because descriptions may be in Chinese, so not
            # all English key terms will be present; one unique term is enough.
            meaningful = [t.lower() for t in terms if len(t) > 2]
            if meaningful and any(t in haystack for t in meaningful):
                record["resolution_status"] = status
                break


# ---------------------------------------------------------------------------
# Source extractors
# ---------------------------------------------------------------------------

def _from_op_issues(loader: "ArtifactLoader") -> list[dict]:
    """Extract problem records from op_issues.json."""
    records: list[dict] = []
    for issue in loader.op_issues:
        desc = issue.get("description", "")
        record: dict = {
            "problem": desc,
            "severity": issue.get("severity", "unknown"),
            "type": issue.get("type", ""),
            "source_agent": issue.get("source", ""),
            "review_phase": issue.get("review_mode", ""),
            "root_cause_category": "",
            "pitfall_ref": issue.get("pitfall_ref", ""),
            "doc_ref": "",
            "suggested_action": issue.get("suggested_action", ""),
            "resolution_status": "UNRESOLVED",
            "origin": "op_issues",
        }
        record["root_cause_category"] = _infer_root_cause(
            {"type": record["type"], "problem": record["problem"]}
        )
        records.append(record)
    return records


def _from_spec_review(loader: "ArtifactLoader") -> list[dict]:
    """Extract problem records from spec_review.deviations[] only.

    We deliberately skip checks[] to avoid duplicating records already
    captured by other extractors.
    """
    sr = loader.spec_review
    if sr is None:
        return []

    records: list[dict] = []
    for deviation in sr.get("deviations", []):
        desc = deviation.get("description", "")
        sev = deviation.get("severity", "warning")
        record: dict = {
            "problem": desc,
            "severity": sev,
            "type": "deviation",
            "source_agent": "spec_reviewer",
            "review_phase": "spec_review",
            "root_cause_category": "",
            "pitfall_ref": "",
            "doc_ref": deviation.get("file", ""),
            "suggested_action": deviation.get("suggestion", ""),
            "resolution_status": "UNRESOLVED",
            "origin": "spec_review",
        }
        record["root_cause_category"] = _infer_root_cause(
            {"problem": record["problem"]}
        )
        records.append(record)
    return records


def _issues_from_cross_review(review: dict, phase: str) -> list[dict]:
    """Extract failed-check issues from one cross-review document."""
    records: list[dict] = []
    for check in review.get("checks", []):
        if check.get("result") not in ("ISSUE", "FAIL", "ERROR"):
            continue
        for issue in check.get("issues", []):
            desc = issue.get("description", "")
            severity_raw = issue.get("severity", "error")
            record: dict = {
                "problem": desc,
                "severity": severity_raw,
                "type": "pitfall_violation",
                "source_agent": "cross_reviewer",
                "review_phase": phase,
                "root_cause_category": "",
                "pitfall_ref": issue.get("pitfall_ref", ""),
                "doc_ref": issue.get("file", ""),
                "suggested_action": issue.get("suggestion", ""),
                "resolution_status": "UNRESOLVED",
                "origin": f"cross_review_{phase}",
            }
            record["root_cause_category"] = _infer_root_cause(
                {"type": "pitfall_violation", "problem": record["problem"]}
            )
            records.append(record)
    return records


def _from_cross_reviews(loader: "ArtifactLoader") -> list[dict]:
    """Extract problem records from both cross_review_design and cross_review_code."""
    records: list[dict] = []

    design_review = loader.cross_review_design
    if design_review is not None:
        records.extend(_issues_from_cross_review(design_review, "design_review"))

    code_review = loader.cross_review_code
    if code_review is not None:
        records.extend(_issues_from_cross_review(code_review, "code_review"))

    return records


def _from_validation_report(loader: "ArtifactLoader") -> list[dict]:
    """Extract Fix N: sections from validation_report.md."""
    report = loader.validation_report
    if report is None:
        return []

    records: list[dict] = []
    # Match sections starting with "#### Fix N:" or "### Fix N:"
    pattern = re.compile(
        r"#{2,4}\s+Fix\s+\d+[^#\n]*\n(.*?)(?=#{2,4}\s+Fix\s+\d+|#{1,3}\s+\w|$)",
        re.DOTALL,
    )
    for m in pattern.finditer(report):
        section_text = m.group(0)
        # Extract the fix title
        title_m = re.match(r"#{2,4}\s+(Fix\s+\d+[^\n]*)", section_text)
        title = title_m.group(1).strip() if title_m else "Fix"

        # Extract Issue and Fix lines as context
        issue_m = re.search(r"\*\*Issue\*\*:(.*?)(?=\*\*Fix\*\*|$)", section_text, re.DOTALL)
        fix_m = re.search(r"\*\*Fix\*\*:(.*?)(?=\n---|\Z)", section_text, re.DOTALL)

        issue_text = issue_m.group(1).strip() if issue_m else section_text.strip()
        fix_text = fix_m.group(1).strip() if fix_m else ""

        record: dict = {
            "problem": f"{title}: {issue_text[:300]}",
            "severity": "error",
            "type": "validation_fix",
            "source_agent": "validator",
            "review_phase": "validation",
            "root_cause_category": "",
            "pitfall_ref": "",
            "doc_ref": "",
            "suggested_action": fix_text[:300],
            "resolution_status": "RESOLVED",
            "origin": "validation_report",
        }
        record["root_cause_category"] = _infer_root_cause(
            {"problem": record["problem"]}
        )
        records.append(record)
    return records


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract(loader: "ArtifactLoader") -> list[dict]:
    """Extract all problem records from available artifacts.

    Returns:
        List of problem dicts, each containing:
          problem, severity, type, source_agent, review_phase,
          root_cause_category, pitfall_ref, doc_ref, suggested_action,
          resolution_status, origin
    """
    records: list[dict] = []

    records.extend(_from_op_issues(loader))
    records.extend(_from_spec_review(loader))
    records.extend(_from_cross_reviews(loader))
    records.extend(_from_validation_report(loader))

    # Enrich op_issues records with resolution status from spec_review
    _enrich_resolution(records, loader.spec_review)

    # Deduplicate: records from op_issues and cross_review often describe
    # the same issue. Use pitfall_ref + first 60 chars of problem as key.
    return _deduplicate(records)


def _deduplicate(records: list[dict]) -> list[dict]:
    """Remove duplicate records, preferring op_issues origin (has resolution info).

    Dedup key: pitfall_ref if non-empty (same doc reference = same issue),
    otherwise pitfall_ref + first 60 chars of problem text.
    """
    seen: dict[str, int] = {}  # dedup_key -> index in result
    result: list[dict] = []
    for record in records:
        ref = record.get("pitfall_ref", "").strip()
        if ref:
            # Same pitfall_ref = same underlying issue
            key = ref
        else:
            desc = record.get("problem", "")[:60]
            key = f"||{desc}"
        if key in seen:
            # Keep the one with better resolution info
            existing = result[seen[key]]
            if existing.get("resolution_status", "unknown") == "unknown" and \
               record.get("resolution_status", "unknown") != "unknown":
                result[seen[key]] = record
            continue
        seen[key] = len(result)
        result.append(record)
    return result
