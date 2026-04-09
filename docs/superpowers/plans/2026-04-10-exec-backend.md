# Exec Backend Implementation Plan

> **Spec:** `docs/superpowers/specs/2026-04-10-exec-backend-design.md`
> **Scope:** Phase 1 — core module only (6 source files + tests)

> **For agentic execution:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to run this plan task by task.

## File Map

| File | Purpose |
|------|---------|
| `scripts/fusion_ops/exec_backend/__init__.py` | Public API: `create_backend()` |
| `scripts/fusion_ops/exec_backend/base.py` | `ExecResult`, `ExecError`, `ExecBackend` ABC |
| `scripts/fusion_ops/exec_backend/config.py` | Find and load `remote-exec.json` |
| `scripts/fusion_ops/exec_backend/local_backend.py` | `LocalBackend` — subprocess execution |
| `scripts/fusion_ops/exec_backend/remote_backend.py` | `RemoteBackend` — HTTP tunnel execution |
| `scripts/fusion_ops/exec_backend/__main__.py` | CLI: `python -m scripts.fusion_ops.exec_backend` |
| `tests/fusion_ops/test_exec_backend.py` | All tests |

## Task 1: ExecResult and ExecBackend ABC

**Files:** Create `scripts/fusion_ops/exec_backend/base.py`

- [ ] **Step 1.1** Write test file `tests/fusion_ops/test_exec_backend.py` with initial tests:

```python
"""Tests for exec_backend."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pytest
from scripts.fusion_ops.exec_backend.base import ExecResult, ExecError, ExecBackend


class TestExecResult:
    def test_ok_when_zero(self):
        r = ExecResult(stdout="hello", stderr="", returncode=0)
        assert r.ok is True

    def test_not_ok_when_nonzero(self):
        r = ExecResult(stdout="", stderr="error", returncode=1)
        assert r.ok is False

    def test_check_passes_on_success(self):
        r = ExecResult(stdout="ok", stderr="", returncode=0)
        assert r.check() is r

    def test_check_raises_on_failure(self):
        r = ExecResult(stdout="", stderr="bad", returncode=2)
        with pytest.raises(ExecError) as exc_info:
            r.check()
        assert exc_info.value.result is r
        assert "bad" in str(exc_info.value)
```

- [ ] **Step 1.2** Run tests, verify they fail (module not found):

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/unit/test_exec_backend.py -v 2>&1 | tail -5
```

- [ ] **Step 1.3** Create `scripts/fusion_ops/exec_backend/__init__.py`:

```python
from .base import ExecResult, ExecError, ExecBackend

__all__ = ["ExecResult", "ExecError", "ExecBackend", "create_backend"]
```

- [ ] **Step 1.4** Create `scripts/fusion_ops/exec_backend/base.py`:

```python
"""Base types for the execution backend abstraction."""

from __future__ import annotations

import abc
from dataclasses import dataclass


@dataclass
class ExecResult:
    """Result of executing a command."""

    stdout: str
    stderr: str
    returncode: int

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def check(self) -> "ExecResult":
        """Return self on success, raise on failure."""
        if not self.ok:
            raise ExecError(self)
        return self


class ExecError(Exception):
    def __init__(self, result: ExecResult):
        self.result = result
        super().__init__(f"Command failed (rc={result.returncode}): {result.stderr[:200]}")


