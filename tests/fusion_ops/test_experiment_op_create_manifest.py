#!/usr/bin/env python3
"""Tests for the op_create benchmark manifest loader and builtin registration."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.benchmarks import load_builtin_benchmarks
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
    assert spec.envelope.runtime.provider == "codex"
    assert spec.spec.target_soc == "ascend950"
    assert spec.spec.operators[0].op_name == "relu"


def test_load_builtin_benchmarks_registers_op_create_once():
    load_builtin_benchmarks()
    load_builtin_benchmarks()

    plugin = get_benchmark("op_create")

    assert list_benchmarks() == {"op_create": plugin}
    assert plugin.load_spec is load_spec
    assert plugin.name == "op_create"
