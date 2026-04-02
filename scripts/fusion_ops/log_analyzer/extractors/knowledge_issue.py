"""Knowledge-issue extractor for operator development artifacts.

Classifies each issue-with-pitfall_ref into one of three types:
  - doc_missing_or_outdated  : referenced doc/section not found on disk
  - agent_misread_doc        : doc exists and section found (agent misread)
  - doc_conflict_between_sources : two docs give conflicting guidance

Sources:
  - op_issues.json         (pitfall_ref field)
  - cross_review_design    (checks[].issues[].pitfall_ref)
  - cross_review_code      (checks[].issues[].pitfall_ref)
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.fusion_ops.common.analysis_models import DocRef, KNOWLEDGE_ISSUE_TYPES
from scripts.fusion_ops.config import cfg

if TYPE_CHECKING:
    from scripts.fusion_ops.log_analyzer.artifact_loader import ArtifactLoader


# ---------------------------------------------------------------------------
# Section lookup
# ---------------------------------------------------------------------------

def _section_found(content: str, section_hint: str) -> bool:
    """Return True if the section_hint keywords are sufficiently present in content.

    Algorithm:
      1. Strip a leading §N prefix (e.g. "§4 " or "§SS30 ").
      2. Split into words.
      3. Return True if ≥ half of the words appear (case-insensitive) in content.
    """
    if not section_hint:
        return True  # No hint → assume found (can't disprove)

    # Remove §N prefix (e.g. "§4", "§3.3", "§SS30")
    hint = re.sub(r"^§[\w.]+\s*", "", section_hint).strip()
    if not hint:
        return True

    words = [w.lower() for w in hint.split() if w]
    if not words:
        return True

    content_lower = content.lower()
    matches = sum(1 for w in words if w in content_lower)
    return matches >= max(1, len(words) // 2)


# ---------------------------------------------------------------------------
# Collect issues with pitfall_ref
# ---------------------------------------------------------------------------

def _issues_from_cross_review(review: dict, phase: str) -> list[dict]:
    """Extract issues that carry a pitfall_ref from a cross-review document."""
    results: list[dict] = []
    for check in review.get("checks", []):
        for issue in check.get("issues", []):
            ref_text = issue.get("pitfall_ref", "").strip()
            if not ref_text:
                continue
            results.append({
                "pitfall_ref": ref_text,
                "description": issue.get("description", ""),
                "severity": issue.get("severity", "error"),
                "source_agent": "cross_reviewer",
                "phase": phase,
            })
    return results


def _collect_issues_with_refs(loader: "ArtifactLoader") -> list[dict]:
    """Collect all issues that have a pitfall_ref, from all relevant sources."""
    raw: list[dict] = []

    # op_issues.json
    for issue in loader.op_issues:
        ref_text = issue.get("pitfall_ref", "").strip()
        if not ref_text:
            continue
        raw.append({
            "pitfall_ref": ref_text,
            "description": issue.get("description", ""),
            "severity": issue.get("severity", "unknown"),
            "source_agent": issue.get("source", "unknown"),
            "phase": issue.get("review_mode", ""),
        })

    # cross_review_design
    crd = loader.cross_review_design
    if crd is not None:
        raw.extend(_issues_from_cross_review(crd, "design_review"))

    # cross_review_code
    crc = loader.cross_review_code
    if crc is not None:
        raw.extend(_issues_from_cross_review(crc, "code_review"))

    return raw


# ---------------------------------------------------------------------------
# Classify individual issue
# ---------------------------------------------------------------------------

def _classify_issue(issue: dict) -> dict:
    """Classify one issue by checking whether its referenced doc/section exists.

    Returns a classification dict with all required output fields.
    """
    ref_text = issue["pitfall_ref"]
    doc_ref = DocRef.parse(ref_text)

    # Resolve doc path against project root
    doc_path = doc_ref.path
    full_path = cfg.project_root / doc_path

    # Determine issue_type
    if not full_path.exists():
        issue_type = "doc_missing_or_outdated"
        actionable = True
        note = f"Referenced file not found: {doc_path}"
        confidence = 0.9
    else:
        content = full_path.read_text(encoding="utf-8", errors="replace")
        if _section_found(content, doc_ref.section_hint):
            issue_type = "agent_misread_doc"
            actionable = False
            note = "Doc and section exist; likely agent misread or misapplied guidance."
            confidence = 0.8
        else:
            # File exists but section hint keywords not found.
            # Conservative default: assume agent_misread_doc because
            # keyword matching is unreliable (Chinese/English mixed text,
            # section numbering changes). Only doc_missing_or_outdated
            # when file is truly absent.
            issue_type = "agent_misread_doc"
            actionable = False
            note = (
                f"File exists; section '{doc_ref.section_hint}' not matched by keyword search "
                f"(may be naming difference). Classified conservatively as agent_misread."
            )
            confidence = 0.5

    return {
        "issue_type": issue_type,
        "doc_path": doc_path,
        "section_hint": doc_ref.section_hint,
        "description": issue["description"],
        "evidence": issue["pitfall_ref"],
        "confidence": confidence,
        "actionable": actionable,
        "note": note,
        "source_agent": issue.get("source_agent", ""),
        "severity": issue.get("severity", "unknown"),
        "doc_ref": {"path": doc_ref.path, "section_hint": doc_ref.section_hint},
    }


# ---------------------------------------------------------------------------
# Conflict detection
# ---------------------------------------------------------------------------

def _desc_words(description: str) -> set[str]:
    """Extract lowercase words from first 60 chars of description."""
    snippet = description[:60].lower()
    return set(re.findall(r"\w+", snippet))


def _detect_conflicts(classified: list[dict]) -> list[dict]:
    """Flag issues whose descriptions conflict across different doc paths.

    Cross-path conflict: if two issues from *different* docs share ≥ 3 words
    in the first 60 chars of their description, flag both as
    doc_conflict_between_sources.
    """
    result = [dict(r) for r in classified]  # shallow copy each record

    n = len(result)
    conflict_indices: set[int] = set()

    for i in range(n):
        for j in range(i + 1, n):
            if result[i]["doc_path"] == result[j]["doc_path"]:
                continue  # same doc → not a cross-source conflict
            words_i = _desc_words(result[i]["description"])
            words_j = _desc_words(result[j]["description"])
            shared = words_i & words_j
            # Ignore trivial stop-words by requiring word length > 2
            meaningful_shared = {w for w in shared if len(w) > 2}
            if len(meaningful_shared) >= 3:
                conflict_indices.add(i)
                conflict_indices.add(j)

    for idx in conflict_indices:
        result[idx]["issue_type"] = "doc_conflict_between_sources"
        result[idx]["actionable"] = True
        result[idx]["note"] = (
            result[idx].get("note", "")
            + " [conflict detected with another knowledge source]"
        )
        result[idx]["confidence"] = 0.7

    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract(loader: "ArtifactLoader") -> list[dict]:
    """Extract and classify all knowledge issues from available artifacts.

    Returns:
        List of knowledge-issue dicts, each containing:
          issue_type, doc_path, section_hint, description, evidence,
          confidence, actionable, note, source_agent, severity, doc_ref
    """
    raw_issues = _collect_issues_with_refs(loader)
    if not raw_issues:
        return []

    classified = [_classify_issue(issue) for issue in raw_issues]
    classified = _detect_conflicts(classified)
    # Deduplicate by doc_path + first 60 chars of description
    seen: set[str] = set()
    deduped: list[dict] = []
    for item in classified:
        key = f"{item.get('doc_path', '')}||{item.get('description', '')[:60]}"
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped
