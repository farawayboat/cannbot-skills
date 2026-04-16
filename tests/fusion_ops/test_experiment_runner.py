import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))


def test_codex_runtime_builds_expected_command():
    from scripts.fusion_ops.experiment.runner import CodexRuntime, SessionRequest

    request = SessionRequest(
        prompt="hello",
        cwd="/tmp/project",
        model="gpt-5.1",
        timeout=30,
        log_dir=None,
        log_prefix="session",
        sandbox_mode="workspace-write",
        max_turns=None,
        allowed_tools=None,
        capture_trace=False,
    )

    command = CodexRuntime().build_command(request)

    assert command[:2] == ["codex", "exec"]
    assert command[2:4] == ["--cd", "/tmp/project"]
    assert command[4:6] == ["--model", "gpt-5.1"]
    assert command[6:8] == ["--sandbox", "workspace-write"]
    assert command[8] == "hello"


def test_claude_runtime_builds_expected_command():
    from scripts.fusion_ops.experiment.runner import ClaudeRuntime, SessionRequest

    request = SessionRequest(
        prompt="hello",
        cwd="/tmp/project",
        model="claude-sonnet-4-6",
        timeout=30,
        log_dir=None,
        log_prefix="session",
        sandbox_mode=None,
        max_turns=12,
        allowed_tools=["Read", "Write"],
        capture_trace=False,
    )

    command = ClaudeRuntime().build_command(request)

    assert command[:2] == ["claude", "-p"]
    assert command[2] == "hello"
    assert command[3:5] == ["--model", "claude-sonnet-4-6"]
    assert command[5:7] == ["--allowedTools", "Read,Write"]
    assert command[7:9] == ["--max-turns", "12"]


def test_opencode_runtime_builds_expected_command():
    from scripts.fusion_ops.experiment.runner import OpenCodeRuntime, SessionRequest

    request = SessionRequest(
        prompt="hello",
        cwd="/tmp/project",
        model="qwen3-coder",
        timeout=30,
        log_dir=None,
        log_prefix="session",
        sandbox_mode=None,
        max_turns=None,
        allowed_tools=None,
        capture_trace=False,
    )

    command = OpenCodeRuntime().build_command(request)

    assert command[:3] == ["opencode", "run", "hello"]
    assert command[3:5] == ["--model", "qwen3-coder"]


def test_adapter_for_known_providers_returns_expected_runtime():
    from scripts.fusion_ops.experiment.runner import (
        ClaudeRuntime,
        CodexRuntime,
        OpenCodeRuntime,
        _adapter_for,
    )

    assert isinstance(_adapter_for("codex"), CodexRuntime)
    assert isinstance(_adapter_for("claude"), ClaudeRuntime)
    assert isinstance(_adapter_for("opencode"), OpenCodeRuntime)


def test_unknown_runtime_provider_raises_value_error():
    from scripts.fusion_ops.experiment.runner import _adapter_for

    with pytest.raises(ValueError, match="unsupported runtime provider"):
        _adapter_for("unknown")
