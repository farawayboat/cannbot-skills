#!/usr/bin/env python3
"""Regression tests for env_check.py CANN layout compatibility."""

from __future__ import annotations

from pathlib import Path

from scripts.fusion_ops import env_check


def _make_executable(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    path.chmod(0o755)


def test_resolve_cann_root_accepts_actual_toolkit_root(tmp_path: Path) -> None:
    cann_root = tmp_path / "cann-9.0.0"
    _make_executable(cann_root / "aarch64-linux" / "bin" / "ccec")
    (cann_root / "include").mkdir(parents=True)

    assert env_check.resolve_cann_root(str(cann_root)) == cann_root


def test_resolve_cann_root_descends_from_wrapper_directory(tmp_path: Path) -> None:
    wrapper = tmp_path / "Ascend"
    nested_root = wrapper / "cann-9.0.0" / "cann-9.0.0"
    _make_executable(nested_root / "aarch64-linux" / "bin" / "ccec")
    (nested_root / "include").mkdir(parents=True)

    assert env_check.resolve_cann_root(str(wrapper / "cann-9.0.0")) == nested_root


def test_check_ccec_finds_aarch64_linux_layout(tmp_path: Path) -> None:
    cann_root = tmp_path / "cann-9.0.0"
    ccec_path = cann_root / "aarch64-linux" / "bin" / "ccec"
    _make_executable(ccec_path)

    ok, message = env_check.check_ccec(str(cann_root))

    assert ok is True
    assert str(ccec_path) in message


def test_check_ccec_finds_bisheng_layout(tmp_path: Path) -> None:
    cann_root = tmp_path / "cann-9.0.0"
    ccec_path = cann_root / "tools" / "bisheng_compiler" / "bin" / "ccec"
    _make_executable(ccec_path)

    ok, message = env_check.check_ccec(str(cann_root))

    assert ok is True
    assert str(ccec_path) in message
