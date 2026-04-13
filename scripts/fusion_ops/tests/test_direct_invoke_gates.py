#!/usr/bin/env python3
"""Tests for direct-invoke gate helpers."""

from __future__ import annotations

from pathlib import Path

from scripts.fusion_ops.gate.direct_invoke import (
    check_direct_scaffold,
    check_fragment_batch,
    parse_fragment_table,
)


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