class ExecBackend:
    """Base class for execution backends.

    Subclasses implement compile/execute/verify/sync/fetch
    for a specific execution environment.
    """

    def compile(self, cmd: str, *, timeout: int = 180) -> ExecResult:
        raise NotImplementedError

    def execute(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        raise NotImplementedError

    def verify(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        raise NotImplementedError

    def sync(self, local_dir: str, remote_dir: str) -> None:
        raise NotImplementedError

    def sync_file(self, local_path: str, remote_path: str) -> None:
        raise NotImplementedError

    def fetch(self, remote_path: str, local_path: str) -> None:
        raise NotImplementedError

    def health_check(self) -> bool:
        raise NotImplementedError
```

- [ ] **Step 1.5** Run tests, commit.

---

### Task 2: Config module

**Files:** `scripts/fusion_ops/exec_backend/config.py`

- [ ] **Step 2.1** Add config tests to test file:

```python
def test_load_config_not_found():
    """No config file → returns None-equivalent defaults."""
    cfg = load_config("/nonexistent/path")
    assert cfg is None

def test_load_config_from_file(tmp_path):
    """Valid JSON → parsed config dict."""
    f = tmp_path / "remote-exec.json"
    f.write_text('{"backend":"remote","tunnel_url":"https://example.com","token":"t"}')
    cfg = load_config(str(f))
    assert cfg["backend"] == "remote"
    assert cfg["tunnel_url"] == "https://example.com"
```

- [ ] **2.2** Write `scripts/fusion_ops/exec_backend/config.py`:

```python
"""Configuration loading for exec_backend."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

# Search paths in priority order
_SEARCH_PATHS = [
    lambda: Path(os.environ["EXEC_BACKEND_CONFIG"]) if "EXEC_BACKEND_CONFIG" in os.environ else None,
    lambda: Path("skills/ascendc-remote-exec/remote-exec.json"),
    lambda: Path("remote-exec.json"),
]


def find_config() -> Optional[Path]:
    """Find config file by searching known locations."""
    for factory in _SEARCH_PATHS:
        p = factory()
        if p is not None and p.exists():
            return p
    return None


def load_config(path: Optional[str] = None) -> dict:
    """Load config from path or search default locations.

    Returns empty dict (local backend defaults) if no config found.
    """
    if path:
        config_path = Path(path)
    else:
        config_path = find_config()

    if config_path is None or not config_path.exists():
        return {}

    with open(config_path) as f:
        return json.load(f)
```

- [ ] **Step 2.3** Run tests, commit.

### Task 3: LocalBackend

**Files:** `scripts/fusion_ops/exec_backend/local_backend.py`

- [ ] **Step 3.1** Add tests:

```python
def test_local_compile(tmp_path):
    backend = LocalBackend(cann_path="")
    result = backend.compile("echo compiled")
    assert result.ok
    assert "compiled" in result.stdout

def test_local_execute(tmp_path):
    backend = LocalBackend(cann_home="")
    result = backend.execute("echo hello")
    assert result.ok
    assert "hello" in result.stdout

def test_local_sync_copies_files(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    (src / "test.txt").write_text("content")
    backend = LocalBackend(cann_home="")
    backend.sync(str(src), str(dst))
    assert (dst / "test.txt").read_text() == "content"

def test_local_sync_same_dir_is_noop(tmp_path):
    d = tmp_path / "dir"
    d.mkdir()
    (d / "f.txt").write_text("x")
    backend = LocalBackend(cann_home="")
    backend.sync(str(d), str(d))  # should not raise
    assert (d / "f.txt").read_text() == "x"

def test_local_health_check(tmp_path):
    backend = LocalBackend(cann_home=str(tmp_path))
    (tmp_path / "set_env.sh").touch()
    assert backend.health_check() is True
```

- [ ] **Step 2.2** Implement `local_backend.py`:

```python
"""LocalBackend — executes commands via subprocess."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from .base import ExecBackend, ExecResult


class LocalBackend(ExecBackend):
    def __init__(self, cann_home: str = ""):
        self.cann_home = cann_home or os.environ.get("ASCEND_HOME_PATH", "")

    def compile(self, cmd: str, *, timeout: int = 180) -> ExecResult:
        if self.cann_home:
            cmd = f"source {self.cann_home}/set_env.sh 2>/dev/null; {cmd}"
        return self._run(cmd, timeout)

    def execute(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        return self._run(cmd, timeout)

    def verify(self, cmd: str, *, timeout: int = 30) -> ExecResult:
        return self._run(cmd, timeout)

    def sync(self, local_dir: str, remote_dir: str) -> None:
        src, dst = Path(local_dir).resolve(), Path(remote_dir).resolve()
        if src == dst:
            return
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(
            "build", ".git", "__pycache__"))

    def sync_file(self, local_path: str, remote_path: str) -> None:
        src, dst = Path(local_path).resolve(), Path(remote_path).resolve()
        if src == dst:
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    def fetch(self, remote_path: str, local_path: str) -> None:
        src, dst = Path(remote_path).resolve(), Path(local_path).resolve()
        if src == dst:
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    def health_check(self) -> bool:
        if not self.cann_path:
            return True  # no CANN needed for basic local execution
        return Path(self.cann_path).is_dir()

    def _run(self, cmd: str, timeout: int) -> ExecResult:
        try:
            r = subprocess.run(
                ["bash", "-c", cmd],
                capture_output=True, text=True, timeout=timeout
            )
            return ExecResult(r.stdout, r.stderr, r.returncode)
        except subprocess.TimeoutExpired:
            return ExecResult("", f"timeout after {timeout}s", -1)
```

- [ ] **Step 2.3** Run tests, commit.

### Task 4: RemoteBackend

**File:** `scripts/fusion_ops/exec_backend/remote.py`

```python
"""RemoteBackend — execution via cloudflared tunnel HTTP API."""

from __future__ import annotations

import base64
import json
import urllib.request
import urllib.error
from pathlib import Path

from .base import ExecBackend, ExecResult
from .config import load_config


class RemoteBackend(ExecBackend):
    def __init__(self, tunnel_url: str, token: str, container: str,
                 cann_path: str, project_base: str = "/tmp"):
        self.tunnel_url = tunnel_url.rstrip("/")
        self.token = token
        self.container = container
        self.cann_path = cann_path
        self.project_base = project_base

    def compile(self, cmd: str, *, timeout: int = 180) -> ExecResult:
        return self._api_exec(cmd, docker=False, env=True, timeout=timeout)

    def execute(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        return self._api_exec(cmd, docker=True, env=True, timeout=timeout)

    def verify(self, cmd: str, *, timeout: int = 30) -> ExecResult:
        return self._api_exec(cmd, docker=True, env=False, timeout=timeout)

    def sync(self, local_dir: str, remote_dir: str) -> None:
        """Upload entire directory tree to remote server."""
        local = Path(local_dir)
        skip = {"build", "__pycache__", ".git"}
        for f in local.rglob("*"):
            if f.is_file() and not any(p in f.parts for p in skip):
                rel = f.relative_to(local)
                remote_path = f"{remote_dir}/{rel}"
                self.sync_file(str(f), remote_path)

    def sync_file(self, local_path: str, remote_path: str) -> None:
        import base64
        data = Path(local_path).read_bytes()
        b64 = base64.b64encode(data).decode()
        self._post("/upload", {
            "remote_path": remote_path,
            "content_base64": b64,
        })

    def fetch(self, remote_path: str, local_path: str) -> None:
        resp = self._post("/download", {"remote_path": remote_path})
        data = base64.b64decode(resp["content_base64"])
        Path(local_path).parent.mkdir(parents=True, exist_ok=True)
        Path(local_path).write_bytes(data)

    def health_check(self) -> bool:
        try:
            resp = self._get("/health")
            return resp.get("status") == "ok"
        except Exception:
            return False

    # -- internal --

    def _api_exec(self, cmd, docker=False, env=False, timeout=120):
        payload = {"cmd": cmd, "docker": docker, "env": env, "timeout": timeout}
        resp = self._post("/exec", payload, timeout=timeout + 15)
        return ExecResult(resp.get("stdout",""), resp.get("stderr",""), resp.get("returncode",-1))

    def _post(self, path, payload, timeout=30):
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"{self.tunnel_url}{path}",
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.token}",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())

    def _get(self, path, timeout=10):
        req = urllib.request.Request(f"{self.tunnel_url}{path}")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
```

- [ ] **Step 3.2** Run test, then commit.

### Task 5: Factory + __init__

**Files:** `scripts/fusion_ops/exec_backend/__init__.py`

```python
"""Unified execution backend for Ascend operator development."""

from .base import ExecResult, ExecError, ExecBackend
from .config import load_config, find_config
from .local import LocalBackend
from .remote import RemoteBackend


def create_backend(config_path: str | None = None) -> ExecBackend:
    """Create the appropriate backend based on configuration."""
    cfg = load_config(config_path)
    if cfg.is_remote:
        backend = RemoteBackend(cfg)
        if not backend.health_check():
            raise ConnectionError(
                f"Cannot reach remote backend at {cfg.tunnel_url}. "
                "Check that local_api.py and cloudflared are running."
            )
        return backend
    return LocalBackend(cfg)
```

### Task 6: CLI (__main__.py)

**File:** `scripts/fusion_ops/exec_backend/__main__.py`

```python
"""CLI for exec_backend: python -m scripts.fusion_ops.exec_backend <command>"""

import argparse
import sys

from . import create_backend


def main():
    parser = argparse.ArgumentParser(prog="exec_backend")
    parser.add_argument("--config", help="Path to remote-exec.json")
    sub = parser.add_subparsers(dest="command", required=True)

    # compile
    p = sub.add_parser("compile")
    p.add_argument("cmd")
    p.add_argument("--timeout", type=int, default=180)

    # execute
    p = sub.add_parser("execute")
    p.add_argument("cmd")
    p.add_argument("--timeout", type=int, default=90)

    # verify
    p = sub.add_parser("verify")
    p.add_argument("cmd")
    p.add_argument("--timeout", type=int, default=60)

    # sync
    p = sub.add_parser("sync")
    p.add_argument("local_dir")
    p.add_argument("remote_dir")

    # sync-file
    p = sub.add_parser("sync-file")
    p.add_argument("local_path")
    p.add_argument("remote_path")

    # fetch
    p = sub.add_parser("fetch")
    p.add_argument("remote_path")
    p.add_argument("local_path")

    # health
    sub.add_parser("health")

    args = parser.parse_args()
    backend = create_backend(config_path=args.config)

    if args.command == "compile":
        result = backend.compile(args.cmd, timeout=args.timeout)
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        sys.exit(result.returncode)

    elif args.command == "execute":
        result = backend.execute(args.cmd, timeout=args.timeout)
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        sys.exit(result.returncode)

    elif args.command == "verify":
        result = backend.verify(args.cmd, timeout=args.timeout)
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        sys.exit(result.returncode)

    elif args.command == "sync":
        backend.sync(args.local_dir, args.remote_dir)
        print(f"OK: synced {args.local_dir} -> {args.remote_dir}")

    elif args.command == "sync-file":
        backend.sync_file(args.local_path, args.remote_path)
        print(f"OK: {args.local_path} -> {args.remote_path}")

    elif args.command == "fetch":
        backend.fetch(args.remote_path, args.local_path)
        print(f"OK: {args.remote_path} -> {args.local_path}")

    elif args.command == "health":
        backend = create_backend()
        ok = backend.health_check()
        kind = "remote" if isinstance(backend, RemoteBackend) else "local"
        print(f"{'OK' if ok else 'FAIL'}: {kind}")
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
```

- [ ] **Step 5.2** Run all tests:

```bash
cd /mnt/workspace/code/opensource_skill
python -m pytest scripts/fusion_ops/exec_backend/ -v
```

- [ ] **Step 5.3** Manual smoke test:

```bash
# Health check
python -m scripts.fusion_ops.exec_backend health

# Remote compile (if tunnel is up)
python -m scripts.fusion_ops.exec_backend compile "echo hello from compile"

# Remote execute
python -m scripts.fusion_ops.exec_backend execute "echo hello from execute"
```

- [ ] Commit all files.

### Task 7: Integration Test with Real Tunnel

- [ ] **Step 7.1** End-to-end test against live tunnel:

```bash
python -m scripts.fusion_ops.exec_backend health
python -m scripts.fusion_ops.exec_backend compile "echo 'compile ok'"
python -m scripts.fusion_ops.exec_backend execute "echo 'execute ok'"
python -m scripts.fusion_ops.exec_backend verify "echo 'verify ok'"
```

- [ ] **Step 7.2** Commit final version.
