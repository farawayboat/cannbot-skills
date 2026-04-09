#!/usr/bin/env python3
"""3-stage knowledge retrieval system.

Stage 1: Structural filtering (zero LLM calls)
Stage 2: Simple rerank (no LLM)
Stage 3: Relation expansion + budget filling
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# Make project root importable when run directly
_HERE = Path(__file__).resolve()
_PROJECT_ROOT = _HERE.parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.fusion_ops.knowledge.models import KnowledgeIndex, NoteEntry
from scripts.fusion_ops.knowledge.keywords import extract_query_keywords

# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass
class SearchResult:
    """Candidate note after Stage 1 filtering."""
    note_id: str
    entry: NoteEntry
    tag_overlap: int           # number of matched tags/related_apis/patterns
    api_overlap: int = 0       # number of matched related_apis (subset of tag_overlap)
    is_pending: bool = False


@dataclass
class RankedResult:
    """Ranked note after Stage 2 reranking."""
    note_id: str
    entry: NoteEntry
    score: float               # 0–10 normalised, _pending/ notes get -0.5 penalty
    source: str = "direct"    # "direct" | "expand_hop"
    is_pending: bool = False


# ---------------------------------------------------------------------------
# Stage 1: Structural filtering
# ---------------------------------------------------------------------------

_PLATFORM_ALIASES = {
    "910b": "910b-membase",
    "950": "950-regbase",
}

def _platform_matches(entry_platform: str, query_platform: str) -> bool:
    """Return True if the note's platform is compatible with the query platform.

    A note matches if:
    - Its platform equals the query platform (exact match)
    - Its platform is "common" (universally applicable)
    - Its platform is a known alias (e.g. "910b" matches "910b-membase")
    """
    if entry_platform == query_platform or entry_platform == "common":
        return True
    # Normalize both sides via alias table
    norm_entry = _PLATFORM_ALIASES.get(entry_platform, entry_platform)
    norm_query = _PLATFORM_ALIASES.get(query_platform, query_platform)
    return norm_entry == norm_query


def _compute_tag_overlap(entry: NoteEntry, query_keywords: set[str]) -> tuple[int, int]:
    """Count how many query keywords appear in the note's tags, related_apis, and patterns.

    Comparison is case-insensitive.

    Returns:
        (total_overlap, api_overlap) where api_overlap is the count of matches
        from related_apis only (APIs are a stronger relevance signal).
    """
    lower_keywords = {kw.lower() for kw in query_keywords}

    tag_terms = set()
    for tag in (entry.tags or []):
        tag_terms.add(tag.lower())
    for pattern in (entry.patterns or []):
        tag_terms.add(pattern.lower())

    api_terms = set()
    for api in (entry.related_apis or []):
        api_terms.add(api.lower())

    api_overlap = len(api_terms & lower_keywords)
    total_overlap = len((tag_terms | api_terms) & lower_keywords)
    return total_overlap, api_overlap


def _summary_matches(entry: NoteEntry, query_keywords: set[str]) -> bool:
    """Return True if any query keyword is a substring of the note's summary (case-insensitive)."""
    summary_lower = (entry.summary or "").lower()
    for kw in query_keywords:
        if kw.lower() in summary_lower:
            return True
    return False


def stage1_filter(
    index: KnowledgeIndex,
    query_keywords: set[str],
    platform: str,
    filters: Optional[dict] = None,
) -> list[SearchResult]:
    """Stage 1: Structural filtering.

    Returns candidate notes sorted by tag_overlap score (descending).

    Args:
        index: Loaded KnowledgeIndex.
        query_keywords: Expanded keyword set from extract_query_keywords().
        platform: Target platform string (e.g. "950-regbase", "910b-membase").
        filters: Optional extra filters dict. Supported keys:
                 - "types": list[str] — only include notes of these types
                 - "min_tag_overlap": int — minimum tag overlap to include
    """
    filters = filters or {}
    allowed_types: Optional[list[str]] = filters.get("types")
    min_overlap: int = filters.get("min_tag_overlap", 0)

    candidates: list[SearchResult] = []

    for note_id, entry in index.notes.items():
        # Platform filter
        if not _platform_matches(entry.platform, platform):
            continue

        # Optional type filter
        if allowed_types is not None and entry.type not in allowed_types:
            continue

        # Compute overlap
        overlap, api_overlap = _compute_tag_overlap(entry, query_keywords)

        # Summary substring check — include even if overlap == 0
        summary_hit = _summary_matches(entry, query_keywords)

        # Must have at least one signal to include
        if overlap == 0 and not summary_hit:
            continue

        # Enforce minimum overlap (summary hits bypass this only if min_overlap == 0)
        if min_overlap > 0 and overlap < min_overlap and not summary_hit:
            continue

        is_pending = "_pending" in (entry.path or "")
        candidates.append(SearchResult(
            note_id=note_id,
            entry=entry,
            tag_overlap=overlap,
            api_overlap=api_overlap,
            is_pending=is_pending,
        ))

    # Sort by tag_overlap descending (stable sort preserves insertion order for ties)
    candidates.sort(key=lambda r: r.tag_overlap, reverse=True)
    return candidates


