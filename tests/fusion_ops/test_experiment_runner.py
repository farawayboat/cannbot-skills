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
    assert "--cd" in command
    assert "--model" in command
    assert "--sandbox" in command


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
    assert "--model" in command
    assert "--allowedTools" in command
    assert "--max-turns" in command


def test_unknown_runtime_provider_raises_value_error():
    from scripts.fusion_ops.experiment.runner import _adapter_for

    with pytest.raises(ValueError, match="unsupported runtime provider"):
        _adapter_for("unknown")
