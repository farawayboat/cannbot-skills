"""Backend implementations for operator evaluation.

Public API::

    from scripts.fusion_ops.experiment.backends import (
        EvalBackend,
        BuildResult,
        PerfResult,
        PrecisionResult,
    )

    backend = EvalBackend.create(experiment)
    result  = backend.build(op)
"""

from scripts.fusion_ops.experiment.backends.base import (
    EvalBackend,
    BuildResult,
    PerfResult,
    PrecisionResult,
)
from scripts.fusion_ops.experiment.backends.cannsim_backend import CannsimBackend
from scripts.fusion_ops.experiment.backends.pytorch_backend import PytorchBackend

__all__ = [
    "EvalBackend",
    "BuildResult",
    "PerfResult",
    "PrecisionResult",
    "CannsimBackend",
    "PytorchBackend",
]
