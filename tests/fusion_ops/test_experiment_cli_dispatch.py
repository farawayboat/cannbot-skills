#!/usr/bin/env python3
"""Tests for benchmark command dispatch in the experiment CLI."""

import json
import sys
from argparse import Namespace
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.__main__ import dispatch_benchmark_command
from scripts.fusion_ops.experiment.registry import (
    BenchmarkPlugin,
    clear_registry,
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


def test_dispatch_benchmark_command_loads_envelope_and_calls_plugin(tmp_path: Path):
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "benchmark": "op_create",
                "runtime": {
                    "provider": "codex",
                    "model": "gpt-5.4",
                },
                "spec": {},
            }
        ),
        encoding="utf-8",
    )

    seen = {}

    def register_commands(_subparsers):
        return None

    def load_spec(path: Path):
        seen["load_spec_path"] = path
        return {"loaded_from": path}

    def dispatch(args):
        seen["command"] = args.command
        seen["manifest"] = args.manifest
        seen["envelope"] = args.envelope
        seen["plugin"] = args.benchmark_plugin
        return 23

    plugin = BenchmarkPlugin(
        name="op_create",
        register_commands=register_commands,
        load_spec=load_spec,
        dispatch=dispatch,
    )
    register_benchmark(plugin)

    result = dispatch_benchmark_command(
        Namespace(
            command="run",
            manifest=str(manifest_path),
        )
    )

    assert result == 23
    assert seen["command"] == "run"
    assert seen["manifest"] == str(manifest_path)
    assert seen["load_spec_path"] == manifest_path
    assert seen["envelope"].schema_version == 2
    assert seen["envelope"].benchmark == "op_create"
    assert seen["envelope"].runtime.provider == "codex"
    assert seen["envelope"].source_path == manifest_path
    assert seen["plugin"] is plugin
