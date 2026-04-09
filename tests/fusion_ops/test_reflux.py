"""Tests for reflux.py — knowledge extraction from op_issues.json and debug reports."""

import json
import sys
import tempfile
from pathlib import Path

# Allow running from project root or directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.fusion_ops.knowledge.models import KnowledgeIndex, NoteEntry
from scripts.fusion_ops.knowledge.reflux import (
    CandidateEntry,
    deduplicate_against_index,
    extract_candidates_from_debug_report,
    extract_candidates_from_issues,
    route_and_write,
    run_reflux_from_op_dir,
)


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

BLOCKING_PITFALL_ISSUE = {
    "source": "cross_reviewer",
    "review_mode": "design_review",
    "severity": "blocking",
    "type": "pitfall_violation",
    "description": "尾部 tile uint8 输出对齐策略缺失：当尾部 tile 像素数 curTileN 不满足 C×curTileN 为 32B 倍数时，直接 DataCopy(GM←UB) 产生未对齐访问（P034）。",
    "pitfall_ref": "pitfalls_910b_membase.md — P034",
    "suggested_action": "tiling 阶段保证 tileN 满足 32B 对齐，或改用 DataCopyPad。",
}

API_ISSUE = {
    "source": "compile_debugger",
    "severity": "blocking",
    "type": "api_misuse",
    "description": "LocalTensor 的 SetValue 方法不接受 float 直接量，需通过 SetAtomicAdd 配合 pipe.InitBuffer 初始化。",
    "suggested_action": "将 tensor.SetValue(0.0f) 替换为正确的初始化方式。",
}

MINOR_PATTERN_ISSUE = {
    "source": "tester",
    "severity": "minor",
    "type": "performance_hint",
    "description": "Use double buffer strategy to overlap DMA and compute.",
    "suggested_action": "Enable double buffer via SetFlag.",
}


def _make_index_with_tags(note_id: str, tags: list, platform: str = "910b-membase") -> KnowledgeIndex:
    """Create a KnowledgeIndex with a single entry that has specific tags."""
    entry = NoteEntry(
        path=f"pitfalls/{platform}/{note_id}.md",
        type="pitfall",
        platform=platform,
        tags=tags,
        related_apis=[],
        patterns=[],
        summary="",
        verified=False,
        auto_extracted=True,
    )
    index = KnowledgeIndex()
    index.notes[note_id] = entry
    return index


# ---------------------------------------------------------------------------
# Test 1: extract_candidates_from_issues
# ---------------------------------------------------------------------------

def test_extract_from_op_issues():
    """A blocking pitfall_violation issue → type=pitfall, confidence=high."""
    issues = [BLOCKING_PITFALL_ISSUE]
    candidates = extract_candidates_from_issues(issues, "910b-membase", "permute")

    assert len(candidates) == 1
    cand = candidates[0]

    # Type classification: "pitfall_violation" contains "pitfall" → pitfall, high
    assert cand.type == "pitfall", f"Expected pitfall, got {cand.type!r}"
    assert cand.confidence == "high", f"Expected high, got {cand.confidence!r}"
    assert cand.platform == "910b-membase"

    # Title must be non-empty
    assert cand.title, "Title should not be empty"

    # Should extract at least one API name from description (DataCopy)
    assert any("DataCopy" in api for api in cand.related_apis), (
        f"Expected DataCopy in related_apis, got {cand.related_apis}"
    )

    # Body must contain the description text
    assert "DataCopy" in cand.body or "对齐" in cand.body, "Body should contain description content"

    # Source should mention op_issues.json or cross_reviewer
    assert "op_issues" in cand.source.lower() or "cross_reviewer" in cand.source.lower()


# ---------------------------------------------------------------------------
# Test 2: deduplicate_against_index
# ---------------------------------------------------------------------------

def test_deduplicate_finds_duplicate():
    """Candidate with same tags as existing note → returns DUPLICATE or UPDATE."""
    # Candidate has tags: [pitfall, 910b, blocking]
    # Index has entry with overlapping tags → should be DUPLICATE or UPDATE (not NEW)
    candidate = CandidateEntry(
        title="Alignment issue in DataCopy",
        type="pitfall",
        platform="910b-membase",
        tags=["pitfall", "910b", "blocking"],
        related_apis=["DataCopy"],
        confidence="high",
    )

    # Index entry with 3/4 matching keys → overlap ratio = 3/4 = 75% → DUPLICATE
    index = _make_index_with_tags(
        "pit_alignment",
        tags=["pitfall", "910b", "blocking"],  # 3 tags match exactly
        platform="910b-membase",
    )
    # candidate_keys = {"pitfall", "910b", "blocking", "DataCopy"} (4 items)
    # entry_keys = {"pitfall", "910b", "blocking"} (3 items)
    # overlap = 3, ratio = 3/4 = 0.75 → DUPLICATE
    result = deduplicate_against_index(candidate, index)
    assert result in ("DUPLICATE", "UPDATE"), (
        f"Expected DUPLICATE or UPDATE for highly overlapping entry, got {result!r}"
    )


