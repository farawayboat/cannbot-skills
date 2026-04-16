#!/usr/bin/env python3
"""Tests for the experiment manifest envelope and benchmark registry."""

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import scripts.fusion_ops.experiment as experiment_pkg
from scripts.fusion_ops.experiment.manifest_envelope import (
    ManifestEnvelope,
    RuntimeConfig,
    load_manifest_envelope,
)
from scripts.fusion_ops.experiment.registry import (
    BenchmarkPlugin,
    clear_registry,
    get_benchmark,
    list_benchmarks,
    register_benchmark,
)


@pytest.fixture(autouse=True)
def isolate_registry_state():
    snapshot = list_benchmarks()
    clear_registry()
    try:
        yield
    finally:
        clear_registry()
        for plugin in snapshot.values():
            register_benchmark(plugin)


def test_load_manifest_envelope_from_v2_json(tmp_path: Path):
    manifest_path = tmp_path / "manifest.json"
    manifest_payload = {
        "schema_version": 2,
        "benchmark": "op_create",
        "meta": {
            "experiment_id": "smoke",
            "description": "demo",
        },
        "runtime": {
            "provider": "codex",
            "model": "gpt-5.4",
            "sandbox_mode": "sandbox",
            "max_turns": 12,
            "allowed_tools": ["read_file", "bash"],
        },
        "spec": {
            "target_soc": "ascend950",
        },
    }
    manifest_path.write_text(json.dumps(manifest_payload), encoding="utf-8")

    envelope = load_manifest_envelope(manifest_path)

    assert envelope == ManifestEnvelope(
        schema_version=2,
        benchmark="op_create",
        meta={
            "experiment_id": "smoke",
            "description": "demo",
        },
        runtime=RuntimeConfig(
            provider="codex",
            model="gpt-5.4",
            sandbox_mode="sandbox",
            max_turns=12,
            allowed_tools=["read_file", "bash"],
        ),
        spec={"target_soc": "ascend950"},
        source_path=manifest_path,
    )


def test_registry_round_trip_registration_and_lookup():
    def register_commands(_subparsers):
        return None

    def load_spec(_path):
        return {"spec": "loaded"}

    def dispatch(_args):
        return 7

    plugin = BenchmarkPlugin(
        name="op_create",
        register_commands=register_commands,
        load_spec=load_spec,
        dispatch=dispatch,
    )

    register_benchmark(plugin)

    assert get_benchmark("op_create") is plugin
    assert list_benchmarks() == {"op_create": plugin}
    assert plugin.register_commands is register_commands
    assert plugin.load_spec is load_spec
    assert plugin.dispatch is dispatch


def test_duplicate_benchmark_registration_raises():
    def register_commands(_subparsers):
        return None

    def load_spec(_path):
        return {"spec": "loaded"}

    def dispatch(_args):
        return 7

    plugin = BenchmarkPlugin(
        name="op_create",
        register_commands=register_commands,
        load_spec=load_spec,
        dispatch=dispatch,
    )

    register_benchmark(plugin)

    with pytest.raises(ValueError, match=r"^benchmark already registered: op_create$"):
        register_benchmark(plugin)


def test_missing_benchmark_raises_key_error():
    with pytest.raises(KeyError, match=r"^'unknown benchmark: missing_benchmark'$"):
        get_benchmark("missing_benchmark")


def test_package_re_exports():
    assert experiment_pkg.ManifestEnvelope is ManifestEnvelope
    assert experiment_pkg.RuntimeConfig is RuntimeConfig
    assert experiment_pkg.load_manifest_envelope is load_manifest_envelope
    assert experiment_pkg.BenchmarkPlugin is BenchmarkPlugin
    assert experiment_pkg.register_benchmark is register_benchmark
