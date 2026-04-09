"""Tests for frontmatter parsing."""
import tempfile
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.fusion_ops.knowledge.frontmatter import parse_note


def test_parse_knowledge_card():
    md = """\
---
type: knowledge_card
platform: 950-regbase
verified: true
patterns: [reduction, tiling]
tags: [ReduceMax, work_buffer]
related_apis: [ReduceMax, Add]
related_notes: [pit_reduce_align]
---

## Reduction optimization

Some content here.
"""
    with tempfile.NamedTemporaryFile(suffix=".md", mode="w", delete=False) as f:
        f.write(md)
        path = Path(f.name)
    fm, body = parse_note(path)
    assert fm["type"] == "knowledge_card"
    assert fm["platform"] == "950-regbase"
    assert fm["patterns"] == ["reduction", "tiling"]
    assert fm["tags"] == ["ReduceMax", "work_buffer"]
    assert fm["related_apis"] == ["ReduceMax", "Add"]
    assert "Reduction optimization" in body
    path.unlink()


def test_parse_missing_optional_fields():
    md = """\
---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
---

## Some pitfall
"""
    with tempfile.NamedTemporaryFile(suffix=".md", mode="w", delete=False) as f:
        f.write(md)
        path = Path(f.name)
    fm, body = parse_note(path)
    assert fm["type"] == "pitfall"
    assert fm["related_apis"] == []
    assert fm["patterns"] == []
    assert fm["related_notes"] == []
    assert fm["note_id"] == ""
    path.unlink()


def test_parse_no_frontmatter_returns_none():
    md = "# Just a plain markdown file\nNo frontmatter."
    with tempfile.NamedTemporaryFile(suffix=".md", mode="w", delete=False) as f:
        f.write(md)
        path = Path(f.name)
    result = parse_note(path)
    assert result is None
    path.unlink()


def test_parse_note_id_field():
    md = """\
---
note_id: pit_custom_test
type: pitfall
platform: 950-regbase
verified: false
---

## Test
"""
    with tempfile.NamedTemporaryFile(suffix=".md", mode="w", delete=False) as f:
        f.write(md)
        path = Path(f.name)
    fm, body = parse_note(path)
    assert fm["note_id"] == "pit_custom_test"
    path.unlink()
