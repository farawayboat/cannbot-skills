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
    from scripts.fusion_ops.experiment import history as experiment_history
    from scripts.fusion_ops.experiment.benchmarks.op_create import report as experiment_report
    from scripts.fusion_ops.experiment import resume as experiment_resume

    manifest = load_spec(
        _write_codex_manifest(tmp_path / "manifest.json", runtime_model="gpt-5.4")
    )
    seen: dict[str, object] = {}

    class FakeProgress:
        instances: list["FakeProgress"] = []

        def __init__(self):
            self.events: list[tuple[str, str | None]] = []
            FakeProgress.instances.append(self)

        @classmethod
        def create(cls, run_id, operator_names, run_dir):
            seen["progress_create"] = (run_id, list(operator_names), run_dir)
            return cls()

        def set_current(self, op_name):
            self.events.append(("current", op_name))

        def mark_completed(self, op_name):
            self.events.append(("completed", op_name))

        def mark_failed(self, op_name, reason):
            self.events.append(("failed", op_name))
            self.events.append(("reason", reason))

        def finish(self):
            self.events.append(("finish", None))

    def fake_generate_ai_version(operator, spec, *, output_dir=None):
        seen["generate"] = (operator.op_name, spec.runtime.provider, output_dir)
        return {"status": "OK", "session": {"runtime": spec.runtime.provider}}

    def fake_save_gen_results(exp, gen_results):
        seen["gen_results"] = dict(gen_results)
        return cfg.output_dir / "experiments" / exp.experiment_id / "gen_results.json"

    def fake_run_analysis(exp, ops, gen_results):
        seen["analysis"] = (exp.experiment_id, [op.op_name for op in ops], dict(gen_results))

    assert (
        op_create_cli.evaluate_operator.__module__
        == "scripts.fusion_ops.experiment.benchmarks.op_create.evaluator"
    )

    monkeypatch.setattr(op_create_cli, "generate_ai_version", fake_generate_ai_version)
    monkeypatch.setattr(op_create_cli, "_save_gen_results", fake_save_gen_results)
    monkeypatch.setattr(op_create_cli, "_run_analysis", fake_run_analysis)
    monkeypatch.setattr(experiment_history, "create_run_id", lambda experiment_id: f"{experiment_id}_run")
    monkeypatch.setattr(experiment_history, "capture_system_snapshot", lambda: {"git_commit": "abc123"})
    monkeypatch.setattr(experiment_history, "save_run", lambda run_data: seen.setdefault("save_run", run_data))
    monkeypatch.setattr(experiment_resume, "Progress", FakeProgress)

    evaluate_calls: list[tuple[str, str]] = []
    report_calls: list[str] = []
    summary_calls: list[str] = []

    def fake_evaluate_operator(op, exp, gen_result=None):
        evaluate_calls.append((op.op_name, exp.experiment_id))
        return {"op_name": op.op_name, "score": 99}

    def fake_write_operator_report(result, output_dir):
        report_calls.append(str(output_dir))

    def fake_write_experiment_summary(exp, all_results):
        summary_calls.append(exp.experiment_id)
        return {"avg_score": 99, "experiment_passed": True}

    monkeypatch.setattr(op_create_cli, "evaluate_operator", fake_evaluate_operator)
    monkeypatch.setattr(experiment_report, "write_operator_report", fake_write_operator_report)
    monkeypatch.setattr(experiment_report, "write_experiment_summary", fake_write_experiment_summary)

    result = op_create_cli.cmd_run(
        Namespace(
            manifest=str(tmp_path / "manifest.json"),
            benchmark_spec=manifest,
            op="relu",
            workers=2,
            skip_compile=False,
        )
    )

    assert result == 0
    assert seen["progress_create"][0] == "smoke_test_run"
    assert seen["progress_create"][1] == ["relu"]
    assert seen["generate"] == ("relu", "codex", cfg.output_dir / "relu")
    assert seen["gen_results"]["relu"]["status"] == "OK"
    assert seen["analysis"][0] == "smoke_test"
    assert evaluate_calls == [("relu", "smoke_test")]
    assert report_calls == [str(cfg.output_dir / "relu")]
    assert summary_calls == []
    assert seen["save_run"]["experiment_id"] == "smoke_test"
    assert seen["save_run"]["git_commit"] == "abc123"
    assert ("finish", None) in FakeProgress.instances[0].events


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
    assert seen["request"].cwd == PROJECT_ROOT
    assert seen["request"].log_dir == tmp_path / operator.op_name / "logs"
    assert seen["request"].model == "gpt-5.4"
    assert seen["request"].log_prefix == operator.op_name
    assert seen["request"].capture_trace is True
    assert str(tmp_path / operator.op_name / "original") in seen["request"].prompt
    assert "./original" not in seen["request"].prompt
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
    stale_file = tmp_path / operator.op_name / "spec.json"
    stale_file.parent.mkdir(parents=True, exist_ok=True)
    stale_file.write_text("stale", encoding="utf-8")

    def fake_snapshot_original(op, output_dir):
        events.append(("snapshot", output_dir))
        (output_dir / "original").mkdir(parents=True, exist_ok=True)
        return output_dir / "original"

    def fake_hide_original(op_name, repo, category):
        events.append(("hide", tmp_path / op_name))
        return True

    def fake_restore_original(op_name):
        events.append(("restore", tmp_path / op_name))

    def fake_run_operator_session(op, spec, *, output_dir=None, cwd=None):
        events.append(("run", cwd))
        return {"status": "OK", "session": {"runtime": spec.runtime.provider}}

    monkeypatch.setattr(generator, "snapshot_original", fake_snapshot_original)
    monkeypatch.setattr(generator, "_hide_original", fake_hide_original)
    monkeypatch.setattr(generator, "_restore_original", fake_restore_original)
    monkeypatch.setattr(generator, "run_operator_session", fake_run_operator_session)

    result = generator.generate_ai_version(operator, manifest, output_dir=tmp_path / operator.op_name)

    assert events == [
        ("snapshot", tmp_path / operator.op_name),
        ("hide", tmp_path / operator.op_name),
        ("run", PROJECT_ROOT),
        ("restore", tmp_path / operator.op_name),
    ]
    assert result["status"] == "OK"
    assert result["session"]["runtime"] == "codex"
    assert not stale_file.exists()


