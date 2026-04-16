"""Local data types for the op_create benchmark."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.fusion_ops.experiment.manifest_envelope import ManifestEnvelope, RuntimeConfig


@dataclass(frozen=True)
class OperatorSpec:
    """Single operator entry in an op_create manifest."""

    op_name: str
    repo: str
    category: str
    pattern: str = "elementwise"
    complexity: int = 0
    kernel_mode: str = "regbase"
    invoke_mode: str = "full"


@dataclass(frozen=True)
class TestMatrixSpec:
    """Shape/dtype matrix for benchmark evaluation."""

    shapes: list[list[int]]
    dtypes: list[str]


@dataclass(frozen=True)
class OpCreateSpec:
    """Typed benchmark spec extracted from the manifest envelope."""

    cann: Path
    target_soc: str
    operators: list[OperatorSpec] = field(default_factory=list)
    test_matrix: TestMatrixSpec = field(default_factory=lambda: TestMatrixSpec(shapes=[], dtypes=[]))
    scoring: dict[str, Any] = field(default_factory=dict)
    thresholds: dict[str, Any] = field(default_factory=dict)
    skip_compile: bool = False


@dataclass(frozen=True)
class GenerationStep:
    """A single step in a generation session."""

    name: str
    status: str = "pending"
    detail: str | None = None


@dataclass(frozen=True)
class MilestoneState:
    """A benchmark milestone evaluation result."""

    name: str
    passed: bool = False
    detail: str | None = None


@dataclass(frozen=True)
class GenerationResult:
    """Benchmark-local generation output."""

    op_name: str
    status: str
    failed_stage: str | None = None
    steps: list[GenerationStep] = field(default_factory=list)
    milestones: list[MilestoneState] = field(default_factory=list)
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class OpCreateManifest:
    """Complete op_create manifest, including the framework envelope."""

    envelope: ManifestEnvelope
    spec: OpCreateSpec

    @property
    def meta(self) -> dict[str, Any]:
        return self.envelope.meta

    @property
    def runtime(self) -> RuntimeConfig:
        return self.envelope.runtime

    @property
    def source_path(self) -> Path | None:
        return self.envelope.source_path
