#!/usr/bin/env python3
"""Tests for knowledge_match.py"""
import json
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent.parent / "scripts" / "fusion_ops" / "knowledge_match.py"
KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent.parent / "docs" / "knowledge"


def run_matcher(spec_path=None, design_path=None, platform_dir=None,
                agent="implementer", top=5, extra_keywords=None):
    """Helper: invoke knowledge_match.py and return parsed JSON output."""
    cmd = [sys.executable, str(SCRIPT)]
    if spec_path:
        cmd += ["--spec", str(spec_path)]
    if design_path:
        cmd += ["--design", str(design_path)]
    if platform_dir:
        cmd += ["--platform-dir", str(platform_dir)]
    else:
        cmd += ["--platform-dir", str(KNOWLEDGE_DIR / "950")]
    cmd += ["--agent", agent, "--top", str(top)]
    if extra_keywords:
        cmd += ["--keywords"] + extra_keywords
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, f"Script failed:\n{result.stderr}"
    return json.loads(result.stdout)


def test_empty_input_returns_empty():
    """No spec, no design, no keywords → empty matched list."""
    out = run_matcher()
    assert out["matched"] == []


def test_keywords_flag_matches_section28():
    """Passing --keywords IgnoreContiguous should match §28."""
    out = run_matcher(extra_keywords=["IgnoreContiguous", "block_stride"])
    sections = [m["section"] for m in out["matched"]]
    assert "§28" in sections, f"Expected §28 in {sections}"


def test_keywords_flag_matches_section27():
    """Passing --keywords fp8 mxfp8 should match §27 (dtype enum)."""
    out = run_matcher(extra_keywords=["fp8", "mxfp8", "float8"])
    sections = [m["section"] for m in out["matched"]]
    assert "§27" in sections, f"Expected §27 in {sections}"


def test_agent_filter_excludes_irrelevant():
    """§17 is tagged @agents: ttk — should not appear for master_agent."""
    out = run_matcher(agent="master_agent",
                      extra_keywords=["STC_OPERATOR_NOT_FOUND", "TTK"])
    sections = [m["section"] for m in out["matched"]]
    assert "§17" not in sections, f"§17 should be filtered for master_agent"


def test_top_limit():
    """--top 2 should return at most 2 results."""
    out = run_matcher(top=2, extra_keywords=[
        "IgnoreContiguous", "fp8", "CeilDiv", "binary_json",
        "ReduceMax", "DataType"])
    assert len(out["matched"]) <= 2


def test_score_ordering():
    """Results should be sorted by score descending."""
    out = run_matcher(extra_keywords=[
        "IgnoreContiguous", "block_stride", "non_contiguous",
        "fp8", "mxfp8"])
    scores = [m["score"] for m in out["matched"]]
    assert scores == sorted(scores, reverse=True), f"Not sorted: {scores}"


def test_spec_json_extraction():
    """Create a minimal spec.json with attrs, verify keyword extraction."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump({
            "op_name": "test_op",
            "attrs": [
                {"name": "quant_mode", "type": "int", "default": 1},
                {"name": "layout", "type": "int", "default": 1}
            ],
            "dtypes": ["fp16", "bf16"],
            "features": ["IgnoreContiguous"]
        }, f)
        f.flush()
        out = run_matcher(spec_path=f.name)
        # Should extract keywords from attrs/dtypes/features
        assert out["extracted_keywords"], "Should have extracted keywords"


def test_design_md_extraction():
    """Create a minimal design.md with API names, verify extraction."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write(textwrap.dedent("""\
            # Test Op Design
            ## Compute
            Use Vec::ReduceMax for reduction.
            BF16 uses Cast pipeline.
            Non-contiguous input via IgnoreContiguous.
        """))
        f.flush()
        out = run_matcher(design_path=f.name)
        assert out["extracted_keywords"], "Should have extracted keywords"


def test_910b_platform():
    """Matching against 910b knowledge should work."""
    out = run_matcher(
        platform_dir=str(KNOWLEDGE_DIR / "910b"),
        extra_keywords=["IgnoreContiguous", "block_stride"])
    sections = [m["section"] for m in out["matched"]]
    assert "§28" in sections, f"Expected §28 in 910b results: {sections}"


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
