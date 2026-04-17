from __future__ import annotations

import dataclasses
import json
import shlex
import subprocess
from pathlib import Path


@dataclasses.dataclass
class ExecResult:
    command: list[str]
    stdout: str
    stderr: str
    returncode: int
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0


@dataclasses.dataclass
class RemoteConfig:
    ssh_target: str
    project_base: str
    cann_path: str
    default_container: str
    timeouts: dict[str, int]


def load_remote_config(path: str | Path) -> RemoteConfig:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return RemoteConfig(
        ssh_target=payload["ssh_target"],
        project_base=payload["project_base"],
        cann_path=payload["cann_path"],
        default_container=payload["default_container"],
        timeouts=dict(payload.get("timeouts") or {}),
    )


class SshTransport:
    def __init__(self, config: RemoteConfig):
        self.config = config

    def host_exec(self, cmd: str, *, timeout: int) -> ExecResult:
        return self._run(
            [
                "ssh",
                self.config.ssh_target,
                f"bash --noprofile --norc -lc {shlex.quote(cmd)}",
            ],
            timeout=timeout,
        )

    def host_compile(self, cmd: str, *, timeout: int) -> ExecResult:
        wrapped = f"source {self.config.cann_path}/set_env.sh 2>/dev/null; {cmd}"
        return self.host_exec(wrapped, timeout=timeout)

    def docker_exec(
        self,
        cmd: str,
        *,
        timeout: int,
        container: str | None = None,
    ) -> ExecResult:
        wrapped = f"source {self.config.cann_path}/set_env.sh 2>/dev/null; {cmd}"
        target = container or self.config.default_container
        return self._run(
            [
                "ssh",
                self.config.ssh_target,
                f"docker exec {shlex.quote(target)} bash -lc {shlex.quote(wrapped)}",
            ],
            timeout=timeout,
        )

    def rsync_push(
        self,
        local_dir: str | Path,
        remote_dir: str,
        *,
        excludes: set[str],
        timeout: int | None = None,
    ) -> ExecResult:
        command = ["rsync", "-az", "--delete"]
        for item in sorted(excludes):
            command.append(f"--exclude={item}")
        command.extend(
            [
                f"{Path(local_dir)}/",
                f"{self.config.ssh_target}:{remote_dir}/",
            ]
        )
        return self._run(command, timeout=timeout or self.config.timeouts.get("sync", 120))

    def scp_pull(
        self,
        remote_path: str,
        local_path: str | Path,
        *,
        timeout: int | None = None,
    ) -> ExecResult:
        local_path = Path(local_path)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        return self._run(
            ["scp", f"{self.config.ssh_target}:{remote_path}", str(local_path)],
            timeout=timeout or self.config.timeouts.get("collect", 120),
        )

    def scp_push(
        self,
        local_path: str | Path,
        remote_path: str,
        *,
        timeout: int | None = None,
    ) -> ExecResult:
        local_path = Path(local_path)
        return self._run(
            ["scp", str(local_path), f"{self.config.ssh_target}:{remote_path}"],
            timeout=timeout or self.config.timeouts.get("collect", 120),
        )

    def _run(self, command: list[str], *, timeout: int) -> ExecResult:
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            stdout = self._stream_text(getattr(exc, "stdout", ""))
            stderr = self._stream_text(getattr(exc, "stderr", ""))
            return ExecResult(
                command=command,
                stdout=stdout,
                stderr=stderr or f"command timed out after {timeout}s",
                returncode=124,
                timed_out=True,
            )
        return ExecResult(
            command=command,
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
            returncode=completed.returncode,
            timed_out=False,
        )

    @staticmethod
    def _stream_text(value: object) -> str:
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return str(value)
