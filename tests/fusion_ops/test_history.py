#!/usr/bin/env python3
"""Tests for scripts/fusion_ops/experiment/history.py

Covers:
- create_run_id format
- capture_system_snapshot has git_commit, key_files_hash keys
- save creates directory and index.json
- append to existing index
- compare_runs with score deltas and regressions
- render_comparison_md contains expected sections
"""

import json
import re
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.history import (
    create_run_id,
    capture_system_snapshot,
    save_run,
    load_index,
    compare_runs,
    render_comparison_md,
)


# ---------------------------------------------------------------------------
# create_run_id
# ---------------------------------------------------------------------------


def test_create_run_id_format():
    run_id = create_run_id("exp001")
    # Must be exp001_YYYYMMDD_HHMMSS
    assert run_id.startswith("exp001_")
    suffix = run_id[len("exp001_"):]
    assert re.match(r"^\d{8}_\d{6}$", suffix), f"Bad suffix: {suffix!r}"


def test_create_run_id_different_experiment_ids():
    run_a = create_run_id("alpha")
    run_b = create_run_id("beta")
    assert run_a.startswith("alpha_")
    assert run_b.startswith("beta_")


def test_create_run_id_is_string():
    result = create_run_id("my_exp")
    assert isinstance(result, str)


# ---------------------------------------------------------------------------
# capture_system_snapshot
# ---------------------------------------------------------------------------


def test_capture_system_snapshot_has_required_keys():
    snap = capture_system_snapshot()
    assert "git_commit" in snap
    assert "key_files_hash" in snap


def test_capture_system_snapshot_git_branch_present():
    snap = capture_system_snapshot()
    assert "git_branch" in snap


def test_capture_system_snapshot_git_dirty_present():
    snap = capture_system_snapshot()
    assert "git_dirty" in snap


def test_capture_system_snapshot_key_files_hash_is_dict():
    snap = capture_system_snapshot()
    assert isinstance(snap["key_files_hash"], dict)


def test_capture_system_snapshot_git_commit_is_string():
    snap = capture_system_snapshot()
    assert isinstance(snap["git_commit"], str)


def test_capture_system_snapshot_with_explicit_root(tmp_path):
    # Should still return a dict with git_commit and key_files_hash
    # even if project_root is wrong (files may be missing => empty hash)
    snap = capture_system_snapshot(project_root=tmp_path)
    assert "git_commit" in snap
    assert "key_files_hash" in snap


def test_capture_system_snapshot_hash_is_8_chars_or_empty():
    snap = capture_system_snapshot()
    for path_str, hash_val in snap["key_files_hash"].items():
        assert isinstance(hash_val, str)
        # Either 8-char hex hash or empty string (file not found)
        assert len(hash_val) == 8 or hash_val == "", f"Bad hash for {path_str}: {hash_val!r}"


# ---------------------------------------------------------------------------
# save_run + load_index
# ---------------------------------------------------------------------------


def _make_run_data(run_id: str, score: float = 75.0, platform: str = "ascend950") -> dict:
    return {
        "run_id": run_id,
        "experiment_id": "test_exp",
        "timestamp": "2026-01-01T12:00:00",
        "platform": platform,
        "operator_count": 3,
        "avg_score": score,
        "git_commit": "abc1234",
        "tags": ["smoke"],
        "system_snapshot": {"git_commit": "abc1234", "git_branch": "main", "git_dirty": False, "key_files_hash": {}},
        "operators": {
            "relu": {"score": 80},
            "add": {"score": 70},
            "gelu": {"score": 75},
        },
    }


def test_save_creates_run_directory(tmp_path):
    run_id = create_run_id("exp_save")
    data = _make_run_data(run_id)
    result_path = save_run(data, experiments_dir=tmp_path)
    assert result_path.is_dir()
    assert result_path.name == run_id


def test_save_creates_index_json(tmp_path):
    run_id = create_run_id("exp_idx")
    data = _make_run_data(run_id)
    save_run(data, experiments_dir=tmp_path)
    index_path = tmp_path / "index.json"
    assert index_path.exists()


def test_save_index_has_run_entry(tmp_path):
    run_id = create_run_id("exp_entry")
    data = _make_run_data(run_id)
    save_run(data, experiments_dir=tmp_path)
    index = load_index(experiments_dir=tmp_path)
    assert "runs" in index
    assert len(index["runs"]) == 1
    entry = index["runs"][0]
    assert entry["run_id"] == run_id


def test_save_index_entry_has_required_fields(tmp_path):
    run_id = create_run_id("exp_fields")
    data = _make_run_data(run_id, score=88.5)
    save_run(data, experiments_dir=tmp_path)
    index = load_index(experiments_dir=tmp_path)
    entry = index["runs"][0]
    required = ["run_id", "experiment_id", "timestamp", "platform",
                "operator_count", "avg_score", "git_commit", "tags"]
    for field in required:
        assert field in entry, f"Missing field in index entry: {field}"


