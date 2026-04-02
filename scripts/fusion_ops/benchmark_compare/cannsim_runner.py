#!/usr/bin/env python3
"""Module 3+4: Run cannsim for original and AI-generated versions.

Uses direct execution (not ``cannsim record``) with comprehensive
LD_LIBRARY_PATH. See cannsim SKILL.md §6 for rationale.
"""

import os
import re
import subprocess
from pathlib import Path

from scripts.fusion_ops.config import cfg

WORKSPACE = cfg.workspace_root
REPOS = {
    "ops-math": WORKSPACE / "ops-math",
    "ops-nn": WORKSPACE / "ops-nn",
    "ops-cv": WORKSPACE / "ops-cv",
    "ops-transformer": WORKSPACE / "ops-transformer",
}

# SoC → camodel simulator subdirectory
SOC_CAMODEL_MAP = {
    "Ascend950": "Ascend950PR_9599",
    "Ascend910B": "Ascend910B",
}


def _build_cannsim_env(cann: Path, vendor: str, soc: str) -> dict:
    """Build comprehensive environment for direct cannsim execution.

    LD_LIBRARY_PATH order matters — camodel MUST be first.
    """
    vendor_path = cann / "opp" / "vendors" / vendor
    camodel_subdir = SOC_CAMODEL_MAP.get(soc, "Ascend950PR_9599")
    camodel = cann / "tools" / "simulator" / camodel_subdir / "camodel"

    ld_paths = [
        str(camodel),
        f"{cann}/lib64",
        f"{cann}/aarch64-linux/lib64",
        f"{vendor_path}/op_api/lib",
        f"{vendor_path}/op_proto/lib/linux/aarch64",
        f"{vendor_path}/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64",
        f"{cann}/lib64/plugin/opskernel",
        f"{cann}/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64",
        str(cfg.cann_home.parent.parent / "driver" / "lib64"),
        str(cfg.cann_home.parent.parent / "driver" / "lib64" / "common"),
        str(cfg.cann_home.parent.parent / "driver" / "lib64" / "driver"),
    ]

    return {
        **os.environ,
        "ASCEND_HOME_PATH": str(cann),
        "ASCEND_TOOLKIT_HOME": str(cann),
        "ASCEND_OPP_PATH": f"{cann}/opp",
        "ASCEND_AICPU_PATH": str(cann),
        "ASCEND_CUSTOM_OPP_PATH": str(vendor_path),
        "PATH": f"{cann}/bin:{cann}/tools/ccec_compiler/bin:{os.environ.get('PATH', '')}",
        "LD_LIBRARY_PATH": ":".join(ld_paths),
    }


def run_both_versions(
    op_name: str,
    repo: str,
    original_vendor: str,
    ai_vendor: str = "ai_generated",
    soc: str = "Ascend950",
    cann: Path | None = None,
) -> dict:
    """Run cannsim for both original and AI-generated versions."""
    if cann is None:
        cann = cfg.cann_benchmark or cfg.cann_home
    repo_path = REPOS.get(repo)
    if not repo_path:
        return {"error": f"Repo not found: {repo}"}

    # Derive full vendor names (repo type suffix)
    repo_type = repo.replace("ops-", "")
    orig_full = original_vendor if original_vendor.endswith(f"_{repo_type}") else f"{original_vendor}_{repo_type}"
    ai_full = ai_vendor if ai_vendor.endswith(f"_{repo_type}") else f"{ai_vendor}_{repo_type}"

    result = {"op_name": op_name}

    result["original"] = _run_cannsim(
        op_name, repo_path, vendor=orig_full, soc=soc, cann=cann,
        label="original",
    )

    result["generated"] = _run_cannsim(
        op_name, repo_path, vendor=ai_full, soc=soc, cann=cann,
        label="generated",
    )

    return result


def _run_cannsim(
    op_name: str,
    repo_path: Path,
    vendor: str,
    soc: str,
    cann: Path,
    label: str,
) -> dict:
    """Run cannsim via direct execution for a single version."""
    binary = repo_path / "build" / f"test_aclnn_{op_name}"
    if not binary.exists():
        return {"status": "FAILED", "label": label, "error": f"Binary not found: {binary}"}

    # Create log directories (avoids camodel noise)
    binary_dir = binary.parent
    for d in ["log/ub_log", "log_ca", "run_log"]:
        (binary_dir / d).mkdir(parents=True, exist_ok=True)

    env = _build_cannsim_env(cann, vendor, soc)

    try:
        proc = subprocess.run(
            [f"./{binary.name}"],
            capture_output=True, text=True, timeout=300,
            env=env, cwd=str(binary_dir),
        )
        output = proc.stdout + proc.stderr
    except subprocess.TimeoutExpired:
        return {"status": "TIMEOUT", "label": label}

    # Exit 134 (SIGABRT) is OK — camodel cleanup bug
    if proc.returncode not in (0, 134, -6):
        return {
            "status": "FAILED",
            "label": label,
            "error": output[-2000:],
        }

    cycles = _extract_cycles(output)
    pipeline = _extract_pipeline_util(output)

    return {
        "status": "OK",
        "label": label,
        "cycles": cycles,
        "pipeline": pipeline,
        "output_snippet": output[-1000:],
    }


def _extract_cycles(output: str) -> int | None:
    """Extract cycle count from cannsim output."""
    for pat in [
        r'[Tt]otal\s+[Cc]ycles\s*[:=]\s*(\d+)',
        r'cycles\s*[:=]\s*(\d+)',
        r'cycle\s*[:=]\s*(\d+)',
    ]:
        m = re.search(pat, output)
        if m:
            return int(m.group(1))
    return None


def _extract_pipeline_util(output: str) -> dict:
    """Extract pipeline utilization from cannsim output."""
    util = {}
    for key, pat in {
        "scalar": r'[Ss]calar\s+[Uu]til(?:ization)?\s*[:=]\s*([\d.]+)',
        "vector": r'[Vv]ector\s+[Uu]til(?:ization)?\s*[:=]\s*([\d.]+)',
        "mte": r'MTE\s+[Uu]til(?:ization)?\s*[:=]\s*([\d.]+)',
    }.items():
        m = re.search(pat, output)
        if m:
            util[key] = float(m.group(1))
    return util
