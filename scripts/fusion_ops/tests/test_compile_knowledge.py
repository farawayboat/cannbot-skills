#!/usr/bin/env python3
"""Tests for compile_knowledge.py — knowledge_card and operator_card support.

Run as:
  python scripts/fusion_ops/tests/test_compile_knowledge.py
  pytest scripts/fusion_ops/tests/test_compile_knowledge.py
"""

import sys
import tempfile
from pathlib import Path

# Allow importing from the parent directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from compile_knowledge import (
    parse_list_value,
    load_patterns_vocab,
    group_notes,
    get_output_filename,
    compile_notes,
    parse_frontmatter,
    build_compiled_content,
    AUTO_HEADER,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_note(tmpdir: Path, subpath: str, content: str) -> Path:
    """Write a note file at tmpdir/subpath, creating parent dirs as needed."""
    path = tmpdir / subpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _make_patterns_yaml(tmpdir: Path, patterns: list[str]) -> Path:
    """Write a _patterns.yaml file in knowledge_cards/."""
    kc_dir = tmpdir / "knowledge_cards"
    kc_dir.mkdir(parents=True, exist_ok=True)
    lines = ["patterns:"]
    for p in patterns:
        lines.append(f"  - {p}")
    path = kc_dir / "_patterns.yaml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# parse_list_value tests
# ---------------------------------------------------------------------------

def test_parse_list_value_bracket_syntax():
    result = parse_list_value("[a, b, c]")
    assert result == ["a", "b", "c"], f"Expected ['a', 'b', 'c'], got {result}"


def test_parse_list_value_single():
    result = parse_list_value("reduction")
    assert result == ["reduction"], f"Expected ['reduction'], got {result}"


def test_parse_list_value_empty_brackets():
    result = parse_list_value("[]")
    assert result == [], f"Expected [], got {result}"


def test_parse_list_value_quoted():
    result = parse_list_value('["a", "b"]')
    assert result == ["a", "b"], f"Expected ['a', 'b'], got {result}"


def test_parse_list_value_single_quoted():
    result = parse_list_value("['a', 'b']")
    assert result == ["a", "b"], f"Expected ['a', 'b'], got {result}"


# ---------------------------------------------------------------------------
# Frontmatter parsing with patterns field
# ---------------------------------------------------------------------------

def test_frontmatter_with_patterns():
    text = """\
---
type: knowledge_card
platform: 950-regbase
verified: true
patterns: [reduction, double_buffer]
---
Body text here.
"""
    fields, body = parse_frontmatter(text)
    assert fields["type"] == "knowledge_card"
    assert fields["platform"] == "950-regbase"
    assert fields["verified"] == "true"
    assert fields["patterns"] == "[reduction, double_buffer]"
    assert "Body text here." in body


# ---------------------------------------------------------------------------
# load_patterns_vocab tests
# ---------------------------------------------------------------------------

def test_load_patterns_vocab():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        _make_patterns_yaml(tmpdir, ["reduction", "double_buffer", "tiling"])
        vocab = load_patterns_vocab(tmpdir)
        assert "reduction" in vocab
        assert "double_buffer" in vocab
        assert "tiling" in vocab
        assert len(vocab) == 3


def test_load_patterns_vocab_missing_file():
    with tempfile.TemporaryDirectory() as tmpdir:
        vocab = load_patterns_vocab(Path(tmpdir))
        assert vocab == set()


# ---------------------------------------------------------------------------
# knowledge_card end-to-end compilation test
# ---------------------------------------------------------------------------

CARD_TEMPLATE = """\
---
type: knowledge_card
platform: 950-regbase
verified: {verified}
patterns: {patterns}
---
{body}
"""


