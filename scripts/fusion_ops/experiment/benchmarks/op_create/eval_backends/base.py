"""Abstract base class and result dataclasses for op_create evaluation backends.

Two concrete backends exist:
- CannsimBackend  — for Ascend950 (hardware simulator)
- PytorchBackend  — for Ascend910b (CPU reference via PyTorch)

Use EvalBackend.create(experiment) to get the right backend for the
experiment's target SoC.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.fusion_ops.experiment.manifest import Experiment, OpEntry


@dataclass
class BuildResult:
    """Outcome of building and installing an operator."""

    success: bool
    log: str = ""


@dataclass
class PerfResult:
    """Performance comparison for a single (shape, dtype) test case."""

    original_cycles: int | None = None
    generated_cycles: int | None = None
    ratio: float | None = None
    shape: list | None = None
    dtype: str | None = None
    elapsed_ms: float | None = None
    status: str = "OK"


@dataclass
class PrecisionResult:
    """Precision comparison for a single (shape, dtype) test case."""

    verdict: str = "FAIL"
    generated_vs_golden: dict = field(default_factory=dict)
    original_vs_golden: dict = field(default_factory=dict)
    generated_vs_original: dict = field(default_factory=dict)
    shape: list | None = None
    dtype: str | None = None


class EvalBackend(ABC):
    """Abstract evaluation backend."""

    def __init__(self, experiment: "Experiment") -> None:
        self.experiment = experiment

    @classmethod
    def create(cls, experiment: "Experiment") -> "EvalBackend":
        """Return the appropriate backend for *experiment.target_soc*."""

        from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend import (
            CannsimBackend,
        )
        from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend import (
            PytorchBackend,
        )

        soc = experiment.target_soc.lower()
        if "950" in soc:
            return CannsimBackend(experiment)
        return PytorchBackend(experiment)

    @abstractmethod
    def build(self, op: "OpEntry") -> BuildResult:
        """Build and install the operator."""

    @abstractmethod
    def run_perf(self, op: "OpEntry", shape: list, dtype: str) -> PerfResult:
        """Run performance measurement for a single (shape, dtype) case."""

    @abstractmethod
    def run_precision(
        self,
        op: "OpEntry",
        shape: list,
        dtype: str,
    ) -> PrecisionResult:
        """Run precision comparison for a single (shape, dtype) case."""
