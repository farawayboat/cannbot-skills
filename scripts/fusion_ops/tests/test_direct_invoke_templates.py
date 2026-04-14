#!/usr/bin/env python3
"""Regression tests for direct-invoke project templates."""

from __future__ import annotations

import importlib.util
import os
import stat
import subprocess
from pathlib import Path

import numpy as np


REPO_ROOT = Path(__file__).resolve().parents[3]
TEMPLATE_ROOT = (
    REPO_ROOT
    / "teams"
    / "ascendc-fusion-ops-team"
    / "references"
    / "templates"
    / "direct_invoke"
)


def _render_template(template_path: Path, replacements: dict[str, str]) -> str:
    content = template_path.read_text(encoding="utf-8")
    for key, value in replacements.items():
        content = content.replace(f"{{{{{key}}}}}", value)
    return content


def _load_module(module_path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_bin(path: Path, data: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data.tofile(path)


def test_verify_result_template_rejects_stale_output(tmp_path: Path, capsys) -> None:
    verify_template = TEMPLATE_ROOT / "scripts" / "verify_result.py.tpl"
    verify_path = tmp_path / "verify_result.py"
    verify_path.write_text(
        _render_template(verify_template, {"op_name": "sample_op", "OpName": "SampleOp"}),
        encoding="utf-8",
    )

    module = _load_module(verify_path, "sample_verify_result")
    output_path = tmp_path / "output" / "output_y.bin"
    golden_path = tmp_path / "output" / "golden_y.bin"
    data = np.array([1.0, 2.0], dtype=np.float16)
    _write_bin(output_path, data)
    _write_bin(golden_path, data.copy())

    old_time = golden_path.stat().st_mtime - 60
    os.utime(output_path, (old_time, old_time))

    module.CHECKS = [("y", str(output_path), str(golden_path), np.float16, 1e-3, 1e-3)]

    assert module.main() == 1
    stdout = capsys.readouterr().out
    assert "Overall: FAILED" in stdout
    assert "stale" in stdout.lower() or "older than" in stdout.lower()


def test_build_sh_template_runs_binary_from_project_root(tmp_path: Path) -> None:
    build_template = TEMPLATE_ROOT / "build.sh.tpl"
    project_dir = tmp_path / "sample_op"
    project_dir.mkdir()
    build_sh = project_dir / "build.sh"
    build_sh.write_text(
        _render_template(build_template, {"op_name": "sample_op"}),
        encoding="utf-8",
    )
    build_sh.chmod(build_sh.stat().st_mode | stat.S_IXUSR)

    fake_bin = project_dir / "build" / "sample_op"
    fake_bin.parent.mkdir(parents=True, exist_ok=True)
    fake_bin.write_text(
        "#!/bin/bash\n"
        "set -e\n"
        "test -f input/input_x.bin\n"
        "mkdir -p output\n"
        "printf 'ok' > output/output_y.bin\n",
        encoding="utf-8",
    )
    fake_bin.chmod(fake_bin.stat().st_mode | stat.S_IXUSR)

    (project_dir / "input").mkdir()
    (project_dir / "input" / "input_x.bin").write_text("x", encoding="utf-8")
    (project_dir / "CMakeLists.txt").write_text("cmake_minimum_required(VERSION 3.16)\n", encoding="utf-8")

    fake_tools = tmp_path / "fake_tools"
    fake_tools.mkdir()
    fake_cmake = fake_tools / "cmake"
    fake_cmake.write_text(
        "#!/bin/bash\n"
        "set -e\n"
        "exit 0\n",
        encoding="utf-8",
    )
    fake_cmake.chmod(fake_cmake.stat().st_mode | stat.S_IXUSR)

    result = subprocess.run(
        ["bash", "build.sh", "--run"],
        cwd=project_dir,
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{fake_tools}:{os.environ['PATH']}"},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert (project_dir / "output" / "output_y.bin").exists(), result.stdout + result.stderr