# ---------------------------------------------------------------------------
# Test 3: route high confidence pitfall → notes/ (not _pending/)
# ---------------------------------------------------------------------------

def test_route_high_confidence_pitfall_to_notes():
    """high confidence + pitfall type → writes to notes/{platform}/, not _pending/."""
    candidate = CandidateEntry(
        title="Tail tile alignment gap in DataCopy output",
        type="pitfall",
        platform="910b-membase",
        tags=["pitfall", "alignment"],
        related_apis=["DataCopy"],
        confidence="high",
        body="## Title\n\nAlignment issue description.",
        source="test",
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        notes_dir = Path(tmpdir) / "notes"
        notes_dir.mkdir()

        out_path = route_and_write(candidate, notes_dir, "permute")

        # Must be inside notes/ not inside _pending/
        assert "_pending" not in str(out_path), (
            f"High-confidence pitfall should NOT go to _pending/, got: {out_path}"
        )
        assert out_path.exists(), f"Output file should exist at {out_path}"
        assert "pitfalls" in str(out_path), (
            f"Expected 'pitfalls' in path, got: {out_path}"
        )
        assert "910b-membase" in str(out_path), (
            f"Expected platform dir in path, got: {out_path}"
        )

        # Verify frontmatter is present in file
        content = out_path.read_text()
        assert content.startswith("---"), "File must start with YAML frontmatter"
        assert "verified: false" in content
        assert "auto_extracted: true" in content
        assert "confidence: high" in content
        assert "source_op: permute" in content


# ---------------------------------------------------------------------------
# Test 4: route low confidence → _pending/
# ---------------------------------------------------------------------------

def test_route_low_confidence_to_pending():
    """low confidence pattern → writes to _pending/."""
    candidate = CandidateEntry(
        title="Double buffer overlap strategy",
        type="pattern",
        platform="910b-membase",
        tags=["pattern", "performance"],
        related_apis=[],
        confidence="low",
        body="## Title\n\nUse double buffer to overlap DMA and compute.",
        source="test",
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        notes_dir = Path(tmpdir) / "notes"
        notes_dir.mkdir()

        out_path = route_and_write(candidate, notes_dir, "my_op")

        # Must be inside _pending/
        assert "_pending" in str(out_path), (
            f"Low-confidence pattern should go to _pending/, got: {out_path}"
        )
        assert out_path.exists(), f"Output file should exist at {out_path}"

        # Verify frontmatter
        content = out_path.read_text()
        assert content.startswith("---"), "File must start with YAML frontmatter"
        assert "confidence: low" in content
        assert "source_op: my_op" in content


# ---------------------------------------------------------------------------
# Test 5: extract_candidates_from_debug_report — basic section extraction
# ---------------------------------------------------------------------------

SAMPLE_DEBUG_REPORT = """\
# Debug Report: permute op

## 问题描述

编译报错 DataCopy 参数类型不匹配，期望 LocalTensor 得到 GlobalTensor。

## 原因分析

DataCopy 的 src 参数必须是 LocalTensor（UB 侧），不能直接传入 GlobalTensor。
调用方错误地传入了 GM 地址，违反了 Ascend C 内存模型约束。

## 修复方案

将 GM 数据先通过 DataCopy 拷贝到 LocalTensor，再传入后续 DataCopy 调用。
参考 VecAdd 算子的正确写法。

## 其他备注

此问题在 ascend950 regbase 模式下同样存在。
"""


def test_extract_from_debug_report():
    """extract_candidates_from_debug_report parses markdown sections correctly."""
    with tempfile.TemporaryDirectory() as tmpdir:
        report_path = Path(tmpdir) / "debug_report.md"
        report_path.write_text(SAMPLE_DEBUG_REPORT, encoding="utf-8")

        candidates = extract_candidates_from_debug_report(
            report_path, "910b-membase", "permute"
        )

    # Should produce at least 2 candidates (原因 → pitfall, 修复 → pattern)
    assert len(candidates) >= 2, (
        f"Expected at least 2 candidates, got {len(candidates)}: "
        f"{[c.title for c in candidates]}"
    )

    types = {c.type for c in candidates}
    assert "pitfall" in types, f"Expected a pitfall candidate; got types: {types}"
    assert "pattern" in types, f"Expected a pattern candidate; got types: {types}"

    # Pitfall candidate (原因分析 section) should be high confidence
    pitfall_cands = [c for c in candidates if c.type == "pitfall"]
    assert pitfall_cands[0].confidence == "high", (
        f"Pitfall from root-cause section should be high confidence, "
        f"got {pitfall_cands[0].confidence!r}"
    )

    # Should extract DataCopy as a related API
    all_apis = [api for c in candidates for api in c.related_apis]
    assert any("DataCopy" in api for api in all_apis), (
        f"Expected DataCopy in related_apis across all candidates; got {all_apis}"
    )

    # Platform must be preserved
    for c in candidates:
        assert c.platform == "910b-membase", (
            f"Platform mismatch: expected 910b-membase, got {c.platform!r}"
        )

    # Source should reference the report filename
    for c in candidates:
        assert "debug_report.md" in c.source, (
            f"Source should mention debug_report.md, got: {c.source!r}"
        )


def test_extract_from_debug_report_no_matching_sections():
    """Report with no matching section headers yields no (or low-confidence) candidates."""
    minimal_report = "# Notes\n\n## Background\n\nSome background text.\n"
    with tempfile.TemporaryDirectory() as tmpdir:
        report_path = Path(tmpdir) / "debug_report.md"
        report_path.write_text(minimal_report, encoding="utf-8")

        candidates = extract_candidates_from_debug_report(
            report_path, "950-regbase", "add"
        )

    # No matching keyword sections → 0 candidates (background is not a keyword)
    assert len(candidates) == 0, (
        f"Expected 0 candidates for non-matching sections, got {len(candidates)}"
    )


# ---------------------------------------------------------------------------
# Test 6: run_reflux_from_op_dir — combines op_issues + debug reports
# ---------------------------------------------------------------------------

def test_run_reflux_step_combines_sources():
    """run_reflux_from_op_dir processes op_issues.json AND debug_report.md together."""
    with tempfile.TemporaryDirectory() as tmpdir:
        op_dir = Path(tmpdir) / "op_output"
        op_dir.mkdir()
        notes_dir = Path(tmpdir) / "notes"
        notes_dir.mkdir()
        index_path = Path(tmpdir) / "knowledge_index.json"
        # No index file → starts fresh

        # Write op_issues.json with one blocking pitfall
        issues = [BLOCKING_PITFALL_ISSUE]
        (op_dir / "op_issues.json").write_text(
            json.dumps(issues, ensure_ascii=False), encoding="utf-8"
        )

        # Write debug_report.md with root-cause section
        debug_md = (
            "# Debug Report\n\n"
            "## 原因\n\n"
            "DataCopyPad 的 blockLen 必须为 32 字节的倍数，否则产生总线错误。\n\n"
            "## 修复\n\n"
            "改用 Ceil32(n) 对齐后再调用 DataCopyPad。\n"
        )
        (op_dir / "debug_report.md").write_text(debug_md, encoding="utf-8")

        results = run_reflux_from_op_dir(
            op_dir=op_dir,
            platform="910b-membase",
            op_name="permute",
            index_path=index_path,
            notes_dir=notes_dir,
        )

        # Must have results from both sources
        assert len(results) >= 2, (
            f"Expected at least 2 results (one per source), got {len(results)}: {results}"
        )

        source_files = {r.get("source_file") for r in results}
        assert "op_issues.json" in source_files, (
            f"Expected op_issues.json in source_files; got {source_files}"
        )
        assert "debug_report.md" in source_files, (
            f"Expected debug_report.md in source_files; got {source_files}"
        )

        # All written results must have an existing output file
        for r in results:
            if not r.get("skipped") and r.get("path"):
                assert Path(r["path"]).exists(), (
                    f"Expected written file to exist: {r['path']}"
                )


def test_run_reflux_from_op_dir_missing_sources():
    """run_reflux_from_op_dir with empty directory returns empty results."""
    with tempfile.TemporaryDirectory() as tmpdir:
        op_dir = Path(tmpdir) / "empty_op"
        op_dir.mkdir()
        notes_dir = Path(tmpdir) / "notes"
        notes_dir.mkdir()
        index_path = Path(tmpdir) / "knowledge_index.json"

        results = run_reflux_from_op_dir(
            op_dir=op_dir,
            platform="950-regbase",
            op_name="add",
            index_path=index_path,
            notes_dir=notes_dir,
        )

    assert results == [], f"Expected [] for empty op dir, got {results}"
