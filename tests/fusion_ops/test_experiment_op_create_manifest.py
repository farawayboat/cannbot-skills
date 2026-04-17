#!/usr/bin/env python3
"""Tests for the op_create benchmark manifest loader and builtin registration."""

import sys
from pathlib import Path
from argparse import Namespace
import json

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.benchmarks import load_builtin_benchmarks
from scripts.fusion_ops.experiment.__main__ import dispatch_benchmark_command
from scripts.fusion_ops.experiment.benchmarks.op_create.manifest import load_spec
from scripts.fusion_ops.experiment.registry import clear_registry, get_benchmark, list_benchmarks


@pytest.fixture(autouse=True)
def isolate_registry_state():
    snapshot = list_benchmarks()
    clear_registry()
    try:
        yield
    finally:
        clear_registry()
        for plugin in snapshot.values():
            from scripts.fusion_ops.experiment.registry import register_benchmark

            register_benchmark(plugin)


def test_load_spec_parses_v2_envelope_fixture():
    manifest_path = (
        PROJECT_ROOT
        / "scripts"
        / "fusion_ops"
        / "experiment"
        / "benchmarks"
        / "op_create"
        / "manifests"
        / "smoke_test.json"
    )

    spec = load_spec(manifest_path)

    assert spec.envelope.schema_version == 2
    assert spec.envelope.benchmark == "op_create"
    assert spec.envelope.meta["experiment_id"] == "smoke_test"
    assert spec.envelope.runtime.provider == "claude"
    assert spec.envelope.runtime.model == ""
    assert spec.spec.target_soc == "ascend950"
    assert spec.spec.operators[0].op_name == "relu"


def test_load_builtin_benchmarks_registers_op_create_once():
    load_builtin_benchmarks()
    load_builtin_benchmarks()

    plugin = get_benchmark("op_create")

    assert list_benchmarks() == {"op_create": plugin}
    assert plugin.load_spec is load_spec
    assert plugin.name == "op_create"


def test_op_create_dispatch_routes_qualify_to_local_handler(monkeypatch):
    load_builtin_benchmarks()

    seen = {}

    def fake_cmd_qualify(args):
        seen["command"] = args.command
        seen["platform"] = args.platform
        return 19

    from scripts.fusion_ops.experiment.benchmarks.op_create import cli as op_create_cli

    monkeypatch.setattr(op_create_cli, "cmd_qualify", fake_cmd_qualify)

    plugin = get_benchmark("op_create")
    result = plugin.dispatch(
        Namespace(
            command="qualify",
            benchmark_name="op_create",
            manifest=None,
            platform="ascend950",
        )
    )

    assert result == 19
    assert seen["command"] == "qualify"
    assert seen["platform"] == "ascend950"


def test_op_create_manifest_backed_dispatch_loads_v2_manifest(capsys):
    load_builtin_benchmarks()

    manifest_path = (
        PROJECT_ROOT
        / "scripts"
        / "fusion_ops"
        / "experiment"
        / "benchmarks"
        / "op_create"
        / "manifests"
        / "smoke_test.json"
    )

    plugin = get_benchmark("op_create")
    result = plugin.dispatch(
        Namespace(
            command="status",
            benchmark_name="op_create",
            manifest=str(manifest_path),
        )
    )

    captured = capsys.readouterr()

    assert result == 0
    assert "Experiment: smoke_test" in captured.out
    assert "Operators: 1" in captured.out


def test_op_create_run_uses_new_benchmark_path_for_codex_runtime(tmp_path: Path, monkeypatch):
    load_builtin_benchmarks()

    source_manifest = (
        PROJECT_ROOT
        / "scripts"
        / "fusion_ops"
        / "experiment"
        / "benchmarks"
        / "op_create"
        / "manifests"
        / "smoke_test.json"
    )
    payload = json.loads(source_manifest.read_text(encoding="utf-8"))
    payload["runtime"]["provider"] = "codex"
    payload["runtime"]["model"] = "gpt-5.4"

    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    seen = {}

    def fake_cmd_run(args):
        seen["command"] = args.command
        seen["benchmark_spec"] = args.benchmark_spec
        return 41

    from scripts.fusion_ops.experiment.benchmarks.op_create import cli as op_create_cli

    monkeypatch.setattr(op_create_cli, "cmd_run", fake_cmd_run)

    result = dispatch_benchmark_command(
        Namespace(
            command="run",
            manifest=str(manifest_path),
        )
    )

    assert result == 41
    assert seen["command"] == "run"
    assert seen["benchmark_spec"].runtime.provider == "codex"


def test_op_create_resume_allows_codex_runtime(tmp_path: Path, monkeypatch):
    load_builtin_benchmarks()

    source_manifest = (
        PROJECT_ROOT
        / "scripts"
        / "fusion_ops"
        / "experiment"
        / "benchmarks"
        / "op_create"
        / "manifests"
        / "smoke_test.json"
    )
    payload = json.loads(source_manifest.read_text(encoding="utf-8"))
    payload["runtime"]["provider"] = "codex"
    payload["runtime"]["model"] = "gpt-5.4"

    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    seen = {}

    def fake_cmd_resume(args):
        seen["command"] = args.command
        seen["provider"] = args.envelope.runtime.provider
        seen["manifest"] = args.manifest
        return 53

    from scripts.fusion_ops.experiment.benchmarks.op_create import cli as op_create_cli

    monkeypatch.setattr(op_create_cli, "cmd_resume", fake_cmd_resume)

    result = dispatch_benchmark_command(
        Namespace(
            command="resume",
            manifest=str(manifest_path),
            run_dir=str(tmp_path / "run_001"),
            retry_failed=True,
        )
    )

    assert result == 53
    assert seen["command"] == "resume"
    assert seen["provider"] == "codex"
    assert seen["manifest"] == str(manifest_path)
