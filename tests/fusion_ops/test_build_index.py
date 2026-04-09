"""Tests for build_index.py — knowledge index construction."""

import json
import sys
import tempfile
from pathlib import Path

# Allow running from project root or directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.fusion_ops.knowledge.build_index import (
    build_index,
    scan_notes,
    verify_index,
)


def _write_note(directory: Path, filename: str, content: str) -> Path:
    """Helper: write a markdown note file and return its path."""
    path = directory / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


SAMPLE_NOTE_A = """\
---
type: pitfall
platform: 950-regbase
verified: true
tags: [pitfall, alignment]
related_apis: [DataCopy]
---

## UB alignment must be 32 bytes

Content about alignment requirements.
"""

SAMPLE_NOTE_B = """\
---
note_id: kc_custom_id
type: knowledge_card
platform: 910b-membase
verified: false
tags: [tiling, membase]
patterns: [elementwise]
---

## Tiling strategy for elementwise ops

Some details here.
"""

SAMPLE_PENDING_NOTE = """\
---
type: pitfall
platform: common
verified: false
tags: [wip]
---

## Draft pitfall

Not yet reviewed.
"""


def test_scan_notes_finds_all_md():
    """scan_notes finds 2 regular notes + 1 pending note with correct is_pending flags."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)

        # Regular notes
        _write_note(root, "pitfalls/note_a.md", SAMPLE_NOTE_A)
        _write_note(root, "knowledge_cards/note_b.md", SAMPLE_NOTE_B)

        # Pending note inside _pending subdirectory
        _write_note(root, "_pending/draft_pitfall.md", SAMPLE_PENDING_NOTE)

        results = scan_notes(root)

        assert len(results) == 3, f"Expected 3 notes, got {len(results)}: {[r['rel_path'] for r in results]}"

        # Sort by rel_path string for stable assertions
        results.sort(key=lambda r: str(r["rel_path"]))

        pending_items = [r for r in results if r["is_pending"]]
        regular_items = [r for r in results if not r["is_pending"]]

        assert len(pending_items) == 1, f"Expected 1 pending note, got {len(pending_items)}"
        assert len(regular_items) == 2, f"Expected 2 regular notes, got {len(regular_items)}"

        # Verify the pending note is the draft one
        assert "draft_pitfall" in str(pending_items[0]["rel_path"])

        # Verify regular notes have correct frontmatter
        rel_paths = {str(r["rel_path"]) for r in regular_items}
        assert any("note_a" in p for p in rel_paths)
        assert any("note_b" in p for p in rel_paths)


def test_build_index_generates_ids_and_structure():
    """build_index creates correct note_id, type, tags, and related_apis."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)

        # Note A: no note_id in frontmatter → path-based generation
        _write_note(root, "pitfalls/note_a.md", SAMPLE_NOTE_A)

        # Note B: explicit note_id in frontmatter → should be preserved
        _write_note(root, "knowledge_cards/note_b.md", SAMPLE_NOTE_B)

        index = build_index(root, generate_summaries=True)

        assert len(index.notes) == 2

        # Note B has explicit note_id
        assert "kc_custom_id" in index.notes, f"Expected kc_custom_id in {list(index.notes.keys())}"
        entry_b = index.notes["kc_custom_id"]
        assert entry_b.type == "knowledge_card"
        assert entry_b.platform == "910b-membase"
        assert "tiling" in entry_b.tags
        assert entry_b.patterns == ["elementwise"]

        # Note A: type=pitfall → prefix "pit", stem "note_a" → "pit_note_a"
        assert "pit_note_a" in index.notes, f"Expected pit_note_a in {list(index.notes.keys())}"
        entry_a = index.notes["pit_note_a"]
        assert entry_a.type == "pitfall"
        assert entry_a.platform == "950-regbase"
        assert "alignment" in entry_a.tags
        assert "DataCopy" in entry_a.related_apis

        # generate_summaries=True should have extracted a summary for note_a
        assert entry_a.summary, "Expected auto-extracted summary for note_a"
        assert entry_a.auto_extracted is True


def test_build_index_verify_mode():
    """verify_index returns warnings for notes with missing summary."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)

        # Note without summary in frontmatter, no ## heading body
        no_summary_note = """\
---
type: pitfall
platform: 950-regbase
verified: false
tags: [pitfall]
---

Just some text without a heading.
"""
        _write_note(root, "pitfalls/no_summary.md", no_summary_note)

        # Build without generate_summaries so summary stays empty
        index = build_index(root, generate_summaries=False)

        assert len(index.notes) == 1
        note_id = list(index.notes.keys())[0]
        assert not index.notes[note_id].summary, "Summary should be empty"

        warnings = verify_index(index)

        # Should warn about missing summary
        summary_warnings = [w for w in warnings if "missing summary" in w]
        assert len(summary_warnings) >= 1, f"Expected missing summary warning, got: {warnings}"
