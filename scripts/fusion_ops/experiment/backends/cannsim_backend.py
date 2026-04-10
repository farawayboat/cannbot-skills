"""CannsimBackend — evaluation backend for Ascend950 using the cannsim simulator.

Extracts build/perf/precision logic that previously lived directly in evaluator.py,
delegating to the cannsim and precision modules for actual execution.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.fusion_ops.config import cfg
from scripts.fusion_ops.experiment.cannsim import run_cannsim, sync_vendor_files
from scripts.fusion_ops.experiment.precision import compute_golden, compare_three_way
from scripts.fusion_ops.experiment.backends.base import (
    EvalBackend,
    BuildResult,
    PerfResult,
    PrecisionResult,
)

if TYPE_CHECKING:
    from scripts.fusion_ops.experiment.manifest import Experiment, OpEntry

WORKSPACE = cfg.workspace_root

# Map repo name → original vendor name used for cannsim runs
REPO_VENDOR_MAP = {
    "ops-math": "custom_math_math",
    "ops-nn": "custom_nn",
    "ops-cv": "custom_cv_cv",
    "ops-transformer": "custom_nn_nn",
}


class CannsimBackend(EvalBackend):
    """Evaluation backend that uses the CANN hardware simulator (cannsim).

    Supports Ascend950 SoCs only.  build() compiles the operator via ``build.sh``
    and installs the generated package into the CANN tree.  run_perf() and
    run_precision() drive cannsim for both the original and AI-generated vendor.
    """

    def __init__(self, experiment: "Experiment") -> None:
        super().__init__(experiment)
        self._cann = experiment.cann
        self._soc = experiment.target_soc

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def build(self, op: "OpEntry") -> BuildResult:
        """Build and install *op* into the CANN tree.

        Steps:
        1. Run ``build.sh --pkg`` inside the repo directory.
        2. Find the generated ``.run`` package and install it with ``--install-path``.
        3. Call sync_vendor_files() to propagate the installed files into opp/vendors/.

        Returns BuildResult(success=True) on full success, False otherwise.
        """
        repo_path = cfg.repos.get(op.repo, WORKSPACE / op.repo)
        ai_vendor = f"ai_generated_{op.repo.replace('ops-', '')}"
        cann = self._cann
        soc = self._soc

        # --- Step 1: build ---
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

        # --- Step 2: install ---
        run_pkgs = sorted(
            repo_path.glob("build_out/*.run"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not run_pkgs:
            return BuildResult(
                success=False,
                log="No .run package found in build_out/",
            )

        install_cmd = (
            f"bash {run_pkgs[0]} --install-path={cann} --quiet"
        )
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

        # --- Step 3: sync vendor files ---
        sync_vendor_files(op.op_name, op.repo, ai_vendor, cann)

        return BuildResult(success=True, log="Build + install OK")

    # ------------------------------------------------------------------
    # Performance
    # ------------------------------------------------------------------

    def run_perf(
        self,
        op: "OpEntry",
        shape: list,
        dtype: str,
    ) -> PerfResult:
        """Compare cycle counts between the original and AI-generated vendor.

        Runs cannsim twice (original vendor, ai_generated vendor) and returns
        a PerfResult with the cycle counts and ratio.
        """
        cann = self._cann
        soc = self._soc
        original_vendor = REPO_VENDOR_MAP.get(op.repo, "custom_nn")
        ai_vendor = f"ai_generated_{op.repo.replace('ops-', '')}"

        orig = run_cannsim(
            op.op_name, op.repo, original_vendor,
            soc=soc, cann=cann, dtype=dtype,
        )
        gen = run_cannsim(
            op.op_name, op.repo, ai_vendor,
            soc=soc, cann=cann, dtype=dtype,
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

    # ------------------------------------------------------------------
    # Precision
    # ------------------------------------------------------------------

    def run_precision(
        self,
        op: "OpEntry",
        shape: list,
        dtype: str,
    ) -> PrecisionResult:
        """Three-way precision comparison: generated vs golden vs original.

        Runs cannsim for both vendors, computes a golden reference from the
        input tensor, and delegates to compare_three_way() for metrics.
        """
        cann = self._cann
        soc = self._soc
        original_vendor = REPO_VENDOR_MAP.get(op.repo, "custom_nn")
        ai_vendor = f"ai_generated_{op.repo.replace('ops-', '')}"

        orig = run_cannsim(
            op.op_name, op.repo, original_vendor,
            soc=soc, cann=cann, dtype=dtype,
        )
        gen = run_cannsim(
            op.op_name, op.repo, ai_vendor,
            soc=soc, cann=cann, dtype=dtype,
        )

        gen_input = gen.get("input_array") if gen.get("status") == "OK" else None
        gen_output = gen.get("output_array") if gen.get("status") == "OK" else None
        orig_output = orig.get("output_array") if orig.get("status") == "OK" else None

        # Prefer gen's input for golden; fall back to orig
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
