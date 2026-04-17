"""SSH execution backend for direct remote access."""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

from .base import ExecBackend, ExecResult


class SSHBackend(ExecBackend):
    """Execute commands on a remote host over SSH."""

    def __init__(
        self,
        ssh_target: str,
        cann_path: str,
        project_base: str = "/tmp",
        container: str = "",
    ):
        self.ssh_target = ssh_target
        self.cann_path = cann_path
        self.project_base = project_base
        self.container = container

    def compile(self, cmd: str, *, timeout: int = 180) -> ExecResult:
        wrapped = f"source {self.cann_path}/set_env.sh 2>/dev/null; {cmd}"
        return self._run_ssh(f"bash -lc {shlex.quote(wrapped)}", timeout=timeout)

    def execute(self, cmd: str, *, timeout: int = 90) -> ExecResult:
        return self._run_container(cmd, timeout=timeout)

    def verify(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        return self._run_container(cmd, timeout=timeout)

    def sync(self, local_dir: str, remote_dir: str) -> None:
        result = self._run(
            [
                "rsync",
                "-az",
                "--delete",
                "--exclude=build",
                "--exclude=__pycache__",
                "--exclude=.git",
                f"{Path(local_dir)}/",
                f"{self.ssh_target}:{remote_dir}/",
            ]
        )
        result.check()

    def sync_file(self, local_path: str, remote_path: str) -> None:
        result = self._run(["scp", str(local_path), f"{self.ssh_target}:{remote_path}"])
        result.check()

    def fetch(self, remote_path: str, local_path: str) -> None:
        local_path = Path(local_path)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        result = self._run(["scp", f"{self.ssh_target}:{remote_path}", str(local_path)])
        result.check()

    def health_check(self) -> bool:
        result = self._run_ssh("true", timeout=10)
        return result.ok

    def _run_container(self, cmd: str, *, timeout: int) -> ExecResult:
        wrapped = f"source {self.cann_path}/set_env.sh 2>/dev/null; {cmd}"
        target = self.container or "default"
        return self._run_ssh(
            f"docker exec {shlex.quote(target)} bash -lc {shlex.quote(wrapped)}",
            timeout=timeout,
        )

    def _run_ssh(self, remote_cmd: str, *, timeout: int) -> ExecResult:
        return self._run(["ssh", self.ssh_target, remote_cmd], timeout=timeout)

    def _run(self, command: list[str], *, timeout: int | None = None) -> ExecResult:
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return ExecResult("", f"timeout after {timeout}s" if timeout else "timeout", -1)
        return ExecResult(completed.stdout or "", completed.stderr or "", completed.returncode)
