"""Session orchestration for the op_create benchmark."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.fusion_ops.config import cfg
from scripts.fusion_ops.experiment.runner import SessionRequest, run_session

from .types import OpCreateManifest, OperatorSpec


def _build_prompt(operator: OperatorSpec, manifest: OpCreateManifest, *, output_dir: Path) -> str:
    """Build the operator generation prompt for the runtime session."""

    test_matrix = manifest.spec.test_matrix
    shapes = ", ".join(str(shape) for shape in test_matrix.shapes) or "none"
    dtypes = ", ".join(test_matrix.dtypes) or "none"
    source_root = cfg.repos.get(operator.repo)
    source_path = source_root / operator.category / operator.op_name if source_root else Path(operator.op_name)
    snapshot_path = output_dir / "original"
    return "\n".join(
        [
            f"Generate the AI version for operator: {operator.op_name}",
            f"Target source tree: {source_path}",
            f"Snapshot original path: {snapshot_path}",
            f"Repository: {operator.repo}",
            f"Category: {operator.category}",
            f"Pattern: {operator.pattern}",
            f"Kernel mode: {operator.kernel_mode}",
            f"Invoke mode: {operator.invoke_mode}",
            f"Target SoC: {manifest.spec.target_soc}",
            f"CANN path: {manifest.spec.cann}",
            f"Test shapes: {shapes}",
            f"Test dtypes: {dtypes}",
            "Use the original snapshot in ./original as reference, but do not copy it verbatim.",
        ]
    )


def _session_output_dir(operator: OperatorSpec) -> Path:
    """Return the benchmark output directory for one operator."""

    return cfg.output_dir / operator.op_name


def run_operator_session(
    operator: OperatorSpec,
    manifest: OpCreateManifest,
    *,
    output_dir: Path | None = None,
    cwd: Path | None = None,
) -> dict[str, Any]:
    """Run one operator generation session through the shared runner."""

    op_output_dir = output_dir or _session_output_dir(operator)
    op_output_dir.mkdir(parents=True, exist_ok=True)
    session_cwd = cwd or cfg.project_root
    log_dir = op_output_dir / "logs"

    request = SessionRequest(
        prompt=_build_prompt(operator, manifest, output_dir=op_output_dir),
        cwd=session_cwd,
        model=manifest.runtime.model or None,
        timeout=None,
        log_dir=log_dir,
        log_prefix=operator.op_name,
        sandbox_mode=manifest.runtime.sandbox_mode,
        max_turns=manifest.runtime.max_turns,
        allowed_tools=manifest.runtime.allowed_tools,
        capture_trace=True,
    )
    result = run_session(request, runtime_provider=manifest.runtime.provider)

    step = {
        "stage": "session",
        "success": result.success,
        "duration": result.duration,
        "errors": [] if result.success else [result.output],
        "log_file": result.log_file,
    }
    session_metadata = {
        "session_id": result.session_id,
        "runtime": result.runtime,
        "log_file": result.log_file,
        "trace_ref": result.trace_ref,
        "metadata": result.metadata,
        "output": result.output,
    }

    return {
        "op_name": operator.op_name,
        "status": "OK" if result.success else ("TIMEOUT" if result.timed_out else "FAILED"),
        "failed_stage": None if result.success else "session",
        "steps": [step],
        "duration": result.duration,
        "session": session_metadata,
    }
