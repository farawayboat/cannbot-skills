"""Backend implementations for op_create evaluation.

Public API::

    from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends import (
        EvalBackend,
        BuildResult,
        PerfResult,
        PrecisionResult,
    )

    backend = EvalBackend.create(experiment)
    result = backend.build(op)
"""

from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base import (
    BuildResult,
    EvalBackend,
    PerfResult,
    PrecisionResult,
)
from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend import (
    CannsimBackend,
)
from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend import (
    PytorchBackend,
)

__all__ = [
    "EvalBackend",
    "BuildResult",
    "PerfResult",
    "PrecisionResult",
    "CannsimBackend",
    "PytorchBackend",
]
