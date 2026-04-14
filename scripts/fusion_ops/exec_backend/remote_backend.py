"""Remote execution backend — routes commands through cloudflared tunnel.

Uses curl subprocess for HTTP to avoid Python urllib proxy/TLS issues
in restricted network environments like Huawei CloudIDE.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
from pathlib import Path

from .base import ExecBackend, ExecResult


class RemoteBackend(ExecBackend):
    """Executes commands on a remote Ascend device via HTTP tunnel."""

    def __init__(self, tunnel_url: str, token: str, container: str,
                 cann_path: str, project_base: str = "/tmp",
                 ssh: dict[str, str] | None = None):
        self.tunnel_url = tunnel_url.rstrip("/")
        self.token = token
        self.container = container
        self.cann_path = cann_path
        self.project_base = project_base
        self.ssh = dict(ssh) if ssh else None

    def compile(self, cmd: str, *, timeout: int = 180) -> ExecResult:
        # Wrap with bash -c and source CANN env explicitly
        # (remote local_api.py may use /bin/sh which doesn't support 'source')
        wrapped = f"bash -c 'source {self.cann_path}/set_env.sh 2>/dev/null; {cmd}'"
        return self._api_exec(wrapped, docker=False, env=False, timeout=timeout)

    def execute(self, cmd: str, *, timeout: int = 90) -> ExecResult:
        return self._api_exec(cmd, docker=True, env=True, timeout=timeout)

    def verify(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        return self._api_exec(cmd, docker=True, env=False, timeout=timeout)

    def sync(self, local_dir: str, remote_dir: str) -> None:
        skip = {"build", "__pycache__", ".git"}
        import os
        for root, dirs, files in os.walk(local_dir):
            dirs[:] = [d for d in dirs if d not in skip]
            for fname in files:
                local_path = os.path.join(root, fname)
                rel = os.path.relpath(local_path, local_dir)
                remote_path = f"{remote_dir}/{rel}"
                self.sync_file(local_path, remote_path)

    def sync_file(self, local_path: str, remote_path: str) -> None:
        import base64
        with open(local_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        self._post("/upload", {"remote_path": remote_path, "content_base64": b64})

    def fetch(self, remote_path: str, local_path: str) -> None:
        import base64
        resp = self._post("/download", {"remote_path": remote_path})
        data = base64.b64decode(resp.get("content_base64", resp.get("content_b64", "")))
        Path(local_path).parent.mkdir(parents=True, exist_ok=True)
        Path(local_path).write_bytes(data)

    def health_check(self) -> bool:
        try:
            resp = self._get("/health")
            return resp.get("status") == "ok"
        except Exception:
            return False

    # -- HTTP layer: uses curl to avoid proxy/TLS issues --

    def _api_exec(self, cmd: str, docker: bool = False, env: bool = False,
                  timeout: int = 300) -> ExecResult:
        payload = {"cmd": cmd, "docker": docker, "env": env, "timeout": timeout}
        if self.ssh:
            payload["ssh"] = self.ssh
        resp = self._post("/exec", payload, timeout=timeout + 15)
        return ExecResult(
            resp.get("stdout", ""),
            resp.get("stderr", resp.get("error", "")),
            resp.get("returncode", -1),
        )

    def _post(self, endpoint: str, payload: dict, timeout: int = 60) -> dict:
        """HTTP POST via curl subprocess."""
        import subprocess as sp
        url = f"{self.tunnel_url}{endpoint}"
        body = json.dumps(payload)
        r = sp.run(
            ["curl", "-s", "-m", str(timeout),
             "-X", "POST",
             "-H", "Content-Type: application/json",
             "-H", f"Authorization: Bearer {self.token}",
             "--data-binary", "@-",
             url],
            input=body,
            capture_output=True, text=True, timeout=timeout + 10,
        )
        if r.returncode != 0:
            return {"error": r.stderr, "returncode": -1}
        try:
            return json.loads(r.stdout)
        except json.JSONDecodeError:
            return {"error": f"bad response: {r.stdout[:200]}", "returncode": -1}

    def _get(self, endpoint: str) -> dict:
        """HTTP GET via curl subprocess."""
        import subprocess as sp
        url = f"{self.tunnel_url}{endpoint}"
        r = sp.run(
            ["curl", "-s", "-m", "10",
             "-H", f"Authorization: Bearer {self.token}",
             url],
            capture_output=True, text=True, timeout=15,
        )
        return json.loads(r.stdout)
