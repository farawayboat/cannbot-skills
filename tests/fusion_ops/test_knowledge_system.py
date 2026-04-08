"""System-level tests for the knowledge memory system.

Tests the full lifecycle: reflux → index rebuild → search → verify.
Also covers edge cases, idempotency, and quality checks.
"""
import json
import sys
import tempfile
import shutil
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_PROJECT_ROOT))

import pytest
from scripts.fusion_ops.knowledge.models import KnowledgeIndex, NoteEntry
from scripts.fusion_ops.knowledge.frontmatter import parse_note
from scripts.fusion_ops.knowledge.build_index import build_index, scan_notes
from scripts.fusion_ops.knowledge.keywords import extract_query_keywords
from scripts.fusion_ops.knowledge.search_knowledge import (
    stage1_filter, stage2_rerank_simple, stage3_expand_and_fill,
)
from scripts.fusion_ops.knowledge.reflux import (
    extract_candidates_from_issues, deduplicate_against_index,
    route_and_write, CandidateEntry,
)

NOTES_DIR = _PROJECT_ROOT / "docs" / "knowledge" / "notes"
NOTES_BASE = _PROJECT_ROOT / "docs" / "knowledge"
INDEX_PATH = NOTES_BASE / "knowledge_index.json"

_have_real = NOTES_DIR.is_dir() and INDEX_PATH.exists()
real_notes = pytest.mark.skipif(not _have_real, reason="Real notes/ not available")


# ============================================================
# 1. Reflux with realistic op_issues.json
# ============================================================

class TestRefluxRealistic:
    """Test reflux against realistic issue data."""

    SAMPLE_ISSUES = [
        {
            "source": "compile_debugger",
            "review_mode": "compile_fix",
            "severity": "blocking",
            "type": "pitfall_violation",
            "description": "DataCopy 搬运 int8 数据时未按 32B 对齐，导致数据末尾错误。"
                           "需要 AlignUp(count, 32) 对齐后再搬运。",
            "pitfall_ref": "P001",
            "suggested_action": "使用 AlignUp 对 count 做 32B 向上对齐",
        },
        {
            "source": "precision_debugger",
            "severity": "warning",
            "type": "api_issue",
            "description": "Reciprocal API 在输入接近 0 时精度损失严重，"
                           "建议改用 Div(ones, x) 获得更好精度。",
            "suggested_action": "将 Reciprocal(dst, src) 替换为 Duplicate(ones, 1.0f) + Div(dst, ones, src)",
        },
        {
            "source": "cross_reviewer",
            "severity": "info",
            "type": "observation",
            "description": "该算子使用了双缓冲但 UB 利用率仅 40%，可以考虑增大 tile size",
            "suggested_action": "调整 tiling 参数",
        },
    ]

    def test_extract_produces_correct_types(self):
        candidates = extract_candidates_from_issues(
            self.SAMPLE_ISSUES, platform="910b-membase", op_name="TestOp"
        )
        assert len(candidates) == 3
        # pitfall_violation → pitfall, high
        assert candidates[0].type == "pitfall"
        assert candidates[0].confidence == "high"
        # api_issue → api_behavior, high
        assert candidates[1].type == "api_behavior"
        assert candidates[1].confidence == "high"
        # observation → pattern, low
        assert candidates[2].type == "pattern"
        assert candidates[2].confidence == "low"

    def test_extract_captures_api_names(self):
        candidates = extract_candidates_from_issues(
            self.SAMPLE_ISSUES, platform="910b-membase", op_name="TestOp"
        )
        # Should capture DataCopy, AlignUp from first issue
        assert "DataCopy" in candidates[0].related_apis or "DataCopy" in candidates[0].tags
        # Should capture Reciprocal from second issue
        apis_or_tags = set(candidates[1].related_apis + candidates[1].tags)
        assert "Reciprocal" in apis_or_tags or "Div" in apis_or_tags

    def test_routing_matches_spec_rules(self):
        """Verify routing rules from spec §4.3."""
        with tempfile.TemporaryDirectory() as tmpdir:
            notes_dir = Path(tmpdir)
            (notes_dir / "pitfalls" / "910b-membase").mkdir(parents=True)
            (notes_dir / "api" / "910b-membase").mkdir(parents=True)
            (notes_dir / "_pending").mkdir()

            candidates = extract_candidates_from_issues(
                self.SAMPLE_ISSUES, platform="910b-membase", op_name="TestOp"
            )
            paths = []
            for c in candidates:
                p = route_and_write(c, notes_dir, op_name="TestOp")
                paths.append(str(p))

            # high/pitfall → notes/pitfalls/
            assert "pitfalls" in paths[0]
            assert "_pending" not in paths[0]
            # high/api_behavior → notes/api/
            assert "api" in paths[1]
            assert "_pending" not in paths[1]
            # low/pattern → _pending/
            assert "_pending" in paths[2]

    def test_written_notes_have_valid_frontmatter(self):
        """Written notes must be parseable with correct fields."""
        with tempfile.TemporaryDirectory() as tmpdir:
            notes_dir = Path(tmpdir)
            (notes_dir / "pitfalls" / "910b-membase").mkdir(parents=True)
            (notes_dir / "_pending").mkdir()

            candidates = extract_candidates_from_issues(
                self.SAMPLE_ISSUES[:1], platform="910b-membase", op_name="TestOp"
            )
            path = route_and_write(candidates[0], notes_dir, op_name="TestOp")

            result = parse_note(path)
            assert result is not None
            fm, body = result
            assert fm["auto_extracted"] is True
            assert fm["verified"] is False
            assert fm["platform"] == "910b-membase"
            assert fm["source_op"] == "TestOp"
            assert len(body) > 0