# ---------------------------------------------------------------------------
# Stage 2: Simple rerank
# ---------------------------------------------------------------------------

def stage2_rerank_simple(
    candidates: list[SearchResult],
    query: str,
) -> list[RankedResult]:
    """Stage 2: Normalize scores to 0–10, apply _pending/ penalty.

    No LLM calls. Scoring heuristic (before normalization):
      raw_score = tag_overlap + api_overlap  (APIs counted twice — stronger signal)
    Then, if the query contains the note's type keyword (e.g. query has "pitfall"
    and note.type == "pitfall"), add a bonus of +2 to raw_score.
    Normalise to [0, 10], then subtract 0.5 for _pending/ notes (per spec §4.5).
    """
    if not candidates:
        return []

    query_lower = query.lower()

    def _raw_score(c: SearchResult) -> float:
        # Weight API overlap 2× vs tag overlap (APIs are stronger relevance signal)
        score = c.tag_overlap + c.api_overlap  # api_overlap counted once more on top of tag_overlap
        # Type keyword bonus: +2 if the query explicitly mentions the note's type
        note_type = (c.entry.type or "").lower()
        if note_type and note_type in query_lower:
            score += 2
        return float(score)

    raw_scores = [_raw_score(c) for c in candidates]
    max_raw = max(raw_scores) if raw_scores else 1
    # Avoid division by zero when all scores are 0 (summary-only hits)
    scale = max_raw if max_raw > 0 else 1

    ranked: list[RankedResult] = []
    for c, raw in zip(candidates, raw_scores):
        score = (raw / scale) * 10.0
        if c.is_pending:
            score -= 0.5
        # Clamp to [0, 10]
        score = max(0.0, min(10.0, score))
        ranked.append(RankedResult(
            note_id=c.note_id,
            entry=c.entry,
            score=score,
            source="direct",
            is_pending=c.is_pending,
        ))

    ranked.sort(key=lambda r: r.score, reverse=True)
    return ranked


# ---------------------------------------------------------------------------
# Stage 3: Relation expansion + budget filling
# ---------------------------------------------------------------------------

_FRONTMATTER_RE = re.compile(r"^\s*---\s*\n.*?\n---\s*\n", re.DOTALL)


def _strip_frontmatter(text: str) -> str:
    """Remove YAML frontmatter from markdown text."""
    return _FRONTMATTER_RE.sub("", text, count=1).lstrip("\n")


def _estimate_tokens(text: str) -> int:
    """Rough token estimate: chars / 3."""
    return len(text) // 3


def _build_relation_map(index: KnowledgeIndex) -> dict[str, list[tuple[str, str]]]:
    """Build adjacency map: note_id → list of (related_note_id, relation_type)."""
    adj: dict[str, list[tuple[str, str]]] = {}
    for rel in index.relations:
        adj.setdefault(rel.from_id, []).append((rel.to_id, rel.type))
        adj.setdefault(rel.to_id, []).append((rel.from_id, rel.type))
    return adj


