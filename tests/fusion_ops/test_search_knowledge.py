#!/usr/bin/env python3
"""Tests for scripts/fusion_ops/knowledge/search_knowledge.py

Uses in-memory test index (no file I/O for the index itself).
"""

import sys
from pathlib import Path

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.fusion_ops.knowledge.models import KnowledgeIndex, NoteEntry, Relation
from scripts.fusion_ops.knowledge.search_knowledge import (
    SearchResult,
    RankedResult,
    stage1_filter,
    stage2_rerank_simple,
)


# ---------------------------------------------------------------------------
# Helper: build a minimal in-memory index
# ---------------------------------------------------------------------------

def _make_index(notes: dict[str, dict], relations: list[dict] | None = None) -> KnowledgeIndex:
    """Build a KnowledgeIndex from plain dicts (no file I/O)."""
    note_entries: dict[str, NoteEntry] = {}
    for note_id, data in notes.items():
        note_entries[note_id] = NoteEntry(
            path=data.get("path", f"pitfalls/{note_id}.md"),
            type=data.get("type", "pitfall"),
            platform=data.get("platform", "common"),
            tags=data.get("tags", []),
            related_apis=data.get("related_apis", []),
            patterns=data.get("patterns", []),
            summary=data.get("summary", ""),
            verified=data.get("verified", False),
            auto_extracted=data.get("auto_extracted", False),
        )

    relation_objs: list[Relation] = []
    for rel in (relations or []):
        relation_objs.append(Relation(
            from_id=rel["from"],
            to_id=rel["to"],
            type=rel["type"],
            reason=rel.get("reason", ""),
        ))

    return KnowledgeIndex(version=1, updated_at="", notes=note_entries, relations=relation_objs)


# ---------------------------------------------------------------------------
# Test 1: Platform filter — 910b query must not return 950 notes, but must return "common"
# ---------------------------------------------------------------------------

def test_stage1_platform_filter():
    """910b query returns 910b notes + common notes, but NOT 950 notes."""
    index = _make_index({
        "note_910b": {
            "path": "pitfalls/910b-membase/note_910b.md",
            "platform": "910b-membase",
            "tags": ["reduce", "ReduceMax"],
            "summary": "ReduceMax pitfall on 910b",
        },
        "note_950": {
            "path": "pitfalls/950-regbase/note_950.md",
            "platform": "950-regbase",
            "tags": ["reduce", "ReduceMax"],
            "summary": "ReduceMax on 950",
        },
        "note_common": {
            "path": "pitfalls/common/note_common.md",
            "platform": "common",
            "tags": ["reduce", "ReduceMax"],
            "summary": "ReduceMax general pattern",
        },
    })

    query_keywords = {"reduce", "ReduceMax"}
    results = stage1_filter(index, query_keywords, platform="910b-membase")
    result_ids = {r.note_id for r in results}

    assert "note_910b" in result_ids, "910b note should be returned for 910b query"
    assert "note_common" in result_ids, "common note should be returned for 910b query"
    assert "note_950" not in result_ids, "950 note must NOT be returned for 910b query"


# ---------------------------------------------------------------------------
# Test 2: Tag matching — keyword overlap returns matching notes
# ---------------------------------------------------------------------------

def test_stage1_tag_matching():
    """Notes whose tags/related_apis overlap with query keywords are returned and sorted by overlap."""
    index = _make_index({
        "high_overlap": {
            "platform": "910b-membase",
            "tags": ["double_buffer", "TQue", "pipeline", "MTE2"],
            "related_apis": ["AllocTensor", "DeQue", "EnQue"],
            "summary": "Double buffer pattern",
        },
        "low_overlap": {
            "platform": "910b-membase",
            "tags": ["double_buffer"],
            "related_apis": [],
            "summary": "Basic double buffer",
        },
        "no_overlap": {
            "platform": "910b-membase",
            "tags": ["cast", "fp16"],
            "related_apis": ["Cast"],
            "summary": "Cast operation",
        },
    })

    # Query matches double_buffer, TQue, EnQue, DeQue
    query_keywords = {"double_buffer", "TQue", "EnQue", "DeQue"}
    results = stage1_filter(index, query_keywords, platform="910b-membase")
    result_ids = [r.note_id for r in results]

    # high_overlap and low_overlap should be returned
    assert "high_overlap" in result_ids, "high_overlap note should be returned"
    assert "low_overlap" in result_ids, "low_overlap note should be returned"
    # no_overlap should not be returned (no keyword intersection)
    assert "no_overlap" not in result_ids, "no_overlap note should not be returned"

    # high_overlap should come before low_overlap (higher tag_overlap)
    assert result_ids.index("high_overlap") < result_ids.index("low_overlap"), (
        "high_overlap note should rank before low_overlap due to higher tag_overlap"
    )

    # Verify tag_overlap counts
    overlap_map = {r.note_id: r.tag_overlap for r in results}
    assert overlap_map["high_overlap"] > overlap_map["low_overlap"], (
        f"high_overlap ({overlap_map['high_overlap']}) should have higher overlap "
        f"than low_overlap ({overlap_map['low_overlap']})"
    )


# ---------------------------------------------------------------------------
# Test 3: _pending/ notes are included but marked is_pending=True
# ---------------------------------------------------------------------------

def test_stage1_pending_included_but_marked():
    """_pending/ notes appear in results with is_pending=True."""
    index = _make_index({
        "regular_note": {
            "path": "pitfalls/910b-membase/regular.md",
            "platform": "910b-membase",
            "tags": ["ReduceMax", "workBuf"],
            "summary": "ReduceMax pitfall",
        },
        "pending_note": {
            "path": "_pending/draft_reducemax.md",
            "platform": "910b-membase",
            "tags": ["ReduceMax", "workBuf"],
            "summary": "Draft ReduceMax note",
        },
    })

    query_keywords = {"ReduceMax", "workBuf"}
    results = stage1_filter(index, query_keywords, platform="910b-membase")

    result_map = {r.note_id: r for r in results}

    assert "pending_note" in result_map, "_pending/ note should be included in results"
    assert "regular_note" in result_map, "Regular note should be included in results"

    assert result_map["pending_note"].is_pending is True, (
        "_pending/ note must have is_pending=True"
    )
    assert result_map["regular_note"].is_pending is False, (
        "Regular note must have is_pending=False"
    )

    # After stage2 rerank, pending note should have a lower score than regular note
    # (both have same tag_overlap, but pending gets -0.5 penalty)
    ranked = stage2_rerank_simple(results, query="ReduceMax workBuf")
    ranked_map = {r.note_id: r for r in ranked}

    assert "pending_note" in ranked_map, "pending_note should survive reranking"
    assert ranked_map["pending_note"].score < ranked_map["regular_note"].score, (
        f"pending_note score ({ranked_map['pending_note'].score}) should be less than "
        f"regular_note score ({ranked_map['regular_note'].score}) due to -0.5 penalty"
    )
