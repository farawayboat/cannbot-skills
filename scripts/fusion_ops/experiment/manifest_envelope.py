"""Load experiment benchmark manifest envelopes."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RuntimeConfig:
    """Runtime execution configuration for a benchmark."""

    provider: str
    model: str
    sandbox_mode: str | None = None
    max_turns: int | None = None
    allowed_tools: list[str] | None = None


@dataclass(frozen=True)
class ManifestEnvelope:
    """Top-level manifest envelope for benchmark execution."""

    schema_version: int
    benchmark: str
    meta: dict[str, Any] = field(default_factory=dict)
    runtime: RuntimeConfig = field(
        default_factory=lambda: RuntimeConfig(provider="", model="")
    )
    spec: dict[str, Any] = field(default_factory=dict)
    source_path: Path | None = None


def load_manifest_envelope(path: str | Path) -> ManifestEnvelope:
    """Load a manifest envelope from JSON."""

    source_path = Path(path)
    with source_path.open(encoding="utf-8") as fh:
        data = json.load(fh)

    runtime_data = data.get("runtime", {})
    return ManifestEnvelope(
        schema_version=data["schema_version"],
        benchmark=data["benchmark"],
        meta=data.get("meta", {}),
        runtime=RuntimeConfig(
            provider=runtime_data["provider"],
            model=runtime_data["model"],
            sandbox_mode=runtime_data.get("sandbox_mode"),
            max_turns=runtime_data.get("max_turns"),
            allowed_tools=runtime_data.get("allowed_tools"),
        ),
        spec=data.get("spec", {}),
        source_path=source_path,
    )
