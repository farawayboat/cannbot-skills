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
from scripts.fusion_ops.experiment import __main__ as experiment_main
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


def test_op_create_dispatch_bridges_legacy_command_handler(monkeypatch):
    load_builtin_benchmarks()

    seen = {}

    def fake_cmd_qualify(args):
        seen["command"] = args.command
        seen["benchmark_name"] = getattr(args, "benchmark_name", None)
        return 19

    monkeypatch.setattr(experiment_main, "cmd_qualify", fake_cmd_qualify)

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
    assert seen["benchmark_name"] == "op_create"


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

    assert result is None
    assert "Experiment: smoke_test" in captured.out
    assert "Operators: 1" in captured.out


def test_op_create_run_rejects_codex_runtime_in_legacy_bridge(tmp_path: Path, monkeypatch):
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

    def fail_cmd_run(_args):
        raise AssertionError("legacy run handler should not be reached")

    monkeypatch.setattr(experiment_main, "cmd_run", fail_cmd_run)

    with pytest.raises(ValueError, match="legacy bridge only supports runtime.provider='claude'"):
        dispatch_benchmark_command(
            Namespace(
                command="run",
                manifest=str(manifest_path),
            )
        )
