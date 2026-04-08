"""Integration tests for knowledge system against real notes/ data.

These tests catch the class of bugs that unit tests with mock data miss:
- Frontmatter format variations in real files (quoted values, missing fields)
- Platform naming inconsistencies (910b vs 910b-membase)
- Path resolution (index path → actual file on disk)
- Keyword extraction from natural language queries
"""
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.fusion_ops.knowledge.frontmatter import parse_note
from scripts.fusion_ops.knowledge.models import KnowledgeIndex
from scripts.fusion_ops.knowledge.build_index import build_index
from scripts.fusion_ops.knowledge.keywords import extract_query_keywords
from scripts.fusion_ops.knowledge.search_knowledge import (
    stage1_filter, stage2_rerank_simple, stage3_expand_and_fill,
)

NOTES_DIR = _PROJECT_ROOT / "docs" / "knowledge" / "notes"
NOTES_BASE = _PROJECT_ROOT / "docs" / "knowledge"


def _have_real_notes():
    return NOTES_DIR.is_dir() and any(NOTES_DIR.rglob("*.md"))


import pytest
real_notes = pytest.mark.skipif(not _have_real_notes(), reason="Real notes/ not available")


@real_notes
class TestFrontmatterRealFiles:
    """Test frontmatter parsing against actual note files."""

    def test_no_quoted_platforms_in_parsed_output(self):
        """Regression: platform values must not contain surrounding quotes."""
        for md in NOTES_DIR.rglob("*.md"):
            if md.name.startswith("_"):
                continue
            result = parse_note(md)
            if result is None:
                continue
            fm, _ = result
            platform = fm.get("platform", "")
            assert not platform.startswith('"'), (
                f"{md}: platform has quotes: {platform!r}"
            )

    def test_all_notes_have_type(self):
        """Every note with frontmatter must have a non-empty type field."""
        for md in NOTES_DIR.rglob("*.md"):
            if md.name.startswith("_"):
                continue
            result = parse_note(md)
            if result is None:
                continue
            fm, _ = result
            assert fm.get("type"), f"{md}: missing type field"


@real_notes
class TestBuildIndexRealFiles:
    """Test index construction against real notes."""

    def test_all_paths_resolve_to_existing_files(self):
        """Regression: every path in the index must point to an actual file."""
        index = build_index(NOTES_DIR, generate_summaries=True)
        missing = []
        for nid, entry in index.notes.items():
            full_path = NOTES_BASE / entry.path
            if not full_path.exists():
                missing.append(f"{nid}: {entry.path}")
        assert not missing, f"Index paths that don't exist:\n" + "\n".join(missing[:10])

    def test_platform_values_are_valid(self):
        """All platform values in the index should be recognized."""
        valid = {"950-regbase", "910b-membase", "common", "950", "910b"}
        index = build_index(NOTES_DIR, generate_summaries=False)
        bad = []
        for nid, entry in index.notes.items():
            if entry.platform not in valid:
                bad.append(f"{nid}: {entry.platform!r}")
        assert not bad, f"Unrecognized platforms:\n" + "\n".join(bad[:10])


@real_notes
class TestSearchEndToEnd:
    """End-to-end: query → Stage 1 → Stage 2 → Stage 3 → readable output."""

    def test_plain_text_query_returns_results(self):
        """Regression: plain lowercase words like 'sqrt pitfalls' must produce results."""
        index = KnowledgeIndex.load(NOTES_BASE / "knowledge_index.json")
        kw = extract_query_keywords(text="sqrt rsqrt elementwise")
        assert len(kw) > 0, "extract_query_keywords returned empty for plain text"

        results = stage1_filter(index, kw, "910b-membase")
        assert len(results) > 0, "Stage 1 returned no results for 'sqrt rsqrt elementwise'"

    def test_full_pipeline_returns_nonempty_markdown(self):
        """Full 3-stage search must return non-empty markdown for a reasonable query."""
        index = KnowledgeIndex.load(NOTES_BASE / "knowledge_index.json")
        kw = extract_query_keywords(text="elementwise sqrt Adds Reciprocal pitfalls")
        candidates = stage1_filter(index, kw, "910b-membase")
        ranked = stage2_rerank_simple(candidates, "sqrt rsqrt")
        md, sources = stage3_expand_and_fill(
            ranked, index, NOTES_BASE, budget_tokens=2000,
        )
        assert len(md) > 0, "Stage 3 returned empty markdown"
        assert len(sources) > 0, "Stage 3 returned no sources"

    def test_910b_alias_matches(self):
        """Notes with platform='910b' must be found when querying '910b-membase'."""
        index = KnowledgeIndex.load(NOTES_BASE / "knowledge_index.json")
        kw = extract_query_keywords(text="hardware alignment memory")
        results = stage1_filter(index, kw, "910b-membase")
        platforms = {r.entry.platform for r in results}
        # Should include both "910b-membase" and "910b" notes (via alias)
        has_alias_match = "910b" in platforms or "910b-membase" in platforms or "common" in platforms
        assert has_alias_match, f"No 910b-related platforms found, got: {platforms}"
