"""CannsimBackend for op_create evaluation using the cannsim simulator."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.fusion_ops.config import cfg
from scripts.fusion_ops.experiment.benchmarks.op_create.cannsim import (
    run_cannsim,
    sync_vendor_files,
)
from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base import (
    BuildResult,
    EvalBackend,
    PerfResult,
    PrecisionResult,
)
from scripts.fusion_ops.experiment.benchmarks.op_create.precision import (
    compare_three_way,
    compute_golden,
)

if TYPE_CHECKING:
    from scripts.fusion_ops.experiment.manifest import Experiment, OpEntry


WORKSPACE = cfg.workspace_root

REPO_VENDOR_MAP = {
    "ops-math": "custom_math_math",
    "ops-nn": "custom_nn",
    "ops-cv": "custom_cv_cv",
    "ops-transformer": "custom_nn_nn",
}


class CannsimBackend(EvalBackend):
    """Evaluation backend that uses the CANN hardware simulator."""

    def __init__(self, experiment: "Experiment") -> None:
        super().__init__(experiment)
        self._cann = experiment.cann
        self._soc = experiment.target_soc

    def build(self, op: "OpEntry") -> BuildResult:
        repo_path = cfg.repos.get(op.repo, WORKSPACE / op.repo)
        ai_vendor = f"ai_generated_{op.repo.replace('ops-', '')}"
        cann = self._cann
        soc = self._soc

        cmd = (
            f"bash build.sh --pkg --soc={soc} --ops={op.op_name} "
            f"--vendor_name=ai_generated -j16"
        )
        env = {**os.environ, "ASCEND_HOME_PATH": str(cann)}
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(repo_path),
            capture_output=True,
            text=True,
            timeout=600,
            env=env,
        )
        if proc.returncode != 0:
            log = (proc.stderr or "")[-2000:]
            return BuildResult(success=False, log=log)

        run_pkgs = sorted(
            repo_path.glob("build_out/*.run"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not run_pkgs:
            return BuildResult(success=False, log="No .run package found in build_out/")

        install_cmd = f"bash {run_pkgs[0]} --install-path={cann} --quiet"
        proc = subprocess.run(
            install_cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0:
            log = (proc.stderr or "")[-2000:]
            return BuildResult(success=False, log=log)

        sync_vendor_files(op.op_name, op.repo, ai_vendor, cann)
        return BuildResult(success=True, log="Build + install OK")

    def run_perf(self, op: "OpEntry", shape: list, dtype: str) -> PerfResult:
        cann = self._cann
        soc = self._soc
        original_vendor = REPO_VENDOR_MAP.get(op.repo, "custom_nn")
        ai_vendor = f"ai_generated_{op.repo.replace('ops-', '')}"

        orig = run_cannsim(
            op.op_name, op.repo, original_vendor, soc=soc, cann=cann, dtype=dtype
        )
        gen = run_cannsim(
            op.op_name, op.repo, ai_vendor, soc=soc, cann=cann, dtype=dtype
        )

        orig_cycles = orig.get("cycles") if orig.get("status") == "OK" else None
        gen_cycles = gen.get("cycles") if gen.get("status") == "OK" else None

        ratio: float | None = None
        if orig_cycles and gen_cycles and orig_cycles > 0:
            ratio = round(gen_cycles / orig_cycles, 3)

        return PerfResult(
            original_cycles=orig_cycles,
            generated_cycles=gen_cycles,
            ratio=ratio,
            shape=shape,
            dtype=dtype,
        )

    def run_precision(self, op: "OpEntry", shape: list, dtype: str) -> PrecisionResult:
        cann = self._cann
        soc = self._soc
        original_vendor = REPO_VENDOR_MAP.get(op.repo, "custom_nn")
        ai_vendor = f"ai_generated_{op.repo.replace('ops-', '')}"

        orig = run_cannsim(
            op.op_name, op.repo, original_vendor, soc=soc, cann=cann, dtype=dtype
        )
        gen = run_cannsim(
            op.op_name, op.repo, ai_vendor, soc=soc, cann=cann, dtype=dtype
        )

        gen_input = gen.get("input_array") if gen.get("status") == "OK" else None
        gen_output = gen.get("output_array") if gen.get("status") == "OK" else None
        orig_output = orig.get("output_array") if orig.get("status") == "OK" else None

        input_for_golden = gen_input
        if input_for_golden is None:
            input_for_golden = orig.get("input_array") if orig.get("status") == "OK" else None

        golden = None
        if input_for_golden is not None:
            golden = compute_golden(op.op_name, input_for_golden)

        comparison = compare_three_way(gen_output, orig_output, golden)

        return PrecisionResult(
            verdict=comparison.get("verdict", "FAIL"),
            generated_vs_golden=comparison.get("generated_vs_golden", {}),
            original_vs_golden=comparison.get("original_vs_golden", {}),
            generated_vs_original=comparison.get("generated_vs_original", {}),
            shape=shape,
            dtype=dtype,
        )
