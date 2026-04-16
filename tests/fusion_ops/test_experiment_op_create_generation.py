#!/usr/bin/env python3
"""Focused generation tests for the op_create benchmark migration."""

from __future__ import annotations

import json
import sys
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def test_op_create_run_dispatch_uses_benchmark_run_path_for_codex_manifest(
    monkeypatch, tmp_path: Path
):
    from scripts.fusion_ops.experiment.benchmarks import load_builtin_benchmarks
    from scripts.fusion_ops.experiment.benchmarks.op_create import cli as op_create_cli
    from scripts.fusion_ops.experiment.benchmarks.op_create.manifest import load_spec
    from scripts.fusion_ops.experiment.registry import get_benchmark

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

    manifest = load_spec(manifest_path)
    seen: dict[str, object] = {}

    def fake_cmd_run(args):
        seen["command"] = args.command
        seen["benchmark_spec"] = args.benchmark_spec
        seen["op"] = args.op
        return 7

    monkeypatch.setattr(op_create_cli, "cmd_run", fake_cmd_run, raising=False)

    plugin = get_benchmark("op_create")
    result = plugin.dispatch(
        Namespace(
            command="run",
            manifest=str(manifest_path),
            envelope=manifest.envelope,
            benchmark_spec=manifest,
            op="relu",
            workers=1,
            skip_compile=False,
        )
    )

    assert result == 7
    assert seen["command"] == "run"
    assert seen["op"] == "relu"
    assert seen["benchmark_spec"] is manifest
    assert seen["benchmark_spec"].runtime.provider == "codex"


def test_cmd_run_uses_loaded_benchmark_spec_and_filters_op(monkeypatch, tmp_path: Path):
    from scripts.fusion_ops.config import cfg
    from scripts.fusion_ops.experiment.benchmarks.op_create import cli as op_create_cli
    from scripts.fusion_ops.experiment.benchmarks.op_create.manifest import load_spec

    manifest = load_spec(
        _write_codex_manifest(tmp_path / "manifest.json", runtime_model="gpt-5.4")
    )
    seen: list[tuple[str, str, Path | None]] = []

    def fail_load_spec(_path):
        raise AssertionError("cmd_run should reuse the loaded benchmark spec")

    def fake_generate_ai_version(operator, spec, *, output_dir=None):
        seen.append((operator.op_name, spec.runtime.provider, output_dir))
        return {"status": "OK", "session": {"runtime": spec.runtime.provider}}

    monkeypatch.setattr(op_create_cli, "load_spec", fail_load_spec)
    monkeypatch.setattr(op_create_cli, "generate_ai_version", fake_generate_ai_version)

    result = op_create_cli.cmd_run(
        Namespace(
            manifest=str(tmp_path / "manifest.json"),
            benchmark_spec=manifest,
            op="relu",
        )
    )

    assert result == 0
    assert seen == [("relu", "codex", cfg.output_dir / "relu")]


def test_run_operator_session_uses_manifest_runtime_provider(monkeypatch, tmp_path: Path):
    from scripts.fusion_ops.experiment.benchmarks.op_create import orchestrator
    from scripts.fusion_ops.experiment.benchmarks.op_create.manifest import load_spec

    manifest = load_spec(
        _write_codex_manifest(tmp_path / "manifest.json", runtime_model="gpt-5.4")
    )
    operator = manifest.spec.operators[0]
    seen: dict[str, object] = {}

    def fake_run_session(request, *, runtime_provider):
        seen["runtime_provider"] = runtime_provider
        seen["request"] = request
        return SimpleNamespace(
            success=True,
            output="ok",
            log_file=str(tmp_path / "session.log"),
            duration=1.25,
            timed_out=False,
            runtime="codex",
            session_id="session-123",
            trace_ref=None,
            metadata={"runtime_provider": runtime_provider},
        )

    monkeypatch.setattr(orchestrator, "run_session", fake_run_session)

    result = orchestrator.run_operator_session(operator, manifest, output_dir=tmp_path / operator.op_name)

    assert seen["runtime_provider"] == "codex"
    assert seen["request"].model == "gpt-5.4"
    assert seen["request"].log_prefix == operator.op_name
    assert seen["request"].capture_trace is True
    assert result["status"] == "OK"
    assert result["session"]["session_id"] == "session-123"
    assert result["session"]["runtime"] == "codex"


def test_generate_ai_version_snapshots_original_before_session(monkeypatch, tmp_path: Path):
    from scripts.fusion_ops.experiment.benchmarks.op_create import generator
    from scripts.fusion_ops.experiment.benchmarks.op_create.manifest import load_spec

    manifest = load_spec(
        _write_codex_manifest(tmp_path / "manifest.json", runtime_model="")
    )
    operator = manifest.spec.operators[0]
    events: list[tuple[str, Path]] = []

    def fake_snapshot_original(op, output_dir):
        events.append(("snapshot", output_dir))
        (output_dir / "original").mkdir(parents=True, exist_ok=True)
        return output_dir / "original"

    def fake_run_operator_session(op, spec, *, output_dir=None):
        events.append(("run", output_dir))
        return {"status": "OK", "session": {"runtime": spec.runtime.provider}}

    monkeypatch.setattr(generator, "snapshot_original", fake_snapshot_original)
    monkeypatch.setattr(generator, "run_operator_session", fake_run_operator_session)

    result = generator.generate_ai_version(operator, manifest, output_dir=tmp_path / operator.op_name)

    assert events == [
        ("snapshot", tmp_path / operator.op_name),
        ("run", tmp_path / operator.op_name),
    ]
    assert result["status"] == "OK"
    assert result["session"]["runtime"] == "codex"


def _write_codex_manifest(path: Path, *, runtime_model: str) -> Path:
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
    payload["runtime"]["model"] = runtime_model
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path
