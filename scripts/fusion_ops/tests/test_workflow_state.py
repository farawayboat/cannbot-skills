#!/usr/bin/env python3
"""Tests for workflow_state.json ownership and transition rules."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
import sys

import pytest

from scripts.fusion_ops.gate.state import (
    can_enter_step,
    confirm_flag,
    load_state,
    pass_step,
    start_step,
)


def _write_state(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _base_state() -> dict:
    return {
        "steps": {
            "D1": {"status": "passed"},
            "D2": {"status": "pending"},
            "D3": {"status": "pending"},
            "D4.5c": {"status": "pending"},
            "D5": {"status": "pending"},
        },
        "flags": {
            "spec_user_confirmed": False,
            "design_user_confirmed": False,
            "fragment_mode": False,
            "all_fragments_passed": False,
        },
    }


def test_master_can_start_step_but_cannot_pass_step(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())

    confirm_flag(state_file, "spec_user_confirmed", True, actor="master-confirm")
    start_step(state_file, "D2", actor="master")
    state = load_state(state_file)
    assert state["steps"]["D2"]["status"] == "in_progress"

    with pytest.raises(ValueError, match="only actor='gate' can pass steps"):
        pass_step(state_file, "D2", actor="master")


def test_gate_can_pass_step_and_attach_artifacts(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())

    confirm_flag(state_file, "spec_user_confirmed", True, actor="master-confirm")
    start_step(state_file, "D2", actor="master")
    pass_step(
        state_file,
        "D2",
        actor="gate",
        artifacts=["output/foo/design.md", "output/foo/cross_review_design.json"],
    )

    state = load_state(state_file)
    assert state["steps"]["D2"]["status"] == "passed"
    assert state["steps"]["D2"]["artifacts"] == [
        "output/foo/design.md",
        "output/foo/cross_review_design.json",
    ]


def test_fragment_mode_blocks_d5(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    state = _base_state()
    state["flags"]["fragment_mode"] = True
    _write_state(state_file, state)

    allowed, reason = can_enter_step(state_file, "D5")

    assert not allowed
    assert "fragment_mode" in reason


def test_d2_requires_spec_user_confirmed(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())

    allowed, reason = can_enter_step(state_file, "D2")
    assert not allowed
    assert "spec_user_confirmed" in reason

    confirm_flag(state_file, "spec_user_confirmed", True, actor="master-confirm")
    allowed, reason = can_enter_step(state_file, "D2")
    assert allowed
    assert reason == ""


def test_d4_5c_requires_all_fragments_passed(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())

    allowed, reason = can_enter_step(state_file, "D4.5c")
    assert not allowed
    assert "all_fragments_passed" in reason

    confirm_flag(state_file, "all_fragments_passed", True, actor="gate")
    allowed, reason = can_enter_step(state_file, "D4.5c")
    assert allowed
    assert reason == ""


def test_unknown_step_is_rejected(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())

    allowed, reason = can_enter_step(state_file, "D999")
    assert not allowed
    assert "Unknown step" in reason


def test_load_state_rejects_malformed_steps_and_flags(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, {"steps": [], "flags": "bad"})

    with pytest.raises(ValueError, match="'steps' must be an object"):
        load_state(state_file)


def test_cli_start_creates_missing_state_file(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.state",
            "start",
            "--state-file",
            str(state_file),
            "--step",
            "D1",
            "--actor",
            "master",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    state = load_state(state_file)
    assert state["steps"]["D1"]["status"] == "in_progress"


def test_cli_confirm_rejects_unknown_flag(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.state",
            "confirm",
            "--state-file",
            str(state_file),
            "--flag",
            "spec_user_confimed",
            "--value",
            "true",
            "--actor",
            "gate",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "Unknown flag" in result.stderr
