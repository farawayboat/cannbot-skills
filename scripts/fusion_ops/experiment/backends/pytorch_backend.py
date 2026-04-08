"""PytorchBackend — stub evaluation backend for Ascend910b.

Uses PyTorch CPU as the reference execution environment instead of cannsim.
This stub raises NotImplementedError for all methods; full implementation
is tracked separately (Task 3).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from scripts.fusion_ops.experiment.backends.base import (
    EvalBackend,
    BuildResult,
    PerfResult,
    PrecisionResult,
)

if TYPE_CHECKING:
    from scripts.fusion_ops.experiment.manifest import Experiment, OpEntry


class PytorchBackend(EvalBackend):
    """Evaluation backend for Ascend910b operators using PyTorch as reference.

    Not yet implemented — raises NotImplementedError on all methods.
    """

    def __init__(self, experiment: "Experiment") -> None:
        super().__init__(experiment)

    def build(self, op: "OpEntry") -> BuildResult:
        raise NotImplementedError(
            "PytorchBackend.build() is not yet implemented. "
            "Use CannsimBackend for Ascend950 operators."
        )

    def run_perf(
        self,
        op: "OpEntry",
        shape: list,
        dtype: str,
    ) -> PerfResult:
        raise NotImplementedError(
            "PytorchBackend.run_perf() is not yet implemented."
        )

    def run_precision(
        self,
        op: "OpEntry",
        shape: list,
        dtype: str,
    ) -> PrecisionResult:
        raise NotImplementedError(
            "PytorchBackend.run_precision() is not yet implemented."
        )
