"""op_create benchmark package."""

from __future__ import annotations

from scripts.fusion_ops.experiment.registry import BenchmarkPlugin

from .cli import dispatch, register_commands
from .manifest import load_spec
from .types import (
    GenerationResult,
    GenerationStep,
    MilestoneState,
    OpCreateManifest,
    OpCreateSpec,
    OperatorSpec,
    TestMatrixSpec,
)

OP_CREATE_PLUGIN = BenchmarkPlugin(
    name="op_create",
    register_commands=register_commands,
    load_spec=load_spec,
    dispatch=dispatch,
)

__all__ = [
    "GenerationResult",
    "GenerationStep",
    "MilestoneState",
    "OP_CREATE_PLUGIN",
    "OpCreateManifest",
    "OpCreateSpec",
    "OperatorSpec",
    "TestMatrixSpec",
    "dispatch",
    "load_spec",
    "register_commands",
]
