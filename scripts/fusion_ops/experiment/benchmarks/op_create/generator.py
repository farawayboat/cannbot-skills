"""Generation helpers for the op_create benchmark."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from scripts.fusion_ops.config import cfg

from .orchestrator import run_operator_session
from .types import OpCreateManifest, OperatorSpec


def snapshot_original(operator: OperatorSpec, output_dir: Path) -> Path | None:
    """Copy the original operator source into the benchmark output tree."""

    repo_path = cfg.repos.get(operator.repo)
    if repo_path is None:
        return None

    original_in_repo = repo_path / operator.category / operator.op_name
    if not original_in_repo.is_dir():
        return None

    snapshot_dir = output_dir / "original"
    if snapshot_dir.is_dir():
        return snapshot_dir

    snapshot_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        original_in_repo,
        snapshot_dir,
        ignore=shutil.ignore_patterns(
            "build_out",
            "log_ca",
            "log_sim",
            "__pycache__",
            "*.dump",
            "*.pyc",
            "*.o",
            "*.bin",
            "*.dat",
            "*.log",
        ),
    )
    return snapshot_dir


def generate_ai_version(
    operator: OperatorSpec,
    manifest: OpCreateManifest,
    *,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Snapshot the original source and run the generation session."""

    op_output_dir = output_dir or (cfg.output_dir / operator.op_name)
    snapshot_original(operator, op_output_dir)
    return run_operator_session(operator, manifest, output_dir=op_output_dir)