def stage3_expand_and_fill(
    ranked: list[RankedResult],
    index: KnowledgeIndex,
    notes_base: Path,
    budget_tokens: int = 8000,
    expand_hops: int = 1,
) -> tuple[str, list[dict]]:
    """Stage 3: Read top notes, expand 1-hop relations, fill to budget.

    Returns:
        (markdown_str, sources_list)
        sources_list: list of dicts with keys note_id, path, score, source, is_pending
    """
    rel_map = _build_relation_map(index)

    # Collect candidates: start with direct results, then expand
    # candidate_pool: note_id → RankedResult (highest score wins)
    pool: dict[str, RankedResult] = {r.note_id: r for r in ranked}

    if expand_hops >= 1:
        for r in list(ranked):  # iterate over original ranked list
            for (related_id, rel_type) in rel_map.get(r.note_id, []):
                if related_id not in index.notes:
                    continue
                expanded_score = r.score * 0.6
                if related_id in pool:
                    # Take max score
                    if expanded_score > pool[related_id].score:
                        pool[related_id] = RankedResult(
                            note_id=related_id,
                            entry=index.notes[related_id],
                            score=expanded_score,
                            source="expand_hop",
                            is_pending="_pending" in (index.notes[related_id].path or ""),
                        )
                else:
                    pool[related_id] = RankedResult(
                        note_id=related_id,
                        entry=index.notes[related_id],
                        score=expanded_score,
                        source="expand_hop",
                        is_pending="_pending" in (index.notes[related_id].path or ""),
                    )

    # Sort pool by score descending
    sorted_pool = sorted(pool.values(), key=lambda r: r.score, reverse=True)

    # Fill budget
    sections: list[str] = []
    sources: list[dict] = []
    used_tokens = 0

    for result in sorted_pool:
        note_path = notes_base / result.entry.path
        try:
            raw_text = note_path.read_text(encoding="utf-8")
        except (FileNotFoundError, OSError):
            # Skip notes whose files don't exist yet
            continue

        body = _strip_frontmatter(raw_text)
        if not body.strip():
            continue

        note_tokens = _estimate_tokens(body)
        # Cap single note to 50% of budget to prevent one huge file from starving others
        max_single = budget_tokens // 2
        if note_tokens > max_single:
            body = body[:max_single * 3]  # rough chars estimate
            note_tokens = max_single
        if used_tokens + note_tokens > budget_tokens and used_tokens > 0:
            # Budget exceeded; stop (but always include at least one note)
            break

        sections.append(body.strip())
        sources.append({
            "note_id": result.note_id,
            "path": result.entry.path,
            "score": round(result.score, 2),
            "source": result.source,
            "is_pending": result.is_pending,
        })
        used_tokens += note_tokens

    markdown_str = "\n\n---\n\n".join(sections) if sections else ""
    return markdown_str, sources


# ---------------------------------------------------------------------------
# Unified entry point
# ---------------------------------------------------------------------------

