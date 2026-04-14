"""Configuration loading for exec_backend."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional


def find_config() -> Optional[str]:
    """Search for remote-exec.json in known locations.

    Search order:
      1. $EXEC_BACKEND_CONFIG env var
      2. skills/ascendc-remote-exec/remote-exec.json (relative to repo root)
      3. ./remote-exec.json (current directory)
    """
    env = os.environ.get("EXEC_BACKEND_CONFIG")
    if env and Path(env).is_file():
        return env

    # Repo root: walk up from this file
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    skill_config = repo_root / "skills" / "ascendc-remote-exec" / "remote-exec.json"
    if skill_config.is_file():
        return str(skill_config)

    cwd_config = Path.cwd() / "remote-exec.json"
    if cwd_config.is_file():
        return str(cwd_config)

    return None


def load_config(path: Optional[str] = None) -> Optional[dict]:
    """Load config from a JSON file path.

    Returns dict if file exists and is valid JSON, None otherwise.
    """
    if path is None:
        path = find_config()

    if path is None or not Path(path).is_file():
        return None

    with open(path) as f:
        return json.load(f)


def resolve_ssh_credentials(config: Optional[dict]) -> Optional[dict[str, str]]:
    """Normalize SSH credentials from supported config layouts.

    Supported layouts:
      1. {"ssh": {"user": "...", "pass": "..."}}
      2. {"user": "...", "password": "..."}
      3. {"server": {"user": "...", "password": "..."}}
    """
    if not config:
        return None

    ssh = config.get("ssh")
    if not isinstance(ssh, dict):
        ssh = {}

    server = config.get("server")
    if not isinstance(server, dict):
        server = {}

    user = (
        ssh.get("user")
        or config.get("user")
        or server.get("user")
    )
    password = (
        ssh.get("pass")
        or ssh.get("password")
        or config.get("pass")
        or config.get("password")
        or server.get("pass")
        or server.get("password")
    )

    if not user or not password:
        return None

    return {"user": user, "pass": password}
