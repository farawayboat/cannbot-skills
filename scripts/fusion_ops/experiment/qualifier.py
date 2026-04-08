"""Pre-scan operators to verify original code compiles and produce performance baselines.

Usage::

    from scripts.fusion_ops.experiment.qualifier import qualify_operator, qualify_manifest
    from scripts.fusion_ops.experiment.manifest import OpEntry
    from pathlib import Path

    op = OpEntry(op_name="rsqrt", repo="ops-math", category="elementwise")
    result = qualify_operator(op, platform="ascend950", cann=Path("/path/to/cann"))
    print(result.is_qualified)
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.fusion_ops.config import cfg

if TYPE_CHECKING:
    from scripts.fusion_ops.experiment.manifest import OpEntry


# Platform → SoC name used with build.sh --soc=
PLATFORM_SOC_MAP: dict[str, str] = {
    "ascend950": "ascend950",
    "ascend910b": "ascend910b",
    "910b": "ascend910b",
    "950": "ascend950",
}

# Platform → target_soc used to create Experiment for EvalBackend
PLATFORM_TARGET_SOC: dict[str, str] = {
    "ascend950": "ascend950",
    "ascend910b": "Ascend910B",
    "910b": "Ascend910B",
    "950": "ascend950",
}


@dataclass
class QualifyResult:
    """Result of qualifying a single operator."""

    op_name: str
    status: str          # "qualified" / "disqualified"
    compile_ok: bool
    perf_baseline: dict | None
    reason: str = ""

    @property
    def is_qualified(self) -> bool:
        return self.status == "qualified"

    def to_dict(self) -> dict:
        return {
            "op_name": self.op_name,
            "status": self.status,
            "compile_ok": self.compile_ok,
            "perf_baseline": self.perf_baseline,
            "reason": self.reason,
        }


def qualify_operator(
    op: "OpEntry",
    platform: str,
    cann: Path,
    baseline_shape: list | None = None,
    baseline_dtype: str = "fp16",
) -> QualifyResult:
    """Qualify a single operator: check code existence, compile, and perf baseline.

    Args:
        op:             OpEntry describing the operator.
        platform:       Target platform string, e.g. "ascend950" or "ascend910b".
        cann:           Path to CANN installation root (ASCEND_HOME_PATH).
        baseline_shape: Input shape for the perf baseline run.  Defaults to [4, 1024].
        baseline_dtype: Dtype string for the perf baseline run.  Defaults to "fp16".

    Returns:
        QualifyResult with status="qualified" if all three checks pass.
    """
    if baseline_shape is None:
        baseline_shape = [4, 1024]

    workspace = cfg.workspace_root
    op_dir = workspace / op.repo / op.category / op.op_name

    # ------------------------------------------------------------------
    # Step 1: code existence
    # ------------------------------------------------------------------
    cpp_files = list(op_dir.glob("**/*.cpp")) + list(op_dir.glob("**/*.h"))
    if not cpp_files:
        return QualifyResult(
            op_name=op.op_name,
            status="disqualified",
            compile_ok=False,
            perf_baseline=None,
            reason=f"No .cpp or .h files found in {op_dir}",
        )

    # ------------------------------------------------------------------
    # Step 2: compile check
    # ------------------------------------------------------------------
    soc = PLATFORM_SOC_MAP.get(platform.lower(), platform)
    repo_path = workspace / op.repo
    cmd = (
        f"bash build.sh --pkg --soc={soc} --ops={op.op_name} -j16"
    )
    env = {**os.environ, "ASCEND_HOME_PATH": str(cann)}

    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(repo_path),
            capture_output=True,
            text=True,
            timeout=600,
            env=env,
        )
        compile_ok = proc.returncode == 0
    except subprocess.TimeoutExpired:
        return QualifyResult(
            op_name=op.op_name,
            status="disqualified",
            compile_ok=False,
            perf_baseline=None,
            reason="Compile timed out after 600s",
        )

    if not compile_ok:
        log = (proc.stderr or "")[-500:]
        return QualifyResult(
            op_name=op.op_name,
            status="disqualified",
            compile_ok=False,
            perf_baseline=None,
            reason=f"Compile failed: {log}",
        )

    # ------------------------------------------------------------------
    # Step 3: performance baseline
    # ------------------------------------------------------------------
    from scripts.fusion_ops.experiment.manifest import Experiment, TestMatrix
    from scripts.fusion_ops.experiment.backends.base import EvalBackend
    from scripts.fusion_ops.experiment.backends.cannsim_backend import REPO_VENDOR_MAP

    target_soc = PLATFORM_TARGET_SOC.get(platform.lower(), platform)
    exp = Experiment(
        experiment_id="qualify",
        description="qualification run",
        backend="qualify",
        cann=cann,
        target_soc=target_soc,
        operators=[op],
        test_matrix=TestMatrix(shapes=[baseline_shape], dtypes=[baseline_dtype]),
        scoring={},
        thresholds={},
    )

    backend = EvalBackend.create(exp)
    try:
        perf_result = backend.run_perf(op, shape=baseline_shape, dtype=baseline_dtype)
        perf_baseline = {
            "shape": baseline_shape,
            "dtype": baseline_dtype,
            "original_cycles": perf_result.original_cycles,
            "elapsed_ms": perf_result.elapsed_ms,
            "status": perf_result.status,
        }
    except Exception as exc:
        perf_baseline = {"error": str(exc), "status": "FAILED"}

    return QualifyResult(
        op_name=op.op_name,
        status="qualified",
        compile_ok=True,
        perf_baseline=perf_baseline,
    )


def qualify_manifest(
    operators: list["OpEntry"],
    platform: str,
    cann: Path,
) -> dict:
    """Qualify a list of operators and return a summary manifest.

    Args:
        operators:  List of OpEntry objects to qualify.
        platform:   Target platform string.
        cann:       Path to CANN installation root.

    Returns:
        Dict with keys:
        - qualified_at: ISO timestamp
        - platform: str
        - total_scanned: int
        - qualified: int
        - operators: {op_name: result_dict}
    """
    results: dict[str, dict] = {}
    qualified_count = 0

    for op in operators:
        result = qualify_operator(op, platform=platform, cann=cann)
        results[op.op_name] = result.to_dict()
        if result.is_qualified:
            qualified_count += 1

    return {
        "qualified_at": datetime.now(timezone.utc).isoformat(),
        "platform": platform,
        "total_scanned": len(operators),
        "qualified": qualified_count,
        "operators": results,
    }
