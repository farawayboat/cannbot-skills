#!/usr/bin/env python3
"""Tests for direct-invoke gate helpers."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from scripts.fusion_ops.gate.cross_stage import check_direct_design_vs_state
from scripts.fusion_ops.gate.direct_invoke import (
    check_direct_scaffold,
    check_fragment_batch,
    parse_fragment_table,
    parse_fragment_table_from_kernel_decomposition,
)
from scripts.fusion_ops.gate.state import load_state, start_step


def test_parse_fragment_table_extracts_fragment_names_from_real_7_column_table() -> None:
    design_text = """
## Kernel Decomposition

### Fragment Table

| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|---|--------------|------|---------------|----------------|-----------|-----------------|
| 1 | copy_in | data_move | x[M](half) | x_local[tile](half) | DataCopy | memcpy |
| 2 | compute_reduce | compute | x_local[tile](half) | y_local[1](float) | ReduceSum | sum(x) |
| 3 | copy_out | data_move | y_local[1](float) | y[1](float) | DataCopy | memcpy |
"""

    assert parse_fragment_table(design_text) == [
        "copy_in",
        "compute_reduce",
        "copy_out",
    ]


def test_parse_fragment_table_tolerates_header_spacing_variation() -> None:
    design_text = """
## Kernel Decomposition

### Fragment Table

|  #  | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|-----|---------------|------|---------------|----------------|-----------|-----------------|
| 1 | copy_in | data_move | x | x_ub | DataCopy | memcpy |
"""

    assert parse_fragment_table(design_text) == ["copy_in"]


def test_parse_fragment_table_from_kernel_decomposition_tolerates_heading_spacing() -> None:
    design_text = """
##  Kernel   Decomposition

### Fragment Table

| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|---|---------------|------|---------------|----------------|-----------|-----------------|
| 1 | copy_in | data_move | x | x_ub | DataCopy | memcpy |
"""

    assert parse_fragment_table_from_kernel_decomposition(design_text) == ["copy_in"]


def test_parse_fragment_table_from_kernel_decomposition_accepts_numbered_heading() -> None:
    design_text = """
## 15. Kernel Decomposition

### Fragment Table

| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|---|---------------|------|---------------|----------------|-----------|-----------------|
| 1 | copy_in | data_move | x | x_ub | DataCopy | memcpy |
"""

    assert parse_fragment_table_from_kernel_decomposition(design_text) == ["copy_in"]


def test_check_direct_design_vs_state_ignores_stray_fragment_table_outside_section(
    tmp_path: Path,
) -> None:
    design_path = tmp_path / "design.md"
    design_path.write_text(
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

    errors = check_direct_design_vs_state(design_path, fragment_mode=False)

    assert errors == []


def test_check_direct_design_vs_state_rejects_invalid_kernel_decomposition_section(
    tmp_path: Path,
) -> None:
    design_path = tmp_path / "design.md"
    design_path.write_text(
        "\n".join(
            [
                "## Kernel Decomposition",
                "",
                "No valid fragment table here.",
                "",
                "## Appendix",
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

    errors = check_direct_design_vs_state(design_path, fragment_mode=False)

    assert any("Fragment Table" in error for error in errors)


def test_check_direct_scaffold_requires_direct_invoke_files(tmp_path: Path) -> None:
    project_dir = tmp_path / "sample_op"
    project_dir.mkdir()
    (project_dir / "sample_op.asc").write_text("// kernel\n", encoding="utf-8")
    (project_dir / "build.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")

    errors = check_direct_scaffold(project_dir, "sample_op")

    assert any("CMakeLists.txt" in error for error in errors)


def test_check_fragment_batch_requires_build_run_verify_pass(tmp_path: Path) -> None:
    fragments_root = tmp_path / "fragments"
    report_dir = fragments_root / "copy_in"
    report_dir.mkdir(parents=True)
    (report_dir / "validation_report.md").write_text(
        "\n".join(
            [
                "# Fragment Validation Report",
                "- fragment: copy_in",
                "- build_exit_code: 0",
                "- run_exit_code: 0",
                "- verify_exit_code: 0",
                "",
                "build PASS",
                "run PASS",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    errors = check_fragment_batch(fragments_root, ["copy_in"])

    assert any("verify PASS" in error for error in errors)


def test_check_fragment_batch_rejects_contradictory_status_lines(tmp_path: Path) -> None:
    fragments_root = tmp_path / "fragments"
    report_dir = fragments_root / "copy_in"
    report_dir.mkdir(parents=True)
    (report_dir / "validation_report.md").write_text(
        "\n".join(
            [
                "# Fragment Validation Report",
                "- fragment: copy_in",
                "- build_exit_code: 0",
                "- run_exit_code: 0",
                "- verify_exit_code: 0",
                "",
                "build PASS",
                "build FAIL",
                "run PASS",
                "verify PASS",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    errors = check_fragment_batch(fragments_root, ["copy_in"])

    assert any("contradictory status" in error for error in errors)


def _write_state(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _base_state() -> dict:
    return {
        "steps": {
            "D4.5b": {"status": "pending"},
            "D5.1": {"status": "pending"},
        },
        "flags": {
            "all_fragments_passed": False,
            "compile_passed": False,
        },
    }


def test_check_cli_registers_post_fragment_batch_and_writes_gate_state(tmp_path: Path) -> None:
    project_dir = tmp_path / "sample_op"
    fragments_root = project_dir / "fragments" / "copy_in"
    fragments_root.mkdir(parents=True)
    (project_dir / "design.md").write_text(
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
    (fragments_root / "validation_report.md").write_text(
        "\n".join(
            [
                "# Fragment Validation Report",
                "- fragment: copy_in",
                "- build_exit_code: 0",
                "- run_exit_code: 0",
                "- verify_exit_code: 0",
                "",
                "build PASS",
                "run PASS",
                "verify PASS",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())
    start_step(state_file, "D4.5b", actor="master")

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.check",
            "--gate",
            "post_fragment_batch",
            "--mode",
            "direct",
            "--op",
            "sample_op",
            "--project-dir",
            str(project_dir / "fragments"),
            "--state-file",
            str(state_file),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    state = load_state(state_file)
    assert state["steps"]["D4.5b"]["status"] == "passed"
    assert state["flags"]["all_fragments_passed"] is True


def test_check_cli_post_fragment_batch_rejects_stray_fragment_table_outside_section(
    tmp_path: Path,
) -> None:
    project_dir = tmp_path / "sample_op"
    fragments_root = project_dir / "fragments" / "copy_in"
    fragments_root.mkdir(parents=True)
    (project_dir / "design.md").write_text(
        "\n".join(
            [
                "## Kernel Decomposition",
                "",
                "No valid fragment table here.",
                "",
                "## Appendix",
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
    (fragments_root / "validation_report.md").write_text(
        "\n".join(
            [
                "# Fragment Validation Report",
                "- fragment: copy_in",
                "- build_exit_code: 0",
                "- run_exit_code: 0",
                "- verify_exit_code: 0",
                "",
                "build PASS",
                "run PASS",
                "verify PASS",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())
    start_step(state_file, "D4.5b", actor="master")

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.check",
            "--gate",
            "post_fragment_batch",
            "--mode",
            "direct",
            "--op",
            "sample_op",
            "--project-dir",
            str(project_dir / "fragments"),
            "--state-file",
            str(state_file),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "Fragment Table" in result.stdout


def test_check_cli_registers_post_compile_direct_and_writes_gate_state(tmp_path: Path) -> None:
    project_dir = tmp_path / "sample_op"
    (project_dir / "scripts").mkdir(parents=True)
    (project_dir / "build").mkdir()
    (project_dir / "sample_op.asc").write_text(
        "\n".join(["// kernel"] * 20) + "\n",
        encoding="utf-8",
    )
    (project_dir / "CMakeLists.txt").write_text("cmake_minimum_required(VERSION 3.16)\n", encoding="utf-8")
    (project_dir / "build.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    (project_dir / "scripts" / "gen_data.py").write_text("print('gen')\n", encoding="utf-8")
    (project_dir / "scripts" / "verify_result.py").write_text("print('verify')\n", encoding="utf-8")
    (project_dir / "build" / "sample_op").write_bytes(b"binary")

    state_file = tmp_path / "workflow_state.json"
    _write_state(state_file, _base_state())
    start_step(state_file, "D5.1", actor="master")

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.fusion_ops.gate.check",
            "--gate",
            "post_compile_direct",
            "--mode",
            "direct",
            "--op",
            "sample_op",
            "--project-dir",
            str(project_dir),
            "--state-file",
            str(state_file),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    state = load_state(state_file)
    assert state["steps"]["D5.1"]["status"] == "passed"
    assert state["flags"]["compile_passed"] is True
