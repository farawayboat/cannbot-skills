"""Unified execution backend for Ascend operator development."""

from .base import ExecBackend, ExecResult, ExecError
from .config import load_config, find_config, resolve_ssh_credentials
from .local_backend import LocalBackend
from .remote_backend import RemoteBackend
from .ssh_backend import SSHBackend


def create_backend(config_path: str | None = None) -> ExecBackend:
    """Create appropriate backend based on config.

    Searches for remote-exec.json; returns RemoteBackend if found
    and backend=="remote". If remote health check fails, fall back
    to LocalBackend with the same cann_path.
    """
    cfg = load_config(config_path)
    if cfg is None:
        return LocalBackend(cann_path="")

    if cfg.get("ssh_target"):
        return SSHBackend(
            ssh_target=cfg["ssh_target"],
            cann_path=cfg.get("cann_path", ""),
            project_base=cfg.get("project_base", "/tmp"),
            container=cfg.get("default_container", cfg.get("container", "")),
        )

    if cfg.get("backend") != "remote":
        return LocalBackend(cann_path=cfg.get("cann_path", ""))

    remote = RemoteBackend(
        tunnel_url=cfg["tunnel_url"],
        token=cfg.get("token", ""),
        container=cfg.get("server", {}).get("container", cfg.get("container", "")),
        cann_path=cfg.get("cann_path", ""),
        ssh=resolve_ssh_credentials(cfg),
    )
    if remote.health_check():
        return remote
    return LocalBackend(cann_path=cfg.get("cann_path", ""))


__all__ = [
    "ExecBackend", "ExecResult", "ExecError",
    "LocalBackend", "RemoteBackend", "SSHBackend",
    "create_backend", "load_config", "resolve_ssh_credentials",
]
