#!/usr/bin/env python3
"""Tests for scripts/fusion_ops/experiment/resume.py

Covers:
- create_new: status="running", all ops in pending
- mark_completed: moves from pending to completed
- mark_failed: moves from pending to failed with reason
- save_and_load: roundtrip through JSON
- is_resumable: True for running/interrupted, False for completed
- get_remaining: returns pending + optionally failed + interrupted current_op
"""

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.resume import Progress


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

OPERATORS = ["add", "mul", "relu", "sigmoid"]
RUN_ID = "test-run-001"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCreateNew:
    def test_status_is_running(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        assert p.status == "running"

    def test_all_ops_in_pending(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        assert p.pending_ops == OPERATORS

    def test_completed_and_failed_are_empty(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        assert p.completed_ops == []
        assert p.failed_ops == {}

    def test_current_op_is_none(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        assert p.current_op is None

    def test_generation_done_is_false(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        assert p.generation_done is False

    def test_phase_is_generate(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        assert p.phase == "generate"

    def test_run_id_stored(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        assert p.run_id == RUN_ID

    def test_progress_json_written(self, tmp_path):
        Progress.create(RUN_ID, OPERATORS, tmp_path)
        assert (tmp_path / "progress.json").exists()


class TestMarkCompleted:
    def test_moves_from_pending_to_completed(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_completed("add")
        assert "add" not in p.pending_ops
        assert "add" in p.completed_ops

    def test_remaining_pending_unaffected(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_completed("add")
        for op in OPERATORS[1:]:
            assert op in p.pending_ops

    def test_clears_current_op_when_matching(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.set_current("mul")
        p.mark_completed("mul")
        assert p.current_op is None

    def test_does_not_clear_current_op_when_different(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.set_current("relu")
        p.mark_completed("add")
        assert p.current_op == "relu"

    def test_idempotent_double_complete(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_completed("add")
        p.mark_completed("add")
        assert p.completed_ops.count("add") == 1

    def test_saves_to_disk(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_completed("add")
        data = json.loads((tmp_path / "progress.json").read_text())
        assert "add" in data["completed_ops"]
        assert "add" not in data["pending_ops"]


class TestMarkFailed:
    def test_moves_from_pending_to_failed(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_failed("relu", "compile error")
        assert "relu" not in p.pending_ops
        assert "relu" in p.failed_ops

    def test_stores_failure_reason(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_failed("relu", "timeout after 60s")
        assert p.failed_ops["relu"] == "timeout after 60s"

    def test_clears_current_op_when_matching(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.set_current("relu")
        p.mark_failed("relu", "error")
        assert p.current_op is None

    def test_saves_to_disk(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_failed("sigmoid", "precision error")
        data = json.loads((tmp_path / "progress.json").read_text())
        assert data["failed_ops"]["sigmoid"] == "precision error"
        assert "sigmoid" not in data["pending_ops"]


class TestSaveAndLoad:
    def test_roundtrip_basic(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_completed("add")
        p.mark_failed("mul", "timeout")
        p.set_current("relu")

        loaded = Progress.load(tmp_path)
        assert loaded.run_id == RUN_ID
        assert loaded.status == "running"
        assert "add" in loaded.completed_ops
        assert loaded.failed_ops["mul"] == "timeout"
        assert "relu" in loaded.pending_ops
        assert loaded.current_op == "relu"
        assert loaded.phase == "generate"
        assert loaded.generation_done is False

    def test_roundtrip_after_finish(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        for op in OPERATORS:
            p.mark_completed(op)
        p.finish()

        loaded = Progress.load(tmp_path)
        assert loaded.status == "completed"
        assert set(loaded.completed_ops) == set(OPERATORS)
        assert loaded.pending_ops == []

    def test_to_dict_contains_all_keys(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        d = p.to_dict()
        expected_keys = {
            "run_id", "status", "started_at", "phase",
            "completed_ops", "failed_ops", "pending_ops",
            "current_op", "generation_done",
        }
        assert expected_keys == set(d.keys())

    def test_run_dir_not_serialized(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        d = p.to_dict()
        assert "run_dir" not in d

    def test_load_restores_run_dir(self, tmp_path):
        Progress.create(RUN_ID, OPERATORS, tmp_path)
        loaded = Progress.load(tmp_path)
        assert loaded.run_dir == tmp_path


class TestIsResumable:
    def test_running_is_resumable(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        assert p.status == "running"
        assert p.is_resumable is True

    def test_interrupted_is_resumable(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.status = "interrupted"
        assert p.is_resumable is True

    def test_completed_is_not_resumable(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.finish()
        assert p.is_resumable is False

    def test_other_status_is_not_resumable(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.status = "aborted"
        assert p.is_resumable is False


class TestGetRemaining:
    def test_returns_pending_ops(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_completed("add")
        remaining = p.get_remaining()
        assert "add" not in remaining
        for op in OPERATORS[1:]:
            assert op in remaining

    def test_excludes_failed_by_default(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_failed("mul", "error")
        remaining = p.get_remaining()
        assert "mul" not in remaining

    def test_includes_failed_when_flag_set(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_failed("mul", "error")
        remaining = p.get_remaining(include_failed=True)
        assert "mul" in remaining

    def test_prepends_current_op_when_interrupted(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        # Simulate interrupted state: set_current was called but op is still in pending
        p.set_current("relu")
        # Manually remove from pending to simulate mid-processing interruption
        p.pending_ops.remove("relu")
        remaining = p.get_remaining()
        assert remaining[0] == "relu"

    def test_current_op_still_in_pending_not_duplicated(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        # set_current does NOT remove from pending — current_op is still in pending
        p.set_current("add")
        remaining = p.get_remaining()
        assert remaining.count("add") == 1

    def test_empty_when_all_completed(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        for op in OPERATORS:
            p.mark_completed(op)
        assert p.get_remaining() == []

    def test_failed_included_not_duplicated(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.mark_failed("add", "err")
        remaining = p.get_remaining(include_failed=True)
        assert remaining.count("add") == 1


class TestSetCurrent:
    def test_sets_current_op(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.set_current("sigmoid")
        assert p.current_op == "sigmoid"

    def test_saves_to_disk(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.set_current("sigmoid")
        data = json.loads((tmp_path / "progress.json").read_text())
        assert data["current_op"] == "sigmoid"


class TestFinish:
    def test_sets_status_completed(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.finish()
        assert p.status == "completed"

    def test_saves_to_disk(self, tmp_path):
        p = Progress.create(RUN_ID, OPERATORS, tmp_path)
        p.finish()
        data = json.loads((tmp_path / "progress.json").read_text())
        assert data["status"] == "completed"
