"""Local execution backend — runs commands via subprocess."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from .base import ExecBackend, ExecResult


class LocalBackend(ExecBackend):
    """Executes commands locally via subprocess."""

    def __init__(self, cann_path: str = ""):
        self.cann_path = cann_path or os.environ.get("ASCEND_HOME_PATH", "")

    def compile(self, cmd: str, *, timeout: int = 180) -> ExecResult:
        if self.cann_path:
            cmd = f"source {self.cann_path}/set_env.sh 2>/dev/null; {cmd}"
        return self._run(cmd, timeout)

    def execute(self, cmd: str, *, timeout: int = 90) -> ExecResult:
        return self._run(cmd, timeout)

    def verify(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        return self._run(cmd, timeout)

    def sync(self, local_dir: str, remote_dir: str) -> None:
        src = Path(local_dir).resolve()
        dst = Path(remote_dir).resolve()
        if src == dst:
            return
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(
            "build", ".git", "__pycache__"))

    def sync_file(self, local_path: str, remote_path: str) -> None:
        src = Path(local_path).resolve()
        dst = Path(remote_path).resolve()
        if src == dst:
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    def fetch(self, remote_path: str, local_path: str) -> None:
        src = Path(remote_path).resolve()
        dst = Path(local_path).resolve()
        if src == dst:
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    def health_check(self) -> bool:
        return True

    # -- internal --

    def _run(self, cmd: str, timeout: int, env: bool = False) -> ExecResult:
        if env and self._cann_path:
            cmd = f"source {self._cann_path}/set_env.sh 2>/dev/null; {cmd}"
        try:
            r = subprocess.run(
                ["bash", "-c", cmd],
                capture_output=True, text=True, timeout=timeout,
            )
            return ExecResult(r.stdout, r.stderr, r.returncode)
        except subprocess.TimeoutExpired:
            return ExecResult("", f"timeout after {timeout}s", -1)
