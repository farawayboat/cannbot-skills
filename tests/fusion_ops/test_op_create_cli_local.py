#!/usr/bin/env python3
"""Focused tests for benchmark-local op_create CLI command execution."""

from __future__ import annotations

import json
import sys
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.benchmarks.op_create import cli


def _make_experiment():
    return SimpleNamespace(
        experiment_id="exp_001",
        description="cli-local",
        target_soc="ascend950",
        operators=[SimpleNamespace(op_name="relu", repo="ops-nn", category="activation")],
        skip_compile=False,
        test_cases=[([4, 1024], "fp16")],
    )


def test_benchmark_local_modules_do_not_import_legacy_experiment_wrappers():
    benchmark_dir = (
        PROJECT_ROOT
        / "scripts"
        / "fusion_ops"
        / "experiment"
        / "benchmarks"
        / "op_create"
    )
    forbidden_imports = {
        "report.py": "scripts.fusion_ops.experiment.report",
        "code_review.py": "scripts.fusion_ops.experiment.code_review",
        "optimizer.py": "scripts.fusion_ops.experiment.optimizer",
        "manifest_builder.py": "scripts.fusion_ops.experiment.manifest_builder",
        "cannsim.py": "scripts.fusion_ops.experiment.cannsim",
    }

    for filename, forbidden in forbidden_imports.items():
        source = (benchmark_dir / filename).read_text(encoding="utf-8")
        assert forbidden not in source, f"{filename} still imports legacy module {forbidden}"


def _write_analysis_json(root: Path, experiment_id: str) -> dict:
    exp_dir = root / "experiments" / experiment_id
    exp_dir.mkdir(parents=True, exist_ok=True)
    (exp_dir / "analysis.json").write_text("{}", encoding="utf-8")
    return {"ok": True}


def test_cmd_analyze_uses_legacy_manifest_types_and_local_analyzer(tmp_path: Path):
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text("{}", encoding="utf-8")
    gen_results_path = tmp_path / "gen_results.json"
    gen_results_path.write_text(json.dumps({"relu": {"status": "OK"}}), encoding="utf-8")

    exp = _make_experiment()
    report = {"experiment_id": exp.experiment_id, "operators": [], "cross_operator": {}}

    with patch("scripts.fusion_ops.experiment.manifest.Experiment.load", return_value=exp), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer.analyze_experiment",
        return_value=report,
    ) as mock_analyze, patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer.render_analysis_md",
        return_value="# analysis",
    ) as mock_render:
        result = cli.cmd_analyze(
            Namespace(
                manifest=str(manifest_path),
                op=None,
                gen_results=str(gen_results_path),
            )
        )

    assert result == 0
    assert mock_analyze.called
    assert mock_render.called
    out_dir = cli.cfg.output_dir / "experiments" / exp.experiment_id
    assert (out_dir / "analysis.json").exists()
    assert (out_dir / "analysis.md").exists()


def test_cmd_qualify_manifest_mode_uses_legacy_experiment_types(tmp_path: Path):
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text("{}", encoding="utf-8")
    out_path = tmp_path / "qualify.json"

    exp = _make_experiment()
    exp.operators = [
        SimpleNamespace(op_name="relu", repo="ops-nn", category="activation"),
        SimpleNamespace(op_name="sigmoid", repo="ops-nn", category="activation"),
    ]

    with patch("scripts.fusion_ops.experiment.manifest.Experiment.load", return_value=exp), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.qualify_manifest",
        return_value={
            "qualified_at": "2026-01-01T00:00:00+00:00",
            "platform": "ascend950",
            "total_scanned": 1,
            "qualified": 1,
            "operators": {"relu": {"status": "qualified"}},
        },
    ) as mock_qualify:
        result = cli.cmd_qualify(
            Namespace(
                manifest=str(manifest_path),
                cann=str(tmp_path / "cann"),
                pattern=None,
                repo=None,
                complexity=None,
                platform=None,
                out=str(out_path),
            )
        )

    assert result == 0
    assert mock_qualify.called
    assert out_path.exists()


def test_run_analysis_uses_local_analyzer(tmp_path: Path, monkeypatch):
    exp = _make_experiment()
    ops = exp.operators
    gen_results = {"relu": {"status": "OK"}}

    monkeypatch.setattr(cli.cfg, "output_dir", tmp_path)

    expected_report = {"experiment_id": exp.experiment_id, "operators": [], "cross_operator": {}}
    with patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer.analyze_experiment",
        return_value=expected_report,
    ) as mock_analyze, patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer.render_analysis_md",
        return_value="# analysis",
    ) as mock_render, patch(
        "scripts.fusion_ops.experiment.__main__._run_analysis",
        side_effect=AssertionError("legacy analysis path should not be used"),
    ):
        report = cli._run_analysis(exp, ops, gen_results)

    assert report == expected_report
    assert mock_analyze.called
    assert mock_render.called
    exp_dir = tmp_path / "experiments" / exp.experiment_id
    assert (exp_dir / "analysis.json").exists()
    assert (exp_dir / "analysis.md").exists()


def test_save_gen_results_is_local_and_does_not_use_root_helper(tmp_path: Path, monkeypatch):
    exp = _make_experiment()
    gen_results = {"relu": {"status": "OK"}}

    monkeypatch.setattr(cli.cfg, "output_dir", tmp_path)

    with patch(
        "scripts.fusion_ops.experiment.__main__._save_gen_results",
        side_effect=AssertionError("root helper should not be used"),
    ):
        result_path = cli._save_gen_results(exp, gen_results)

    assert result_path == tmp_path / "experiments" / exp.experiment_id / "gen_results.json"
    assert json.loads(result_path.read_text(encoding="utf-8")) == gen_results


