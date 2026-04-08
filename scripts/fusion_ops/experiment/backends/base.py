"""Abstract base class and result dataclasses for evaluation backends.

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


# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------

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
    # PyTorch backend fields (real-device wall-clock timing)
    elapsed_ms: float | None = None
    status: str = "OK"  # "OK" / "FAILED" / "TIMEOUT"


@dataclass
class PrecisionResult:
    """Precision comparison for a single (shape, dtype) test case."""

    verdict: str = "FAIL"
    generated_vs_golden: dict = field(default_factory=dict)
    original_vs_golden: dict = field(default_factory=dict)
    generated_vs_original: dict = field(default_factory=dict)
    shape: list | None = None
    dtype: str | None = None


# ---------------------------------------------------------------------------
# Abstract base class
# ---------------------------------------------------------------------------

class EvalBackend(ABC):
    """Abstract evaluation backend.

    Subclasses implement build/run_perf/run_precision for a specific platform.
    Instantiate via the factory: ``EvalBackend.create(experiment)``.
    """

    def __init__(self, experiment: "Experiment") -> None:
        self.experiment = experiment

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def create(cls, experiment: "Experiment") -> "EvalBackend":
        """Return the appropriate backend for *experiment.target_soc*.

        - "950" in SoC name  → CannsimBackend
        - everything else    → PytorchBackend
        """
        from scripts.fusion_ops.experiment.backends.cannsim_backend import CannsimBackend
        from scripts.fusion_ops.experiment.backends.pytorch_backend import PytorchBackend

        soc = experiment.target_soc.lower()
        if "950" in soc:
            return CannsimBackend(experiment)
        return PytorchBackend(experiment)

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abstractmethod
    def build(self, op: "OpEntry") -> BuildResult:
        """Build and install the operator. Return BuildResult."""

    @abstractmethod
    def run_perf(
        self,
        op: "OpEntry",
        shape: list,
        dtype: str,
    ) -> PerfResult:
        """Run performance measurement for a single (shape, dtype) case."""

    @abstractmethod
    def run_precision(
        self,
        op: "OpEntry",
        shape: list,
        dtype: str,
    ) -> PrecisionResult:
        """Run precision comparison for a single (shape, dtype) case."""