def test_save_appends_to_existing_index(tmp_path):
    run_id_1 = "exp_append_20260101_120000"
    run_id_2 = "exp_append_20260101_130000"
    save_run(_make_run_data(run_id_1), experiments_dir=tmp_path)
    save_run(_make_run_data(run_id_2), experiments_dir=tmp_path)
    index = load_index(experiments_dir=tmp_path)
    assert len(index["runs"]) == 2
    run_ids = {r["run_id"] for r in index["runs"]}
    assert run_id_1 in run_ids
    assert run_id_2 in run_ids


def test_save_writes_experiment_summary_json(tmp_path):
    run_id = create_run_id("exp_summary")
    data = _make_run_data(run_id)
    run_dir = save_run(data, experiments_dir=tmp_path)
    summary_path = run_dir / "experiment_summary.json"
    assert summary_path.exists()


def test_save_writes_system_snapshot_json(tmp_path):
    run_id = create_run_id("exp_snap")
    data = _make_run_data(run_id)
    run_dir = save_run(data, experiments_dir=tmp_path)
    snap_path = run_dir / "system_snapshot.json"
    assert snap_path.exists()


def test_load_index_returns_empty_when_missing(tmp_path):
    index = load_index(experiments_dir=tmp_path)
    assert index == {"runs": []}


# ---------------------------------------------------------------------------
# compare_runs
# ---------------------------------------------------------------------------


def _write_run(experiments_dir: Path, run_id: str, scores: dict, git_commit: str = "aaa0000") -> None:
    """Helper: write a minimal run into experiments_dir."""
    run_dir = experiments_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    summary = {
        "experiment_id": "cmp_exp",
        "avg_score": sum(scores.values()) / len(scores),
        "scores": scores,
    }
    (run_dir / "experiment_summary.json").write_text(json.dumps(summary))

    snapshot = {
        "git_commit": git_commit,
        "git_branch": "main",
        "git_dirty": False,
        "key_files_hash": {"teams/ascendc-fusion-ops-team/CLAUDE.md": "abcd1234"},
    }
    (run_dir / "system_snapshot.json").write_text(json.dumps(snapshot))

    index_path = experiments_dir / "index.json"
    if index_path.exists():
        with open(index_path) as f:
            idx = json.load(f)
    else:
        idx = {"runs": []}
    idx["runs"].append({
        "run_id": run_id,
        "experiment_id": "cmp_exp",
        "timestamp": "2026-01-01T12:00:00",
        "platform": "ascend950",
        "operator_count": len(scores),
        "avg_score": summary["avg_score"],
        "git_commit": git_commit,
        "tags": [],
    })
    with open(index_path, "w") as f:
        json.dump(idx, f)


def test_compare_runs_returns_score_delta(tmp_path):
    run_a = "exp_20260101_100000"
    run_b = "exp_20260101_110000"
    _write_run(tmp_path, run_a, {"relu": 60, "add": 70})
    _write_run(tmp_path, run_b, {"relu": 75, "add": 80})

    diff = compare_runs(run_a, run_b, experiments_dir=tmp_path)
    assert "score_delta" in diff
    # avg went from 65 to 77.5 => delta +12.5
    assert abs(diff["score_delta"] - 12.5) < 0.1


def test_compare_runs_per_operator_deltas(tmp_path):
    run_a = "exp_20260101_100000"
    run_b = "exp_20260101_110000"
    _write_run(tmp_path, run_a, {"relu": 60, "add": 70})
    _write_run(tmp_path, run_b, {"relu": 75, "add": 65})

    diff = compare_runs(run_a, run_b, experiments_dir=tmp_path)
    assert "operator_deltas" in diff
    deltas = diff["operator_deltas"]
    assert abs(deltas["relu"] - 15) < 0.01
    assert abs(deltas["add"] - (-5)) < 0.01


def test_compare_runs_detects_regressions(tmp_path):
    run_a = "exp_20260101_100000"
    run_b = "exp_20260101_110000"
    _write_run(tmp_path, run_a, {"relu": 80, "add": 70, "gelu": 60})
    _write_run(tmp_path, run_b, {"relu": 75, "add": 85, "gelu": 50})

    diff = compare_runs(run_a, run_b, experiments_dir=tmp_path)
    assert "regressions" in diff
    regressions = diff["regressions"]
    # relu: 80->75 (-5) and gelu: 60->50 (-10) are regressions
    regression_ops = {r["op_name"] for r in regressions}
    assert "relu" in regression_ops
    assert "gelu" in regression_ops
    assert "add" not in regression_ops


