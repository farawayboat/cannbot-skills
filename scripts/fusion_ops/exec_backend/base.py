"""Base types for exec_backend."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class ExecError(Exception):
    """Raised when a command fails."""

    def __init__(self, result: ExecResult):
        self.result = result
        super().__init__(
            f"command failed (rc={result.returncode}): {result.stderr[:200]}"
        )


@dataclass
class ExecResult:
    """Uniform result from any backend."""

    stdout: str
    stderr: str
    returncode: int

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def check(self) -> ExecResult:
        """Return self if ok, else raise ExecError."""
        if not self.ok:
            raise ExecError(self)
        return self


class ExecBackend(ABC):
    """Abstract execution backend.

    compile/execute/verify are semantic operations —
    backends decide *where* and *how* to run them.
    """

    @abstractmethod
    def compile(self, cmd: str, *, timeout: int = 180) -> ExecResult:
        """Run a build command (needs CANN env)."""

    @abstractmethod
    def execute(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        """Run on a device with NPU access."""

    @abstractmethod
    def verify(self, cmd: str, *, timeout: int = 60) -> ExecResult:
        """Run a verification script."""

    @abstractmethod
    def sync(self, local_dir: str, remote_dir: str) -> None:
        """Upload project directory."""

    @abstractmethod
    def sync_file(self, local_path: str, remote_path: str) -> None:
        """Upload a single file."""

    @abstractmethod
    def fetch(self, remote_path: str, local_path: str) -> None:
        """Download a file."""

    @abstractmethod
    def health_check(self) -> bool:
        """Check backend availability."""
