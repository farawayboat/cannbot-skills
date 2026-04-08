"""Reflux pipeline: extract knowledge candidates from op_issues.json.

Workflow:
  1. Load op_issues.json
  2. extract_candidates_from_issues() → list[CandidateEntry]
  3. For each candidate: deduplicate_against_index() → NEW | UPDATE | DUPLICATE
  4. route_and_write() → write to notes/ or _pending/

Spec §4.3 "先写后审":
  - high confidence + pitfall/api_behavior → notes/{type_subdir}/{platform}/
  - everything else → notes/_pending/
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

# Allow running as a script from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.fusion_ops.knowledge.models import KnowledgeIndex


# ---------------------------------------------------------------------------
# Candidate dataclass
# ---------------------------------------------------------------------------

@dataclass
class CandidateEntry:
    title: str
    type: str                    # pitfall | api_behavior | pattern | convention
    platform: str                # 950-regbase | 910b-membase | common
    tags: list[str] = field(default_factory=list)
    related_apis: list[str] = field(default_factory=list)
    related_notes: list[str] = field(default_factory=list)
    confidence: str = "medium"   # high | medium | low
    body: str = ""
    source: str = ""             # e.g., "op_issues.json / cross_reviewer"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_CAMEL_CASE_RE = re.compile(r"\b([A-Z][a-zA-Z0-9]{2,})\b")
_VEC_PIPE_RE = re.compile(r"\b(Vec::[A-Za-z0-9]+|Pipe::[A-Za-z0-9]+)\b")


def _extract_api_names(text: str) -> list[str]:
    """Extract likely Ascend C API names from free text.

    Matches:
    - CamelCase identifiers starting with uppercase (DataCopy, LocalTensor, …)
    - Vec::XXX and Pipe::XXX style references
    """
    apis: list[str] = []
    for match in _CAMEL_CASE_RE.finditer(text):
        name = match.group(1)
        # Skip all-caps acronyms (GM, UB, AI) and short common words
        if not name.isupper():
            apis.append(name)
    for match in _VEC_PIPE_RE.finditer(text):
        apis.append(match.group(1))
    # Deduplicate while preserving first-seen order
    seen: set[str] = set()
    result: list[str] = []
    for api in apis:
        if api not in seen:
            seen.add(api)
            result.append(api)
    return result


def _slugify(text: str, max_len: int = 60) -> str:
    """Convert text to a filesystem-safe slug."""
    # Replace Chinese/non-ASCII with underscore, keep alphanumeric + hyphen
    slug = re.sub(r"[^\w\s-]", "", text, flags=re.ASCII)
    slug = re.sub(r"[\s_]+", "_", slug).strip("_").lower()
    return slug[:max_len]


def _unique_path(base_dir: Path, stem: str, suffix: str = ".md") -> Path:
    """Return a path that does not yet exist, appending a counter if needed."""
    candidate = base_dir / f"{stem}{suffix}"
    if not candidate.exists():
        return candidate
    counter = 1
    while True:
        candidate = base_dir / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


# ---------------------------------------------------------------------------
# Step 1: Extract candidates from issues
# ---------------------------------------------------------------------------

def extract_candidates_from_issues(
    issues: list[dict],
    platform: str,
    op_name: str,
) -> list[CandidateEntry]:
    """Convert op_issues.json entries into CandidateEntry objects.

    Routing rules (applied in order):
    - issue type contains "pitfall"  → type=pitfall,      confidence=high
    - issue type contains "api"      → type=api_behavior, confidence=high
    - issue severity == "blocking"   → type=pitfall,      confidence=medium
    - otherwise                      → type=pattern,      confidence=low
    """
    candidates: list[CandidateEntry] = []

    for issue in issues:
        issue_type: str = issue.get("type", "")
        severity: str = issue.get("severity", "")
        description: str = issue.get("description", "")
        source_agent: str = issue.get("source", "op_issues.json")
        suggested: str = issue.get("suggested_action", "")

        # Determine candidate type and confidence
        if "pitfall" in issue_type.lower():
            cand_type = "pitfall"
            confidence = "high"
        elif "api" in issue_type.lower():
            cand_type = "api_behavior"
            confidence = "high"
        elif severity.lower() == "blocking":
            cand_type = "pitfall"
            confidence = "medium"
        else:
            cand_type = "pattern"
            confidence = "low"

        # Build title from description (first sentence, max 80 chars)
        first_sentence = description.split("。")[0].split(".")[0].strip()
        title = first_sentence[:80] if first_sentence else f"{op_name} {cand_type}"

        # Extract tags
        tags = [cand_type, platform.split("-")[0]]  # e.g. ["pitfall", "950"]
        if severity:
            tags.append(severity)

        # Extract API names mentioned in description + suggested_action
        full_text = description + " " + suggested
        related_apis = _extract_api_names(full_text)

        # Build body
        body_parts = [f"## {title}", "", description]
        if suggested:
            body_parts += ["", "### 建议处理", suggested]
        if issue.get("pitfall_ref"):
            body_parts += ["", f"**参考**：{issue['pitfall_ref']}"]
        body = "\n".join(body_parts)

        source_str = f"{source_agent} / {op_name} / op_issues.json"

        candidates.append(CandidateEntry(
            title=title,
            type=cand_type,
            platform=platform,
            tags=tags,
            related_apis=related_apis,
            related_notes=[],
            confidence=confidence,
            body=body,
            source=source_str,
        ))

    return candidates


# ---------------------------------------------------------------------------
# Step 2: Deduplicate against existing index
# ---------------------------------------------------------------------------

def deduplicate_against_index(
    candidate: CandidateEntry,
    index: KnowledgeIndex,
) -> str:
    """Compare candidate against existing index entries.

    Returns one of:
    - "DUPLICATE" — overlap >= 60% of candidate tags+apis
    - "UPDATE"    — overlap >= 30%
    - "NEW"       — no significant overlap
    """
    candidate_keys: set[str] = set(candidate.tags) | set(candidate.related_apis)
    if not candidate_keys:
        return "NEW"

    best_overlap_ratio = 0.0

    for note_id, entry in index.notes.items():
        # Only compare against entries with matching or common platform
        if entry.platform not in (candidate.platform, "common"):
            continue

        entry_keys: set[str] = set(entry.tags) | set(entry.related_apis)
        if not entry_keys:
            continue

        overlap = len(candidate_keys & entry_keys)
        ratio = overlap / len(candidate_keys)
        if ratio > best_overlap_ratio:
            best_overlap_ratio = ratio

    if best_overlap_ratio >= 0.60:
        return "DUPLICATE"
    elif best_overlap_ratio >= 0.30:
        return "UPDATE"
    else:
        return "NEW"


# ---------------------------------------------------------------------------
# Step 3: Route and write
# ---------------------------------------------------------------------------

# Maps candidate type → subdirectory under notes/
_TYPE_SUBDIR: dict[str, str] = {
    "pitfall": "pitfalls",
    "api_behavior": "api",
    "pattern": "knowledge_cards",
    "convention": "conventions",
}


def route_and_write(
    candidate: CandidateEntry,
    notes_dir: Path,
    op_name: str,
) -> Path:
    """Write a candidate note to the appropriate directory.

    Spec §4.3 "先写后审":
    - high confidence + pitfall/api_behavior → notes/{type_subdir}/{platform}/
    - everything else → notes/_pending/
    """
    today = date.today().isoformat()
    type_subdir = _TYPE_SUBDIR.get(candidate.type, candidate.type)

    # Routing decision
    if candidate.confidence == "high" and candidate.type in ("pitfall", "api_behavior"):
        dest_dir = notes_dir / type_subdir / candidate.platform
    else:
        dest_dir = notes_dir / "_pending"

    dest_dir.mkdir(parents=True, exist_ok=True)

    # Generate slug-based filename
    slug = _slugify(candidate.title)
    if not slug:
        slug = f"{candidate.type}_{op_name}"
    out_path = _unique_path(dest_dir, slug)

    # Build frontmatter
    def _fmt_list(items: list[str]) -> str:
        if not items:
            return "[]"
        inner = ", ".join(f'"{v}"' for v in items)
        return f"[{inner}]"

    # Derive note_id from type prefix + slug
    from scripts.fusion_ops.knowledge.models import TYPE_PREFIX
    prefix = TYPE_PREFIX.get(candidate.type, candidate.type[:3])
    note_id = f"{prefix}_{out_path.stem}"

    frontmatter_lines = [
        "---",
        f"note_id: {note_id}",
        f"type: {candidate.type}",
        f"platform: {candidate.platform}",
        f"verified: false",
        f"auto_extracted: true",
        f"source_op: {op_name}",
        f"source_session: {today}",
        f"confidence: {candidate.confidence}",
        f"tags: {_fmt_list(candidate.tags)}",
        f"related_apis: {_fmt_list(candidate.related_apis)}",
        f"related_notes: {_fmt_list(candidate.related_notes)}",
        f"source: {candidate.source}",
        "---",
        "",
    ]
    content = "\n".join(frontmatter_lines) + candidate.body + "\n"
    out_path.write_text(content, encoding="utf-8")
    return out_path


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def reflux_from_issues(
    issues_path: Path,
    platform: str,
    op_name: str,
    notes_dir: Path,
    index: KnowledgeIndex,
) -> list[dict]:
    """Full reflux pipeline.

    Returns a list of result dicts:
    {title, type, confidence, dedup_result, path (if written) or skipped}
    """
    issues = json.loads(issues_path.read_text(encoding="utf-8"))
    if not isinstance(issues, list):
        issues = [issues]

    candidates = extract_candidates_from_issues(issues, platform, op_name)
    results: list[dict] = []

    for candidate in candidates:
        dedup = deduplicate_against_index(candidate, index)

        if dedup == "DUPLICATE":
            results.append({
                "title": candidate.title,
                "type": candidate.type,
                "confidence": candidate.confidence,
                "dedup_result": "DUPLICATE",
                "skipped": True,
            })
            continue

        # UPDATE → downgrade to _pending regardless of confidence
        if dedup == "UPDATE":
            original_confidence = candidate.confidence
            candidate.confidence = "low"  # force to _pending
            out_path = route_and_write(candidate, notes_dir, op_name)
            candidate.confidence = original_confidence  # restore
            results.append({
                "title": candidate.title,
                "type": candidate.type,
                "confidence": original_confidence,
                "dedup_result": "UPDATE",
                "path": str(out_path),
            })
        else:  # NEW
            out_path = route_and_write(candidate, notes_dir, op_name)
            results.append({
                "title": candidate.title,
                "type": candidate.type,
                "confidence": candidate.confidence,
                "dedup_result": "NEW",
                "path": str(out_path),
            })

    return results


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Reflux knowledge from op_issues.json into notes/."
    )
    parser.add_argument("--op-issues", required=True, help="Path to op_issues.json")
    parser.add_argument(
        "--platform",
        required=True,
        choices=["950-regbase", "910b-membase", "common"],
        help="Target platform for extracted notes",
    )
    parser.add_argument("--op-name", required=True, help="Operator name (e.g. permute)")
    parser.add_argument(
        "--notes-dir",
        required=True,
        help="Root of notes/ directory (e.g. docs/knowledge/notes)",
    )
    parser.add_argument(
        "--index-path",
        required=True,
        help="Path to knowledge_index.json",
    )
    args = parser.parse_args()

    issues_path = Path(args.op_issues)
    notes_dir = Path(args.notes_dir)
    index_path = Path(args.index_path)

    if not issues_path.exists():
        print(f"ERROR: op_issues file not found: {issues_path}", file=sys.stderr)
        sys.exit(1)

    index = KnowledgeIndex.load(index_path) if index_path.exists() else KnowledgeIndex()

    results = reflux_from_issues(issues_path, args.platform, args.op_name, notes_dir, index)

    # Summary
    written = [r for r in results if not r.get("skipped")]
    skipped = [r for r in results if r.get("skipped")]
    print(f"Reflux complete: {len(written)} written, {len(skipped)} skipped (duplicates)")
    for r in results:
        status = r.get("dedup_result", "?")
        if r.get("skipped"):
            print(f"  [{status}] {r['title'][:60]}")
        else:
            print(f"  [{status}] {r['title'][:60]} → {r.get('path', '?')}")


if __name__ == "__main__":
    main()