def test_optimizer_add_expected_input_uses_fusion_ops_expected_inputs_path(tmp_path: Path, monkeypatch):
    from scripts.fusion_ops.experiment.benchmarks.op_create import optimizer

    monkeypatch.setattr(optimizer, "PROJECT_ROOT", tmp_path)
    target = tmp_path / "scripts" / "fusion_ops" / "generate" / "expected_inputs.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        'EXPECTED_INPUTS = {\n'
        '    "implement": [\n'
        "    ],\n"
        "}\n",
        encoding="utf-8",
    )

    assert optimizer._resolve_target_file({"change_type": "add_expected_input"}) == target
    assert optimizer._apply_single_expected_input(
        "implement",
        {"name": "relu", "path_fragment": "ops-nn/activation/relu", "required": True},
    )
    assert "ops-nn/activation/relu" in target.read_text(encoding="utf-8")


def test_build_cannsim_env_uses_passed_cann_root_for_driver_paths(monkeypatch):
    from scripts.fusion_ops.experiment.benchmarks.op_create import cannsim

    monkeypatch.setattr(cannsim.cfg, "cann_home", Path("/global/Ascend/ascend-toolkit/latest"))
    custom_cann = Path("/custom/Ascend/ascend-toolkit/latest")

    env = cannsim._build_cannsim_env(custom_cann, "vendor_math", "Ascend950")

    ld_paths = env["LD_LIBRARY_PATH"].split(":")
    assert "/custom/Ascend/driver/lib64" in ld_paths
    assert "/custom/Ascend/driver/lib64/common" in ld_paths
    assert "/custom/Ascend/driver/lib64/driver" in ld_paths
    assert "/global/Ascend/driver/lib64" not in ld_paths


def test_cmd_auto_saves_reviewed_results(tmp_path: Path, monkeypatch):
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text("{}", encoding="utf-8")

    exp = _make_experiment()
    exp.skip_compile = True
    exp.operators = [SimpleNamespace(op_name="relu", repo="ops-nn", category="activation")]

    monkeypatch.setattr(cli.cfg, "output_dir", tmp_path)
    monkeypatch.setattr("scripts.fusion_ops.experiment.__main__.OUTPUT_DIR", tmp_path)

    gen_results = {"relu": {"status": "OK", "steps": []}}
    with patch("scripts.fusion_ops.experiment.manifest.Experiment.load", return_value=exp), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.manifest.load_spec",
        return_value=SimpleNamespace(spec=SimpleNamespace(target_soc="ascend950")),
    ), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.cli._run_generation_with_progress",
        return_value=gen_results,
    ), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.code_review.review_all_operators",
        return_value={"relu": {"status": "FAILED", "score": 0, "issues": ["x"]}},
    ), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.cli._run_analysis",
        side_effect=lambda _exp, _ops, _gen_results: _write_analysis_json(tmp_path, exp.experiment_id),
    ), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.optimizer.optimize_experiment",
        return_value={"applied": [], "skipped": [], "review_items_count": 0, "downgraded": [], "proposals": [], "status": "ok"},
    ):
        result = cli.cmd_auto(
            Namespace(
                manifest=str(manifest_path),
                workers=1,
                max_rounds=1,
                skip_compile=True,
            )
        )

    assert result == 0
    gen_results_path = tmp_path / "experiments" / exp.experiment_id / "gen_results.json"
    saved = json.loads(gen_results_path.read_text(encoding="utf-8"))
    assert saved["relu"].get("review") is not None


def test_cmd_auto_finishes_each_round_progress(tmp_path: Path, monkeypatch):
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text("{}", encoding="utf-8")

    exp = _make_experiment()
    exp.operators = [
        SimpleNamespace(op_name="relu", repo="ops-nn", category="activation"),
        SimpleNamespace(op_name="sigmoid", repo="ops-nn", category="activation"),
    ]

    monkeypatch.setattr(cli.cfg, "output_dir", tmp_path)
    monkeypatch.setattr("scripts.fusion_ops.experiment.__main__.OUTPUT_DIR", tmp_path)

    gen_rounds = iter([
        {
            "relu": {"status": "OK", "steps": []},
            "sigmoid": {"status": "FAILED", "steps": []},
        },
        {
            "relu": {"status": "OK", "steps": []},
            "sigmoid": {"status": "FAILED", "steps": []},
        },
    ])

    with patch("scripts.fusion_ops.experiment.manifest.Experiment.load", return_value=exp), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.manifest.load_spec",
        return_value=SimpleNamespace(spec=SimpleNamespace(target_soc="ascend950")),
    ), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.cli._run_generation_with_progress",
        side_effect=lambda *_args, **_kwargs: next(gen_rounds),
    ), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.cli._run_analysis",
        side_effect=lambda _exp, _ops, _gen_results: _write_analysis_json(tmp_path, exp.experiment_id),
    ), patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.optimizer.optimize_experiment",
        side_effect=[
            {"applied": [{"id": 1}], "skipped": [], "review_items_count": 0, "downgraded": [], "proposals": [], "status": "ok"},
        ],
    ):
        result = cli.cmd_auto(
            Namespace(
                manifest=str(manifest_path),
                workers=1,
                max_rounds=2,
                skip_compile=False,
            )
        )

    assert result == 0
    progress1 = json.loads((tmp_path / "experiments" / exp.experiment_id / "auto_1" / "progress.json").read_text(encoding="utf-8"))
    progress2 = json.loads((tmp_path / "experiments" / exp.experiment_id / "auto_2" / "progress.json").read_text(encoding="utf-8"))
    assert progress1["status"] == "completed"
    assert progress2["status"] == "completed"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
