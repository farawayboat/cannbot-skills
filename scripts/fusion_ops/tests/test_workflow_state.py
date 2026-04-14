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
    confirm_cross_review,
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
            "D4.5b": {"status": "pending"},
            "D4.5c": {"status": "pending"},
            "D5": {"status": "pending"},
        },
        "flags": {
            "spec_user_confirmed": False,
            "design_user_confirmed": False,
            "cross_review_passed": False,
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


def test_gate_can_pass_step_idempotently(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())

    confirm_flag(state_file, "spec_user_confirmed", True, actor="master-confirm")
    start_step(state_file, "D2", actor="master")
    pass_step(state_file, "D2", actor="gate", artifacts=["output/foo/design.md"])
    pass_step(state_file, "D2", actor="gate", artifacts=["output/foo/design.md"])

    state = load_state(state_file)
    assert state["steps"]["D2"]["status"] == "passed"
    assert state["steps"]["D2"]["artifacts"] == ["output/foo/design.md"]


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
    assert "D4.5b" in reason

    state = load_state(state_file)
    state["steps"]["D4.5b"]["status"] = "passed"
    _write_state(state_file, state)
    confirm_flag(state_file, "all_fragments_passed", True, actor="gate")
    allowed, reason = can_enter_step(state_file, "D4.5c")
    assert allowed
    assert reason == ""


def test_d3_requires_cross_review_passed_and_design_confirmation(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())

    allowed, reason = can_enter_step(state_file, "D3")
    assert not allowed
    assert "cross_review_passed" in reason

    review_file = tmp_path / "cross_review_design.json"
    review_file.write_text('{"verdict": "PASS"}\n', encoding="utf-8")
    confirm_cross_review(state_file, review_file, actor="gate")
    allowed, reason = can_enter_step(state_file, "D3")
    assert not allowed
    assert "design_user_confirmed" in reason

    confirm_flag(state_file, "design_user_confirmed", True, actor="master-confirm")
    allowed, reason = can_enter_step(state_file, "D3")
    assert allowed
    assert reason == ""


def test_can_enter_step_uses_equality_for_expected_flag_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(
        state_file,
        {
            "steps": {"D2": {"status": "pending"}},
            "flags": {"spec_user_confirmed": ["ready"]},
        },
    )
    monkeypatch.setitem(
        __import__("scripts.fusion_ops.gate.state", fromlist=["PRECONDITIONS"]).PRECONDITIONS,
        "D2",
        {"flags": {"spec_user_confirmed": ["ready"]}},
    )

    allowed, reason = can_enter_step(state_file, "D2")

    assert allowed
    assert reason == ""


def test_can_enter_step_uses_equality_for_blocked_flag_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(
        state_file,
        {
            "steps": {"D5": {"status": "pending"}},
            "flags": {"fragment_mode": ["fragmented"]},
        },
    )
    monkeypatch.setitem(
        __import__("scripts.fusion_ops.gate.state", fromlist=["PRECONDITIONS"]).PRECONDITIONS,
        "D5",
        {"flags_blocked": {"fragment_mode": ["fragmented"]}},
    )

    allowed, reason = can_enter_step(state_file, "D5")

    assert not allowed
    assert "fragment_mode" in reason


def test_unknown_step_is_rejected(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())

    allowed, reason = can_enter_step(state_file, "D999")
    assert not allowed
    assert "Unknown step" in reason


def test_obsolete_d2_6_step_is_rejected(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())

    allowed, reason = can_enter_step(state_file, "D2.6")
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


def test_confirm_flag_rejects_cross_review_passed(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"

    with pytest.raises(ValueError, match="confirm-cross-review"):
        confirm_flag(state_file, "cross_review_passed", True, actor="gate")


def test_cli_confirm_rejects_cross_review_passed_flag(tmp_path: Path) -> None:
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
            "cross_review_passed",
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
    assert "confirm-cross-review" in result.stderr


def test_cli_confirm_cross_review_requires_pass_verdict(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    review_file = tmp_path / "cross_review_design.json"
    review_file.write_text('{"verdict": "PASS"}\n', encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.state",
            "confirm-cross-review",
            "--state-file",
            str(state_file),
            "--review",
            str(review_file),
            "--actor",
            "gate",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    state = load_state(state_file)
    assert state["flags"]["cross_review_passed"] is True


def test_cli_confirm_cross_review_rejects_non_pass_verdict(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    review_file = tmp_path / "cross_review_design.json"
    review_file.write_text('{"verdict": "ISSUES_FOUND"}\n', encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.state",
            "confirm-cross-review",
            "--state-file",
            str(state_file),
            "--review",
            str(review_file),
            "--actor",
            "gate",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "verdict=PASS" in result.stderr


def test_cli_derive_fragment_mode_from_design(tmp_path: Path) -> None:
    state_file = tmp_path / "workflow_state.json"
    design_file = tmp_path / "design.md"
    design_file.write_text(
        "\n".join(
            [
                "## Kernel Decomposition",
                "",
                "### Fragment Table",
                "",
                "| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |",
                "|---|---------------|------|---------------|----------------|-----------|-----------------|",
                "| 1 | copy_in | data_move | x | x_local | DataCopy | memcpy |",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.state",
            "derive-fragment-mode",
            "--state-file",
            str(state_file),
            "--design",
            str(design_file),
            "--actor",
            "gate",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    state = load_state(state_file)
    assert state["flags"]["fragment_mode"] is True


def test_cli_derive_fragment_mode_accepts_numbered_kernel_decomposition_heading(
    tmp_path: Path,
) -> None:
    state_file = tmp_path / "workflow_state.json"
    design_file = tmp_path / "design.md"
    design_file.write_text(
        "\n".join(
            [
                "## 15. Kernel Decomposition",
                "",
                "### Fragment Table",
                "",
                "| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |",
                "|---|---------------|------|---------------|----------------|-----------|-----------------|",
                "| 1 | copy_in | data_move | x | x_local | DataCopy | memcpy |",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.state",
            "derive-fragment-mode",
            "--state-file",
            str(state_file),
            "--design",
            str(design_file),
            "--actor",
            "gate",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "fragment_mode=true" in result.stdout
    state = load_state(state_file)
    assert state["flags"]["fragment_mode"] is True


def test_cli_derive_fragment_mode_rejects_heading_without_fragment_table(
    tmp_path: Path,
) -> None:
    state_file = tmp_path / "workflow_state.json"
    design_file = tmp_path / "design.md"
    design_file.write_text("## Kernel Decomposition\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.state",
            "derive-fragment-mode",
            "--state-file",
            str(state_file),
            "--design",
            str(design_file),
            "--actor",
            "gate",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "Fragment Table is missing or invalid" in result.stderr


def test_cli_derive_fragment_mode_ignores_stray_fragment_table_outside_section(
    tmp_path: Path,
) -> None:
    state_file = tmp_path / "workflow_state.json"
    design_file = tmp_path / "design.md"
    design_file.write_text(
        "\n".join(
            [
                "## Overview",
                "",
                "### Fragment Table",
                "",
                "| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |",
                "|---|---------------|------|---------------|----------------|-----------|-----------------|",
                "| 1 | copy_in | data_move | x | x_local | DataCopy | memcpy |",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.state",
            "derive-fragment-mode",
            "--state-file",
            str(state_file),
            "--design",
            str(design_file),
            "--actor",
            "gate",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "fragment_mode=false" in result.stdout
    state = load_state(state_file)
    assert state["flags"]["fragment_mode"] is False


def test_cli_derive_fragment_mode_ignores_plain_text_marker_without_heading(
    tmp_path: Path,
) -> None:
    state_file = tmp_path / "workflow_state.json"
    design_file = tmp_path / "design.md"
    design_file.write_text(
        "Notes: mention ## Kernel Decomposition as plain text only.\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.state",
            "derive-fragment-mode",
            "--state-file",
            str(state_file),
            "--design",
            str(design_file),
            "--actor",
            "gate",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "fragment_mode=false" in result.stdout
