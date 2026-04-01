#!/usr/bin/env python3
"""Module 2: Build AI-generated operator and install to ai_generated vendor.

Build verification is handled externally via gates.run_post_compile().
This module only does: build → install → verify install.
"""

import os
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


def build_and_install(
    op_name: str,
    repo: str,
    soc: str = "ascend950",
    cann: Path | None = None,
    vendor_name: str = "ai_generated",
) -> dict:
    """Build operator and install to dedicated vendor."""
    if cann is None:
        cann = cfg.cann_benchmark or cfg.cann_home
    repo_path = REPOS.get(repo)
    if not repo_path or not repo_path.is_dir():
        return {"status": "ERROR", "error": f"Repo not found: {repo}"}

    result = {"op_name": op_name, "repo": repo, "soc": soc, "vendor": vendor_name}

    build_result = _build(op_name, repo_path, soc, cann)
    result["build"] = build_result
    if build_result["status"] != "OK":
        result["status"] = "BUILD_FAILED"
        return result

    install_result = _install(build_result["run_pkg"], cann, vendor_name)
    result["install"] = install_result
    if install_result["status"] != "OK":
        result["status"] = "INSTALL_FAILED"
        return result

    verify_result = _verify_install(op_name, cann, vendor_name)
    result["verify"] = verify_result
    result["status"] = verify_result["status"]
    return result


def _build(op_name: str, repo_path: Path, soc: str, cann: Path) -> dict:
    """Run build.sh to compile the operator."""
    cmd = f"bash build.sh --pkg --soc={soc} --ops={op_name} --vendor_name=ai_generated -j16"
    env = {**os.environ, "ASCEND_HOME_PATH": str(cann)}

    try:
        proc = subprocess.run(
            cmd, shell=True, cwd=str(repo_path),
            capture_output=True, text=True, timeout=600, env=env,
        )
    except subprocess.TimeoutExpired:
        return {"status": "TIMEOUT", "error": "Build timed out after 600s"}

    build_output = (proc.stdout or "") + (proc.stderr or "")

    if proc.returncode != 0:
        return {
            "status": "FAILED",
            "error": proc.stderr[-2000:] if proc.stderr else "Unknown build error",
            "returncode": proc.returncode,
            "output": build_output,
        }

    build_out = repo_path / "build_out"
    run_pkgs = sorted(build_out.glob("*.run"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not run_pkgs:
        return {"status": "FAILED", "error": "Build succeeded but no .run found in build_out/",
                "output": build_output}

    return {"status": "OK", "run_pkg": str(run_pkgs[0]), "output": build_output}


def _install(run_pkg: str, cann: Path, vendor_name: str) -> dict:
    """Install .run package to vendor directory.

    Note: .run packages don't accept --vendor-name; the vendor name is baked
    in at build time (e.g., ai_generated_math for ops-math).
    """
    cmd = f"bash {run_pkg} --install-path={cann} --quiet"
    try:
        proc = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=120,
        )
    except subprocess.TimeoutExpired:
        return {"status": "TIMEOUT", "error": "Install timed out"}

    if proc.returncode != 0:
        return {"status": "FAILED", "error": proc.stderr[-1000:] if proc.stderr else "Unknown"}

    # Find the actual vendor directory (name is baked into the .run)
    vendor_path = _find_vendor_dir(cann, vendor_name)
    return {"status": "OK", "vendor_path": str(vendor_path) if vendor_path else "unknown"}


def _find_vendor_dir(cann: Path, vendor_name: str) -> Path | None:
    """Find the actual vendor directory after install.

    .run packages install to {cann}/vendors/{vendor}_{repo_suffix}/.
    The vendor name is baked in at build time, e.g., ai_generated_math.
    Search both vendors/ and opp/vendors/ for any dir matching the prefix.
    """
    for base in [cann / "vendors", cann / "opp" / "vendors"]:
        if not base.is_dir():
            continue
        # Exact match first
        exact = base / vendor_name
        if exact.is_dir():
            return exact
        # Prefix match (ai_generated → ai_generated_math, ai_generated_nn, etc.)
        for d in base.iterdir():
            if d.is_dir() and d.name.startswith(vendor_name):
                return d
    return None


def _verify_install(op_name: str, cann: Path, vendor_name: str) -> dict:
    """Verify kernel .o files exist in vendor directory."""
    vendor_dir = _find_vendor_dir(cann, vendor_name)
    if not vendor_dir or not vendor_dir.is_dir():
        return {"status": "FAILED", "error": f"Vendor dir not found for prefix '{vendor_name}' in {cann}"}

    kernel_files = list(vendor_dir.rglob("*.o"))
    json_files = list(vendor_dir.rglob("*.json"))
    if not kernel_files:
        return {"status": "FAILED", "error": f"No kernel .o files found in {vendor_dir}"}

    return {
        "status": "OK",
        "kernel_count": len(kernel_files),
        "json_count": len(json_files),
        "vendor_path": str(vendor_dir),
    }
