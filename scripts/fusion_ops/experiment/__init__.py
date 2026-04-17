"""Experiment framework for Ascend C operator benchmarking."""

from .manifest_envelope import ManifestEnvelope, RuntimeConfig, load_manifest_envelope
from .runner import SessionRequest, SessionResult, run_session
from .registry import (
    BenchmarkPlugin,
    clear_registry,
    get_benchmark,
    list_benchmarks,
    register_benchmark,
)

__all__ = [
    "BenchmarkPlugin",
    "ManifestEnvelope",
    "SessionRequest",
    "SessionResult",
    "RuntimeConfig",
    "clear_registry",
    "get_benchmark",
    "list_benchmarks",
    "load_manifest_envelope",
    "register_benchmark",
    "run_session",
]
