#!/usr/bin/env python3
"""Tests for benchmark command dispatch in the experiment CLI."""

import json
import sys
from argparse import Namespace
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.__main__ import build_parser, dispatch_benchmark_command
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


def test_dispatch_benchmark_command_uses_legacy_handler_for_v1_manifest(monkeypatch):
    manifest_path = PROJECT_ROOT / "scripts" / "fusion_ops" / "experiment" / "experiment.json"

    seen = {}

    def fake_cmd_status(args):
        seen["command"] = args.command
        seen["manifest"] = args.manifest
        seen["benchmark_name"] = getattr(args, "benchmark_name", None)
        return 17

    monkeypatch.setattr("scripts.fusion_ops.experiment.__main__.cmd_status", fake_cmd_status)

    result = dispatch_benchmark_command(
        Namespace(
            command="status",
            manifest=str(manifest_path),
            benchmark_name="op_create",
        )
    )

    assert result == 17
    assert seen["command"] == "status"
    assert seen["manifest"] == str(manifest_path)
    assert seen["benchmark_name"] == "op_create"


def test_dispatch_benchmark_command_uses_legacy_resume_for_v1_run_dir(monkeypatch, tmp_path: Path):
    run_dir = tmp_path / "run_001"
    run_dir.mkdir()
    manifest_path = PROJECT_ROOT / "scripts" / "fusion_ops" / "experiment" / "experiment.json"
    (run_dir / "manifest.json").write_text(manifest_path.read_text(encoding="utf-8"), encoding="utf-8")

    seen = {}

    def fake_cmd_resume(args):
        seen["command"] = args.command
        seen["manifest"] = args.manifest
        seen["run_dir"] = args.run_dir
        return 18

    monkeypatch.setattr("scripts.fusion_ops.experiment.__main__.cmd_resume", fake_cmd_resume)

    result = dispatch_benchmark_command(
        Namespace(
            command="resume",
            run_dir=str(run_dir),
            manifest=None,
            retry_failed=True,
            benchmark_name="op_create",
        )
    )

    assert result == 18
    assert seen["command"] == "resume"
    assert seen["manifest"] == str(run_dir / "manifest.json")
    assert seen["run_dir"] == str(run_dir)


def test_dispatch_benchmark_command_resolves_resume_manifest_from_run_dir(tmp_path: Path):
    run_dir = tmp_path / "run_001"
    run_dir.mkdir()
    manifest_path = run_dir / "manifest.json"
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

    def dispatch(args):
        seen["manifest_path"] = args.manifest_path
        return 0

    plugin = BenchmarkPlugin(
        name="op_create",
        register_commands=lambda _subparsers: None,
        load_spec=lambda path: {"loaded_from": path},
        dispatch=dispatch,
    )
    register_benchmark(plugin)

    result = dispatch_benchmark_command(
        Namespace(
            command="resume",
            run_dir=str(run_dir),
            manifest=None,
            retry_failed=True,
        )
    )

    assert result == 0
    assert seen["manifest_path"] == manifest_path


def test_dispatch_benchmark_command_routes_v2_resume_to_plugin_for_codex_runtime(
    monkeypatch, tmp_path: Path
):
    run_dir = tmp_path / "run_001"
    run_dir.mkdir()
    manifest_path = run_dir / "manifest.json"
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

    def dispatch(args):
        seen["command"] = args.command
        seen["manifest"] = args.manifest
        seen["manifest_path"] = args.manifest_path
        seen["runtime_provider"] = args.envelope.runtime.provider
        return 29

    plugin = BenchmarkPlugin(
        name="op_create",
        register_commands=lambda _subparsers: None,
        load_spec=lambda path: {"loaded_from": path},
        dispatch=dispatch,
    )
    register_benchmark(plugin)

    result = dispatch_benchmark_command(
        Namespace(
            command="resume",
            run_dir=str(run_dir),
            manifest=None,
            retry_failed=True,
        )
    )

    assert result == 29
    assert seen["command"] == "resume"
    assert seen["manifest"] == str(manifest_path)
    assert seen["manifest_path"] == manifest_path
    assert seen["runtime_provider"] == "codex"