# ============================================================
# 2. Reflux → Index → Search closed loop
# ============================================================

class TestRefluxSearchLoop:
    """Test the full cycle: reflux writes note → index rebuilt → search finds it."""

    def test_refluxed_note_is_searchable(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            notes_dir = Path(tmpdir)
            (notes_dir / "pitfalls" / "950-regbase").mkdir(parents=True)
            (notes_dir / "_pending").mkdir()

            # Step 1: Write a note via reflux
            candidate = CandidateEntry(
                title="Vec::Adds 不支持 int8 标量加法",
                type="pitfall",
                platform="950-regbase",
                tags=["Adds", "int8", "scalar"],
                related_apis=["Adds"],
                confidence="high",
                body="Vec::Adds 在 ascend950 上不支持 int8 类型的标量加法操作。"
                     "需要先 Cast 到 fp16 再做 Adds。",
                source="compile_debugger",
            )
            route_and_write(candidate, notes_dir, op_name="TestOp")

            # Step 2: Build index from this notes dir
            index = build_index(notes_dir, generate_summaries=True)
            assert len(index.notes) >= 1

            # Step 3: Search for the new knowledge
            kw = extract_query_keywords(text="Adds int8 scalar")
            results = stage1_filter(index, kw, "950-regbase")
            note_ids = [r.note_id for r in results]
            # Should find the newly written note
            assert len(results) > 0, f"Refluxed note not found. Index notes: {list(index.notes.keys())}"

    def test_duplicate_detection_works_after_indexing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            notes_dir = Path(tmpdir)
            (notes_dir / "pitfalls" / "950-regbase").mkdir(parents=True)
            (notes_dir / "_pending").mkdir()

            # Write first note
            c1 = CandidateEntry(
                title="DataCopy int8 alignment",
                type="pitfall", platform="950-regbase",
                tags=["DataCopy", "int8", "alignment"],
                related_apis=["DataCopy"],
                confidence="high",
                body="DataCopy requires 32B alignment for int8.",
                source="debugger",
            )
            route_and_write(c1, notes_dir, op_name="Op1")

            # Build index
            index = build_index(notes_dir, generate_summaries=True)

            # Try to add a duplicate
            c2 = CandidateEntry(
                title="DataCopy int8 must be aligned",
                type="pitfall", platform="950-regbase",
                tags=["DataCopy", "int8", "alignment"],
                related_apis=["DataCopy"],
                confidence="high",
                body="DataCopy needs 32B aligned for int8 data.",
                source="debugger",
            )
            decision = deduplicate_against_index(c2, index)
            assert decision in ("DUPLICATE", "UPDATE"), f"Expected duplicate, got {decision}"


# ============================================================
# 3. Index idempotency
# ============================================================

@real_notes
class TestIndexIdempotency:
    """Building the index twice should produce identical results."""

    def test_double_build_same_result(self):
        idx1 = build_index(NOTES_DIR, generate_summaries=True)
        idx2 = build_index(NOTES_DIR, generate_summaries=True)

        assert set(idx1.notes.keys()) == set(idx2.notes.keys()), "Note IDs differ between builds"
        for nid in idx1.notes:
            e1, e2 = idx1.notes[nid], idx2.notes[nid]
            assert e1.path == e2.path, f"{nid}: path differs"
            assert e1.type == e2.type, f"{nid}: type differs"
            assert e1.platform == e2.platform, f"{nid}: platform differs"
            assert e1.tags == e2.tags, f"{nid}: tags differ"

    def test_note_count_stable(self):
        idx1 = build_index(NOTES_DIR, generate_summaries=False)
        idx2 = build_index(NOTES_DIR, generate_summaries=False)
        assert len(idx1.notes) == len(idx2.notes)


# ============================================================
# 4. Search edge cases
# ============================================================

@real_notes
class TestSearchEdgeCases:
    """Edge cases that might break the search pipeline."""

    def _search(self, query, platform="910b-membase", budget=2000):
        idx = KnowledgeIndex.load(INDEX_PATH)
        kw = extract_query_keywords(text=query)
        candidates = stage1_filter(idx, kw, platform)
        ranked = stage2_rerank_simple(candidates, query)
        md, sources = stage3_expand_and_fill(ranked, idx, NOTES_BASE, budget_tokens=budget)
        return kw, candidates, sources, md

    def test_empty_query(self):
        kw, candidates, sources, md = self._search("")
        assert len(kw) == 0
        assert len(candidates) == 0

    def test_single_char_query(self):
        """Single char shouldn't crash (min word length is 3)."""
        kw, candidates, sources, md = self._search("x")
        # Might return 0 results but should not crash

    def test_very_long_query(self):
        query = " ".join(["ReduceSum", "DataCopy", "Cast", "Adds"] * 50)
        kw, candidates, sources, md = self._search(query)
        assert len(candidates) > 0  # Should still work

    def test_chinese_only_query(self):
        kw, candidates, sources, md = self._search("归约操作 向量化 内存对齐")
        assert len(kw) > 0, "Chinese keywords should be extracted"

    def test_special_characters_dont_crash(self):
        kw, candidates, sources, md = self._search("Vec::Add() + pipe.barrier<PIPE_V>()")
        # Should not crash, may or may not return results

    def test_nonexistent_platform(self):
        kw, candidates, sources, md = self._search("sqrt", platform="nonexistent-platform")
        # common notes should still show up
        platforms = {s.get("note_id", "").split("_")[0] for s in sources}
        # Should not crash at minimum

    def test_zero_budget(self):
        """Budget=0 should return at least 1 note (the always-include-first rule)."""
        kw, candidates, sources, md = self._search("ReduceSum reduction", budget=0)
        # stage3 includes at least one note even if budget is 0
        if candidates:
            assert len(sources) >= 1

    def test_cross_platform_isolation(self):
        """950 query should not return 910b-only notes in Stage 1."""
        _, candidates_950, _, _ = self._search("Cast alignment", platform="950-regbase")
        ids_950 = {r.note_id for r in candidates_950}

        _, candidates_910b, _, _ = self._search("Cast alignment", platform="910b-membase")
        ids_910b = {r.note_id for r in candidates_910b}

        # There should be some platform-specific notes that don't overlap
        only_950 = ids_950 - ids_910b
        only_910b = ids_910b - ids_950
        # At least one side should have exclusive notes (common notes appear in both)
        assert len(only_950) > 0 or len(only_910b) > 0, \
            "No platform isolation detected — all notes appear in both platforms"


# ============================================================
# 5. Quality: known operator scenarios
# ============================================================

@real_notes
class TestSearchQuality:
    """Verify search returns relevant results for known operator patterns."""

    def _top_n_ids(self, query, platform, n=10):
        idx = KnowledgeIndex.load(INDEX_PATH)
        kw = extract_query_keywords(text=query)
        candidates = stage1_filter(idx, kw, platform)
        ranked = stage2_rerank_simple(candidates, query)
        return [r.note_id for r in ranked[:n]]

    def test_reduction_query_finds_reduction_cards(self):
        top10 = self._top_n_ids("ReduceSum ReduceMax reduction work_buffer", "910b-membase")
        has_reduction = any("reduc" in nid.lower() for nid in top10)
        assert has_reduction, f"No reduction note in top-10: {top10}"

    def test_elementwise_query_finds_template(self):
        top10 = self._top_n_ids("elementwise Adds Muls Cast", "910b-membase")
        has_elewise = any("elewise" in nid.lower() or "element" in nid.lower() for nid in top10)
        assert has_elewise, f"No elementwise note in top-10: {top10}"

    def test_sqrt_query_finds_api(self):
        top10 = self._top_n_ids("Sqrt Reciprocal math", "910b-membase")
        has_sqrt = any("sqrt" in nid.lower() or "reciprocal" in nid.lower() for nid in top10)
        assert has_sqrt, f"No sqrt/reciprocal note in top-10: {top10}"

    def test_pitfall_query_finds_pitfalls(self):
        top10 = self._top_n_ids("pitfall Cast bf16 alignment 对齐", "910b-membase")
        has_pitfall = any("pit" in nid.lower() for nid in top10)
        assert has_pitfall, f"No pitfall note in top-10: {top10}"

    def test_tiling_query_finds_tiling_cards(self):
        top10 = self._top_n_ids("tiling strategy UB buffer tile 切分", "910b-membase")
        has_tiling = any("tiling" in nid.lower() for nid in top10)
        assert has_tiling, f"No tiling note in top-10: {top10}"

    def test_double_buffer_query_finds_db_card(self):
        top10 = self._top_n_ids("double buffer 双缓冲 TQue EnQue DeQue", "910b-membase")
        has_db = any("double_buffer" in nid.lower() or "tque" in nid.lower() for nid in top10)
        assert has_db, f"No double_buffer note in top-10: {top10}"