def test_run_generation_with_progress_keeps_going_after_operator_failure(monkeypatch):
    from scripts.fusion_ops.experiment.benchmarks.op_create import cli as op_create_cli

    op_ok = SimpleNamespace(op_name="relu")
    op_bad = SimpleNamespace(op_name="add")
    progress_events: list[tuple[str, str]] = []

    class FakeProgress:
        def set_current(self, op_name):
            progress_events.append(("current", op_name))

        def mark_completed(self, op_name):
            progress_events.append(("completed", op_name))

        def mark_failed(self, op_name, reason):
            progress_events.append(("failed", op_name))

    def fake_generate_one(op, manifest):
        if op.op_name == "add":
            raise RuntimeError("boom")
        return op, {"status": "OK", "session": {"runtime": "codex"}}

    monkeypatch.setattr(op_create_cli, "_generate_one", fake_generate_one)

    results = op_create_cli._run_generation_with_progress(
        SimpleNamespace(experiment_id="exp"),
        SimpleNamespace(),
        [op_ok, op_bad],
        2,
        FakeProgress(),
    )

    assert results["relu"]["status"] == "OK"
    assert results["add"]["status"] == "FAILED"
    assert results["add"]["error"] == "boom"
    assert ("completed", "relu") in progress_events
    assert ("failed", "add") in progress_events


def test_cmd_run_v1_manifest_maps_legacy_backend_to_valid_runtime_provider(
    monkeypatch, tmp_path: Path
):
    from scripts.fusion_ops.experiment import __main__ as experiment_main
    from scripts.fusion_ops.experiment.benchmarks.op_create import orchestrator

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
    spec = payload["spec"]

    seen: list[str] = []

    def fake_run_session(request, *, runtime_provider):
        seen.append(runtime_provider)
        return SimpleNamespace(
            success=True,
            output="ok",
            log_file=str(tmp_path / "session.log"),
            duration=0.5,
            timed_out=False,
            runtime=runtime_provider,
            session_id="session-compat",
            trace_ref=None,
            metadata={},
        )

    class FakeCLI:
        @staticmethod
        def cmd_run(args):
            operator = args.benchmark_spec.spec.operators[0]
            orchestrator.run_operator_session(operator, args.benchmark_spec, output_dir=tmp_path / operator.op_name)
            return 0

    monkeypatch.setattr(orchestrator, "run_session", fake_run_session)
    monkeypatch.setattr(experiment_main, "_op_create_cli", lambda: FakeCLI)

    for backend, expected_provider in [("minimax", "opencode"), ("cannsim", "claude")]:
        manifest_path = tmp_path / f"{backend}.json"
        manifest_path.write_text(
            json.dumps(
                {
                    "experiment_id": f"compat-{backend}",
                    "description": "compat test",
                    "backend": backend,
                    "model": "",
                    "cann": spec["cann"],
                    "target_soc": spec["target_soc"],
                    "operators": spec["operators"],
                    "test_matrix": spec["test_matrix"],
                    "scoring": spec["scoring"],
                    "thresholds": spec["thresholds"],
                    "skip_compile": spec.get("skip_compile", False),
                }
            ),
            encoding="utf-8",
        )

        result = experiment_main.cmd_run(
            Namespace(
                manifest=str(manifest_path),
                op=None,
                workers=1,
                skip_compile=False,
            )
        )

        assert result == 0
        assert seen[-1] == expected_provider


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