def test_compare_runs_no_regressions_when_all_improve(tmp_path):
    run_a = "exp_20260101_100000"
    run_b = "exp_20260101_110000"
    _write_run(tmp_path, run_a, {"relu": 60, "add": 70})
    _write_run(tmp_path, run_b, {"relu": 80, "add": 90})

    diff = compare_runs(run_a, run_b, experiments_dir=tmp_path)
    assert diff["regressions"] == []


def test_compare_runs_changed_files(tmp_path):
    run_a = "exp_20260101_100000"
    run_b = "exp_20260101_110000"
    _write_run(tmp_path, run_a, {"relu": 60}, git_commit="aaa0000")

    # Write run_b with different key_files_hash
    run_dir_b = tmp_path / run_b
    run_dir_b.mkdir(parents=True, exist_ok=True)
    (run_dir_b / "experiment_summary.json").write_text(json.dumps({
        "experiment_id": "cmp_exp", "avg_score": 70.0, "scores": {"relu": 70},
    }))
    (run_dir_b / "system_snapshot.json").write_text(json.dumps({
        "git_commit": "bbb1111",
        "git_branch": "main",
        "git_dirty": False,
        "key_files_hash": {"teams/ascendc-fusion-ops-team/CLAUDE.md": "xxxx9999"},
    }))

    diff = compare_runs(run_a, run_b, experiments_dir=tmp_path)
    assert "changed_files" in diff
    # CLAUDE.md hash changed
    assert "teams/ascendc-fusion-ops-team/CLAUDE.md" in diff["changed_files"]


def test_compare_runs_no_changed_files_when_same(tmp_path):
    run_a = "exp_20260101_100000"
    run_b = "exp_20260101_110000"
    same_hash = {"teams/ascendc-fusion-ops-team/CLAUDE.md": "abcd1234"}
    _write_run(tmp_path, run_a, {"relu": 60}, git_commit="aaa0000")
    _write_run(tmp_path, run_b, {"relu": 70}, git_commit="bbb1111")
    # Both use same_hash by default via _write_run

    diff = compare_runs(run_a, run_b, experiments_dir=tmp_path)
    assert diff["changed_files"] == []


def test_compare_runs_missing_run_raises(tmp_path):
    _write_run(tmp_path, "exp_20260101_100000", {"relu": 60})
    with pytest.raises((FileNotFoundError, KeyError, Exception)):
        compare_runs("exp_20260101_100000", "nonexistent_run", experiments_dir=tmp_path)


# ---------------------------------------------------------------------------
# render_comparison_md
# ---------------------------------------------------------------------------


def _make_diff(score_delta=10.0, operator_deltas=None, regressions=None, changed_files=None):
    return {
        "run_id_1": "exp_20260101_100000",
        "run_id_2": "exp_20260101_110000",
        "avg_score_1": 65.0,
        "avg_score_2": 75.0,
        "score_delta": score_delta,
        "operator_deltas": operator_deltas or {"relu": 10, "add": 10},
        "regressions": regressions or [],
        "changed_files": changed_files or [],
    }


def test_render_comparison_md_contains_run_ids():
    diff = _make_diff()
    md = render_comparison_md(diff)
    assert "exp_20260101_100000" in md
    assert "exp_20260101_110000" in md


def test_render_comparison_md_contains_score_delta():
    diff = _make_diff(score_delta=12.5)
    md = render_comparison_md(diff)
    assert "12.5" in md or "+12.5" in md


def test_render_comparison_md_has_operator_table():
    diff = _make_diff(operator_deltas={"relu": 15, "add": -5})
    md = render_comparison_md(diff)
    assert "relu" in md
    assert "add" in md


def test_render_comparison_md_has_regressions_section():
    diff = _make_diff(regressions=[{"op_name": "relu", "delta": -5, "score_before": 80, "score_after": 75}])
    md = render_comparison_md(diff)
    assert "regression" in md.lower() or "Regression" in md


def test_render_comparison_md_empty_regressions():
    diff = _make_diff(regressions=[])
    md = render_comparison_md(diff)
    # Should still produce valid Markdown without errors
    assert isinstance(md, str)
    assert len(md) > 0


def test_render_comparison_md_has_changed_files_section():
    diff = _make_diff(changed_files=["teams/ascendc-fusion-ops-team/CLAUDE.md"])
    md = render_comparison_md(diff)
    assert "CLAUDE.md" in md


def test_render_comparison_md_is_valid_markdown():
    diff = _make_diff(
        score_delta=5.0,
        operator_deltas={"relu": 10, "add": -5},
        regressions=[{"op_name": "add", "delta": -5, "score_before": 75, "score_after": 70}],
        changed_files=["docs/knowledge/compiled/pitfalls_950_regbase.md"],
    )
    md = render_comparison_md(diff)
    # Should have at least one Markdown header
    assert "#" in md
    # Should have at least one table row (|)
    assert "|" in md
