"""Runtime-adaptive session runner for fusion ops experiments."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol
from uuid import uuid4


@dataclass(slots=True)
class SessionRequest:
    prompt: str
    cwd: str | Path
    model: str | None
    timeout: int | float | None
    log_dir: str | Path | None
    log_prefix: str
    sandbox_mode: str | None
    max_turns: int | None
    allowed_tools: list[str] | None
    capture_trace: bool


@dataclass(slots=True)
class SessionResult:
    success: bool
    output: str
    log_file: str
    duration: float
    timed_out: bool
    runtime: str
    session_id: str
    trace_ref: str | None
    metadata: dict[str, object] = field(default_factory=dict)


class RuntimeAdapter(Protocol):
    runtime_name: str

    def build_command(self, request: SessionRequest) -> list[str]:
        """Build a command line for the runtime."""


@dataclass(slots=True)
class CodexRuntime:
    runtime_name: str = "codex"

    def build_command(self, request: SessionRequest) -> list[str]:
        command = ["codex", "exec", "--cd", str(request.cwd)]
        if request.model:
            command.extend(["--model", request.model])
        if request.sandbox_mode:
            command.extend(["--sandbox", request.sandbox_mode])
        command.append(request.prompt)
        return command


@dataclass(slots=True)
class ClaudeRuntime:
    runtime_name: str = "claude"

    def build_command(self, request: SessionRequest) -> list[str]:
        command = ["claude", "-p", request.prompt]
        if request.model:
            command.extend(["--model", request.model])
        if request.allowed_tools:
            command.extend(["--allowedTools", ",".join(request.allowed_tools)])
        if request.max_turns is not None:
            command.extend(["--max-turns", str(request.max_turns)])
        return command


@dataclass(slots=True)
class OpenCodeRuntime:
    runtime_name: str = "opencode"

    def build_command(self, request: SessionRequest) -> list[str]:
        command = ["opencode", "run", request.prompt]
        if request.model:
            command.extend(["--model", request.model])
        return command


def _adapter_for(runtime_provider: str) -> RuntimeAdapter:
    provider = runtime_provider.strip().lower()
    if provider == "codex":
        return CodexRuntime()
    if provider == "claude":
        return ClaudeRuntime()
    if provider == "opencode":
        return OpenCodeRuntime()
    raise ValueError(f"unsupported runtime provider: {runtime_provider}")


def _default_log_dir(request: SessionRequest) -> Path:
    cwd = Path(request.cwd)
    return Path(request.log_dir) if request.log_dir is not None else cwd / "logs"


def _stringify_output(stdout: str | bytes | None, stderr: str | bytes | None) -> str:
    stdout_text = stdout.decode("utf-8", errors="replace") if isinstance(stdout, bytes) else (stdout or "")
    stderr_text = stderr.decode("utf-8", errors="replace") if isinstance(stderr, bytes) else (stderr or "")
    if stdout_text and stderr_text:
        return f"{stdout_text}\n{stderr_text}"
    return stdout_text or stderr_text


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def run_session(request: SessionRequest, *, runtime_provider: str) -> SessionResult:
    adapter = _adapter_for(runtime_provider)
    session_id = uuid4().hex
    runtime = adapter.runtime_name
    started_at = datetime.now(timezone.utc)
    log_dir = _default_log_dir(request)
    log_dir.mkdir(parents=True, exist_ok=True)

    log_file = log_dir / f"{request.log_prefix}-{runtime}-{session_id}.log"
    trace_ref: str | None = None
    command = adapter.build_command(request)
    start = datetime.now().timestamp()

    try:
        completed = subprocess.run(
            command,
            cwd=str(request.cwd),
            capture_output=True,
            text=True,
            timeout=request.timeout,
            check=False,
        )
        duration = datetime.now().timestamp() - start
        output = _stringify_output(completed.stdout, completed.stderr)
        timed_out = False
        success = completed.returncode == 0
        returncode: int | None = completed.returncode
    except subprocess.TimeoutExpired as exc:
        duration = datetime.now().timestamp() - start
        output = _stringify_output(exc.stdout, exc.stderr) or "TIMEOUT"
        timed_out = True
        success = False
        returncode = None
    except FileNotFoundError as exc:
        duration = datetime.now().timestamp() - start
        output = str(exc)
        timed_out = False
        success = False
        returncode = None

    metadata: dict[str, object] = {
        "command": command,
        "cwd": str(request.cwd),
        "model": request.model,
        "timeout": request.timeout,
        "sandbox_mode": request.sandbox_mode,
        "max_turns": request.max_turns,
        "allowed_tools": list(request.allowed_tools) if request.allowed_tools is not None else None,
        "capture_trace": request.capture_trace,
        "returncode": returncode,
        "started_at": started_at.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }

    log_lines = [
        f"# runtime: {runtime}",
        f"# session_id: {session_id}",
        f"# started_at: {metadata['started_at']}",
        f"# command: {json.dumps(command, ensure_ascii=False)}",
        "",
        output,
        "",
        f"# success: {success}",
        f"# timed_out: {timed_out}",
        f"# duration: {duration:.3f}",
    ]
    _write_text(log_file, "\n".join(log_lines))

    if request.capture_trace:
        trace_path = log_file.with_suffix(".trace.json")
        trace_payload = {
            "session_id": session_id,
            "runtime": runtime,
            "command": command,
            "metadata": metadata,
            "output": output,
            "success": success,
            "timed_out": timed_out,
            "duration": duration,
        }
        _write_text(trace_path, json.dumps(trace_payload, indent=2, ensure_ascii=False))
        trace_ref = str(trace_path)

    return SessionResult(
        success=success,
        output=output,
        log_file=str(log_file),
        duration=duration,
        timed_out=timed_out,
        runtime=runtime,
        session_id=session_id,
        trace_ref=trace_ref,
        metadata=metadata,
    )