def search_knowledge(
    query: str,
    platform: str,
    index: KnowledgeIndex,
    notes_base: Path,
    filters: Optional[dict] = None,
    budget_tokens: int = 8000,
    expand_hops: int = 1,
) -> tuple[str, list[dict]]:
    """Run all 3 stages and return (markdown_str, sources_list).

    Args:
        query: Free-text query string.
        platform: Target platform (e.g. "950-regbase", "910b-membase").
        index: Loaded KnowledgeIndex.
        notes_base: Path to the notes root directory (paths in index are relative to this).
        filters: Optional extra filters passed to stage1_filter.
        budget_tokens: Approximate token budget for output (chars/3 estimate).
        expand_hops: Number of relation hops to expand (0 = no expansion, 1 = one hop).

    Returns:
        (markdown_str, sources_list)
    """
    query_keywords = extract_query_keywords(text=query)

    candidates = stage1_filter(index, query_keywords, platform, filters)
    ranked = stage2_rerank_simple(candidates, query)
    markdown_str, sources = stage3_expand_and_fill(
        ranked, index, notes_base, budget_tokens, expand_hops
    )
    return markdown_str, sources


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _append_sources_json(sources_json_path: Path, record: dict) -> None:
    """Atomically append a record to a JSON array file.

    Handles file not existing yet. Uses read-modify-write (safe for small files).
    """
    existing: list = []
    if sources_json_path.exists():
        try:
            existing = json.loads(sources_json_path.read_text(encoding="utf-8"))
            if not isinstance(existing, list):
                existing = [existing]
        except (json.JSONDecodeError, OSError):
            existing = []

    existing.append(record)

    tmp_path = sources_json_path.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(str(tmp_path), str(sources_json_path))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="3-stage knowledge retrieval. Outputs markdown to stdout."
    )
    parser.add_argument("--query", required=True, help="Free-text search query")
    parser.add_argument(
        "--platform",
        default="common",
        help="Target platform: 950-regbase | 910b-membase | common (default: common)",
    )
    parser.add_argument(
        "--filters",
        default=None,
        help='Optional JSON filters dict, e.g. {"types": ["pitfall"]}',
    )
    parser.add_argument(
        "--budget",
        type=int,
        default=8000,
        help="Approximate token budget for output (chars/3 estimate, default: 8000)",
    )
    parser.add_argument(
        "--expand-hops",
        type=int,
        default=1,
        dest="expand_hops",
        help="Number of relation hops to expand (default: 1)",
    )
    parser.add_argument(
        "--index-path",
        default="docs/knowledge/knowledge_index.json",
        help="Path to knowledge_index.json (default: docs/knowledge/knowledge_index.json)",
    )
    parser.add_argument(
        "--notes-base",
        default="docs/knowledge",
        help="Path to knowledge root (index paths are relative to this, default: docs/knowledge)",
    )
    parser.add_argument(
        "--sources-json",
        default=None,
        help="If set, append sources list as a record to this JSON file",
    )
    parser.add_argument(
        "--agent",
        default=None,
        help="Agent identifier to tag in sources-json record (optional)",
    )
    parser.add_argument(
        "--stage",
        choices=["1", "2", "3", "all"],
        default="all",
        help="Run only up to this stage (for debugging). Default: all",
    )
    parser.add_argument(
        "--output-mode",
        choices=["full", "candidates"],
        default="full",
        dest="output_mode",
        help=(
            "Output mode: 'full' (default) assembles markdown from top notes; "
            "'candidates' outputs a JSON list of candidates with summaries so the "
            "calling LLM can do intelligent reranking before reading notes in full."
        ),
    )
    args = parser.parse_args()

    # Resolve paths relative to cwd
    index_path = Path(args.index_path)
    notes_base = Path(args.notes_base)

    if not index_path.exists():
        print(f"ERROR: index file not found: {index_path}", file=sys.stderr)
        sys.exit(1)

    index = KnowledgeIndex.load(index_path)

    filters: Optional[dict] = None
    if args.filters:
        try:
            filters = json.loads(args.filters)
        except json.JSONDecodeError as e:
            print(f"ERROR: --filters is not valid JSON: {e}", file=sys.stderr)
            sys.exit(1)

    query_keywords = extract_query_keywords(text=args.query)

    # Stage 1
    candidates = stage1_filter(index, query_keywords, args.platform, filters)

    if args.stage == "1":
        for c in candidates:
            print(f"{c.note_id}\ttag_overlap={c.tag_overlap}\tis_pending={c.is_pending}")
        return

    # Stage 2
    ranked = stage2_rerank_simple(candidates, args.query)

    if args.stage == "2":
        for r in ranked:
            print(f"{r.note_id}\tscore={r.score:.2f}\tsource={r.source}\tis_pending={r.is_pending}")
        return

    # Candidates output mode: emit JSON list of ranked candidates (no Stage 3 needed).
    # The calling LLM reads summaries and picks which notes to load in full.
    if args.output_mode == "candidates":
        output = {
            "query": args.query,
            "platform": args.platform,
            "candidates": [
                {
                    "note_id": r.note_id,
                    "type": r.entry.type,
                    "platform": r.entry.platform,
                    "score": round(r.score, 2),
                    "summary": r.entry.summary or "",
                    "tags": r.entry.tags or [],
                    "path": r.entry.path,
                    "is_pending": r.is_pending,
                }
                for r in ranked
            ],
            "total_candidates": len(ranked),
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return

    # Stage 3 (default: all)
    markdown_str, sources = stage3_expand_and_fill(
        ranked, index, notes_base, args.budget, args.expand_hops
    )

    # Output markdown to stdout
    print(markdown_str)

    # Optionally append sources to JSON file
    if args.sources_json:
        sources_path = Path(args.sources_json)
        record = {
            "query": args.query,
            "platform": args.platform,
            "agent": args.agent,
            "sources": sources,
        }
        _append_sources_json(sources_path, record)
        print(f"\n<!-- sources written to {sources_path} -->", file=sys.stderr)


if __name__ == "__main__":
    main()