def test_dispatch_benchmark_command_preserves_resume_error_path_when_run_manifest_missing(
    monkeypatch, tmp_path: Path
):
    run_dir = tmp_path / "run_001"
    run_dir.mkdir()

    seen = {}

    def fake_cmd_resume(args):
        seen["command"] = args.command
        seen["run_dir"] = args.run_dir
        seen["manifest"] = getattr(args, "manifest", None)
        return 31

    monkeypatch.setattr("scripts.fusion_ops.experiment.__main__.cmd_resume", fake_cmd_resume)

    result = dispatch_benchmark_command(
        Namespace(
            command="resume",
            run_dir=str(run_dir),
            manifest=None,
            retry_failed=True,
        )
    )

    assert result == 31
    assert seen["command"] == "resume"
    assert seen["run_dir"] == str(run_dir)
    assert seen["manifest"] is None


def test_build_parser_accepts_legacy_run_flags():
    parser = build_parser()

    args = parser.parse_args(["run", "manifest.json", "--op", "rsqrt", "--workers", "2"])

    assert args.command == "run"
    assert args.manifest == "manifest.json"
    assert args.op == "rsqrt"
    assert args.workers == 2


def test_build_parser_accepts_legacy_analyze_flags():
    parser = build_parser()

    args = parser.parse_args(["analyze", "manifest.json", "--gen-results", "out.json"])

    assert args.command == "analyze"
    assert args.manifest == "manifest.json"
    assert args.gen_results == "out.json"


def test_build_parser_accepts_legacy_resume_flags():
    parser = build_parser()

    args = parser.parse_args(["resume", "run_dir", "--retry-failed"])

    assert args.command == "resume"
    assert args.run_dir == "run_dir"
    assert args.retry_failed is True


def test_build_parser_uses_plugin_provided_registration():
    def register_commands(subparsers):
        parser = subparsers.add_parser("plugin-run", help="plugin command")
        parser.add_argument("manifest")

    plugin = BenchmarkPlugin(
        name="op_create",
        register_commands=register_commands,
        load_spec=lambda path: path,
        dispatch=lambda args: 0,
    )
    register_benchmark(plugin)

    parser = build_parser()
    args = parser.parse_args(["plugin-run", "manifest.json"])

    assert args.command == "plugin-run"
    assert args.manifest == "manifest.json"
    assert args.handler is dispatch_benchmark_command


def test_build_parser_keeps_core_commands_when_plugins_are_registered():
    def register_commands(subparsers):
        parser = subparsers.add_parser("plugin-run", help="plugin command")
        parser.add_argument("manifest")

    plugin = BenchmarkPlugin(
        name="op_create",
        register_commands=register_commands,
        load_spec=lambda path: path,
        dispatch=lambda args: 0,
    )
    register_benchmark(plugin)

    parser = build_parser()
    run_args = parser.parse_args(["run", "manifest.json", "--op", "rsqrt"])
    plugin_args = parser.parse_args(["plugin-run", "manifest.json"])

    assert run_args.command == "run"
    assert run_args.manifest == "manifest.json"
    assert run_args.op == "rsqrt"
    assert run_args.handler is dispatch_benchmark_command
    assert plugin_args.command == "plugin-run"
    assert plugin_args.manifest == "manifest.json"
    assert plugin_args.handler is dispatch_benchmark_command


def test_qualify_dispatches_without_manifest_when_plugin_is_bound():
    seen = {}

    def register_commands(subparsers):
        subparsers.add_parser("qualify", help="plugin-backed qualify")

    def dispatch(args):
        seen["command"] = args.command
        seen["platform"] = args.platform
        seen["plugin_name"] = args.benchmark_plugin.name
        seen["manifest"] = getattr(args, "manifest", None)
        return 41

    plugin = BenchmarkPlugin(
        name="op_create",
        register_commands=register_commands,
        load_spec=lambda path: {"loaded_from": path},
        dispatch=dispatch,
    )
    register_benchmark(plugin)

    parser = build_parser()
    args = parser.parse_args(["qualify", "--platform", "ascend950"])

    result = args.handler(args)

    assert result == 41
    assert seen["command"] == "qualify"
    assert seen["platform"] == "ascend950"
    assert seen["plugin_name"] == "op_create"
    assert seen["manifest"] is None
