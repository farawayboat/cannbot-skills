#!/usr/bin/env python3
"""Focused tests for benchmark-local op_create analyzer behavior."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.benchmarks.op_create.analyzer import analyze_experiment


def _make_experiment(provider: str):
    return SimpleNamespace(
        experiment_id="exp_001",
        description="benchmark-local analysis",
        backend=provider,
        target_soc="ascend950",
        runtime=SimpleNamespace(provider=provider),
    )


def _make_op(op_name: str = "relu"):
    return SimpleNamespace(op_name=op_name, repo="ops-nn", category="activation")


@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._run_gate_analysis",
    return_value={
        "post_spec": {"passed": True, "output": ""},
        "post_design": {"passed": True, "output": ""},
        "post_implement": {"passed": False, "output": "L4-vs-Design"},
    },
)
@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._try_code_diff",
    return_value=None,
)
@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._try_build_verify",
    return_value=None,
)
def test_codex_analysis_degrades_without_trace(mock_build, mock_diff, mock_gates):
    report = analyze_experiment(
        _make_experiment("codex"),
        [_make_op()],
        {
            "relu": {
                "status": "OK",
                "duration": 1.5,
                "steps": [{"stage": "session", "success": True, "duration": 1.5, "errors": []}],
                "session": {"provider": "codex"},
            }
        },
    )

    op_report = report["operators"][0]
    assert report["runtime"]["provider"] == "codex"
    assert op_report["trace"] is None
    assert op_report["session"]["provider"] == "codex"
    assert op_report["session"].get("session_id") is None


@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._run_gate_analysis",
    return_value={
        "post_spec": {"passed": True, "output": ""},
        "post_design": {"passed": True, "output": ""},
        "post_implement": {"passed": False, "output": "L4-vs-Design"},
    },
)
@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._try_code_diff",
    return_value=None,
)
@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._try_build_verify",
    return_value=None,
)
def test_claude_analysis_preserves_trace_when_present(mock_build, mock_diff, mock_gates):
    trace = {
        "stages": {
            "spec": {
                "coverage_pct": 92,
                "required_gaps": [],
                "advisories": [],
                "relevant_paths": ["docs/spec.md"],
            }
        },
        "total_required_gaps": 0,
    }
    report = analyze_experiment(
        _make_experiment("claude"),
        [_make_op("sin")],
        {
            "sin": {
                "status": "OK",
                "duration": 2.0,
                "steps": [{"stage": "session", "success": True, "duration": 2.0, "errors": []}],
                "trace": trace,
                "session": {"provider": "claude", "session_id": "sess_123", "trace_ref": "trace_abc"},
            }
        },
    )

    op_report = report["operators"][0]
    assert report["runtime"]["provider"] == "claude"
    assert op_report["trace"] == trace
    assert op_report["session"]["session_id"] == "sess_123"
    assert op_report["session"]["trace_ref"] == "trace_abc"


@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._run_gate_analysis",
    return_value={
        "post_spec": {"passed": True, "output": ""},
        "post_design": {"passed": True, "output": ""},
        "post_implement": {"passed": True, "output": ""},
    },
)
@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._try_code_diff",
    return_value=None,
)
@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._try_build_verify",
    return_value=None,
)
def test_session_only_timeline_appears_in_stage_funnel_and_markdown(
    mock_build,
    mock_diff,
    mock_gates,
):
    report = analyze_experiment(
        _make_experiment("codex"),
        [_make_op("relu")],
        {
            "relu": {
                "status": "OK",
                "duration": 1.0,
                "steps": [
                    {"stage": "session", "success": True, "duration": 1.0, "errors": []},
                ],
                "session": {"provider": "codex"},
            }
        },
    )

    funnel = report["cross_operator"]["stage_funnel"]
    assert "session" in funnel
    assert funnel["session"]["passed"] == 1

    md = __import__(
        "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer",
        fromlist=["render_analysis_md"],
    ).render_analysis_md(report)
    assert "## Stage Success Funnel" in md
    assert "| session | 1 | 0 | 1 | 1/1 |" in md


@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._run_gate_analysis",
    return_value={
        "post_spec": {"passed": True, "output": ""},
        "post_design": {"passed": True, "output": ""},
        "post_implement": {"passed": True, "output": ""},
    },
)
@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._try_code_diff",
    return_value=None,
)
@patch(
    "scripts.fusion_ops.experiment.benchmarks.op_create.analyzer._try_build_verify",
    return_value=None,
)
def test_failed_session_timeline_counts_failed_attempt(
    mock_build,
    mock_diff,
    mock_gates,
):
    report = analyze_experiment(
        _make_experiment("codex"),
        [_make_op("relu")],
        {
            "relu": {
                "status": "FAILED",
                "duration": 1.0,
                "steps": [
                    {
                        "stage": "session",
                        "success": False,
                        "duration": 1.0,
                        "errors": ["session aborted"],
                    },
                ],
                "session": {"provider": "codex"},
            }
        },
    )

    funnel = report["cross_operator"]["stage_funnel"]
    assert "session" in funnel
    assert funnel["session"]["attempts"] == 1
    assert funnel["session"]["failed"] == 1


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