def test_knowledge_card_compile_end_to_end():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        output_dir = tmpdir / "compiled"

        # Set up patterns vocabulary
        _make_patterns_yaml(tmpdir, ["reduction", "double_buffer"])

        kc_dir = tmpdir / "knowledge_cards"

        # Card 1: verified, tagged [reduction, double_buffer]
        _make_note(
            tmpdir,
            "knowledge_cards/card_both.md",
            CARD_TEMPLATE.format(
                verified="true",
                patterns="[reduction, double_buffer]",
                body="Card both content.",
            ),
        )

        # Card 2: verified, tagged [reduction] only
        _make_note(
            tmpdir,
            "knowledge_cards/card_reduction.md",
            CARD_TEMPLATE.format(
                verified="true",
                patterns="[reduction]",
                body="Card reduction only content.",
            ),
        )

        # Card 3: unverified — knowledge_cards compile regardless of verified status
        _make_note(
            tmpdir,
            "knowledge_cards/card_unverified.md",
            CARD_TEMPLATE.format(
                verified="false",
                patterns="[reduction]",
                body="Card unverified content.",
            ),
        )

        compile_notes(tmpdir, output_dir, dry_run=False)

        # reduction file should contain ALL 3 cards (verified status ignored for knowledge_cards)
        reduction_file = output_dir / "knowledge_cards_reduction_950_regbase.md"
        assert reduction_file.exists(), f"Expected {reduction_file} to exist"
        reduction_content = reduction_file.read_text(encoding="utf-8")
        assert "Card both content." in reduction_content, "Card 1 missing from reduction"
        assert "Card reduction only content." in reduction_content, "Card 2 missing from reduction"
        assert "Card unverified content." in reduction_content, "Card 3 (unverified) should be included"

        # double_buffer file should contain only card 1
        db_file = output_dir / "knowledge_cards_double_buffer_950_regbase.md"
        assert db_file.exists(), f"Expected {db_file} to exist"
        db_content = db_file.read_text(encoding="utf-8")
        assert "Card both content." in db_content, "Card 1 missing from double_buffer"
        assert "Card reduction only content." not in db_content, "Card 2 wrongly in double_buffer"
        assert "Card unverified content." not in db_content, "Card 3 wrongly in double_buffer"

        # tiling file should NOT exist (no cards tagged with it)
        tiling_file = output_dir / "knowledge_cards_tiling_950_regbase.md"
        assert not tiling_file.exists(), f"Unexpected {tiling_file}"


# ---------------------------------------------------------------------------
# operator_card should not be compiled
# ---------------------------------------------------------------------------

OPERATOR_CARD_TEMPLATE = """\
---
type: operator_card
platform: 950-regbase
verified: true
---
Operator card content.
"""


def test_operator_card_not_compiled():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        output_dir = tmpdir / "compiled"

        _make_note(tmpdir, "operator_cards/my_op.md", OPERATOR_CARD_TEMPLATE)

        compile_notes(tmpdir, output_dir, dry_run=False)

        # Output dir should not have any operator_card compiled file
        if output_dir.exists():
            compiled_files = list(output_dir.glob("*.md"))
            for f in compiled_files:
                content = f.read_text(encoding="utf-8")
                assert "Operator card content." not in content, (
                    f"operator_card content leaked into {f}"
                )


# ---------------------------------------------------------------------------
# get_output_filename tests
# ---------------------------------------------------------------------------

def test_get_output_filename_knowledge_card():
    key = ("knowledge_card", "reduction", "950-regbase")
    result = get_output_filename(key)
    assert result == "knowledge_cards_reduction_950_regbase.md", f"Got: {result}"


def test_get_output_filename_knowledge_card_910b():
    key = ("knowledge_card", "tiling", "910b-membase")
    result = get_output_filename(key)
    assert result == "knowledge_cards_tiling_910b_membase.md", f"Got: {result}"


def test_get_output_filename_knowledge_card_common():
    key = ("knowledge_card", "double_buffer", "common")
    result = get_output_filename(key)
    assert result == "knowledge_cards_double_buffer_common.md", f"Got: {result}"


def test_get_output_filename_existing_types():
    # Existing types should still work via GROUP_TO_FILE
    assert get_output_filename(("api", "950-regbase")) == "api_whitelist_950_regbase.md"
    assert get_output_filename(("pitfall", "common")) == "pitfalls_common.md"
    assert get_output_filename(("hardware", "910b")) == "hardware_910b.md"


# ---------------------------------------------------------------------------
# build_compiled_content 3-tuple header test
# ---------------------------------------------------------------------------

def test_build_compiled_content_knowledge_card_header():
    from pathlib import PurePath
    entries = [(PurePath("test.md"), "Body text.")]
    key = ("knowledge_card", "reduction", "950-regbase")
    content = build_compiled_content(key, entries)
    assert AUTO_HEADER in content
    assert "type=knowledge_card" in content
    assert "pattern=reduction" in content
    assert "platform=950-regbase" in content
    assert "Body text." in content


# ---------------------------------------------------------------------------
# Test runner
# ---------------------------------------------------------------------------

def _run_all():
    tests = [
        test_parse_list_value_bracket_syntax,
        test_parse_list_value_single,
        test_parse_list_value_empty_brackets,
        test_parse_list_value_quoted,
        test_parse_list_value_single_quoted,
        test_frontmatter_with_patterns,
        test_load_patterns_vocab,
        test_load_patterns_vocab_missing_file,
        test_knowledge_card_compile_end_to_end,
        test_operator_card_not_compiled,
        test_get_output_filename_knowledge_card,
        test_get_output_filename_knowledge_card_910b,
        test_get_output_filename_knowledge_card_common,
        test_get_output_filename_existing_types,
        test_build_compiled_content_knowledge_card_header,
    ]

    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            print(f"  PASS  {test.__name__}")
            passed += 1
        except Exception as exc:
            print(f"  FAIL  {test.__name__}: {exc}")
            failed += 1

    print(f"\n{passed} passed, {failed} failed")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    _run_all()
