"""Manifest loader for the op_create benchmark."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from scripts.fusion_ops.experiment.manifest_envelope import load_manifest_envelope

from .types import OpCreateManifest, OpCreateSpec, OperatorSpec, TestMatrixSpec


def _resolve_path(raw: str) -> Path:
    """Expand environment variables and normalize a filesystem path."""

    return Path(os.path.expandvars(raw))


def _load_operator(entry: dict[str, Any]) -> OperatorSpec:
    return OperatorSpec(
        op_name=entry["op_name"],
        repo=entry["repo"],
        category=entry["category"],
        pattern=entry.get("pattern", "elementwise"),
        complexity=entry.get("complexity", 0),
        kernel_mode=entry.get("kernel_mode", "regbase"),
        invoke_mode=entry.get("invoke_mode", "full"),
    )


def _load_test_matrix(data: dict[str, Any]) -> TestMatrixSpec:
    return TestMatrixSpec(
        shapes=[list(shape) for shape in data.get("shapes", [])],
        dtypes=list(data.get("dtypes", [])),
    )


def _load_spec(data: dict[str, Any]) -> OpCreateSpec:
    return OpCreateSpec(
        cann=_resolve_path(data["cann"]),
        target_soc=data["target_soc"],
        operators=[_load_operator(entry) for entry in data.get("operators", [])],
        test_matrix=_load_test_matrix(data.get("test_matrix", {})),
        scoring=dict(data.get("scoring", {})),
        thresholds=dict(data.get("thresholds", {})),
        skip_compile=data.get("skip_compile", False),
    )


def load_spec(path: str | Path) -> OpCreateManifest:
    """Load an op_create manifest via the framework envelope."""

    envelope = load_manifest_envelope(path)
    if envelope.schema_version != 2:
        raise ValueError(f"unsupported manifest schema: {envelope.schema_version}")
    if envelope.benchmark != "op_create":
        raise ValueError(f"unexpected benchmark: {envelope.benchmark}")
    return OpCreateManifest(envelope=envelope, spec=_load_spec(envelope.spec))
