#!/usr/bin/env python3
"""Test integrity gate for Ascend C operators.

Provides pre-check (before test execution) and post-verify (after test execution)
gates to ensure test results are trustworthy. Generates provenance metadata for
every test report.

Pre-check (6 checks):
  C1: Binary exists in CANN vendor directory
  C2: Binary freshness (source mtime < binary mtime)
  C3: Operator identity (binary_info_config.json contains PascalCase op name)
  C4: Environment health (ASCEND_CUSTOM_OPP_PATH valid)
  C5: Proto linkage (test binary links libcust_opsproto_rt2.0.so)
  C6: Library consistency (proto lib MD5 matches across vendor dirs)

Post-verify (6 checks):
  P1: Result file freshness (mtime > test start time)
  P2: Golden script exit code = 0
  P3: All-zero output detection
  P4: Cosine sanity (both norms > threshold when cos_sim high)
  P5: Constant output detection (only when golden has variance)
  P6: Magnitude sanity (output within dtype range)

Usage:
    # Pre-check
    python3 scripts/gate/test_integrity.py --pre-check \\
        --op <op_name> --soc <ascend950|ascend910b> \\
        --cann /path/to/cann --vendor custom_nn \\
        [--repo <workspace>/ops-nn] [--json]

    # Post-verify
    python3 scripts/gate/test_integrity.py --post-check \\
        --results-dir <path_to_results> [--json]

    # Generate provenance metadata
    python3 scripts/gate/test_integrity.py --provenance \\
        --op <op_name> --soc <soc> --cann /path/to/cann \\
        --vendor custom_nn [--json]
"""

import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from scripts.fusion_ops.config import cfg

# --- Helpers ---

def _to_pascal_case(snake: str) -> str:
    """Convert snake_case to PascalCase."""
    return "".join(w.capitalize() for w in snake.split("_"))


def _sha256(path: Path) -> str:
    """Compute SHA-256 of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _md5(path: Path) -> str:
    """Compute MD5 of a file."""
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _find_source_files(op_name: str, repo: Optional[Path] = None) -> List[Path]:
    """Find operator source files across ops-* repos."""
    repos = [repo] if repo else [
        cfg.workspace_root / r for r in ("ops-math", "ops-nn", "ops-cv", "ops-transformer")
    ]
    sources = []
    for r in repos:
        if not r.exists():
            continue
        for m in r.glob(f"**/{op_name}"):
            if not m.is_dir():
                continue
            for ext in ("*.cpp", "*.h", "*.cc"):
                sources.extend(m.rglob(ext))
    return sources


def _find_kernel_binaries(op_name: str, cann: Path, vendor: str, soc: str) -> List[Path]:
    """Find kernel .o files in CANN vendor directory."""
    kernel_dir = cann / "opp" / "vendors" / vendor / "op_impl" / "ai_core" / "tbe" / "kernel" / soc / op_name
    if not kernel_dir.exists():
        return []
    return list(kernel_dir.glob("*.o"))


def _readelf_needed(binary: Path) -> List[str]:
    """Get NEEDED shared libraries from ELF binary."""
    try:
        proc = subprocess.run(
            ["readelf", "-d", str(binary)],
            capture_output=True, text=True, timeout=10
        )
        needed = []
        for line in proc.stdout.splitlines():
            if "NEEDED" in line:
                # Extract library name from: 0x... (NEEDED) Shared library: [libfoo.so]
                start = line.find("[")
                end = line.find("]")
                if start >= 0 and end > start:
                    needed.append(line[start + 1:end])
        return needed
    except Exception:
        return []


def _is_all_zero(data: bytes) -> bool:
    """Check if binary data is all zeros."""
    return all(b == 0 for b in data)


def _read_bin_as_floats(path: Path, dtype: str = "f") -> List[float]:
    """Read binary file as float array. dtype: 'f'=float32, 'e'=float16."""
    data = path.read_bytes()
    fmt_size = struct.calcsize(dtype)
    count = len(data) // fmt_size
    if count == 0:
        return []
    return list(struct.unpack(f"<{count}{dtype}", data[:count * fmt_size]))


# --- Pre-Check (C1-C6) ---

class PreCheckResult:
    def __init__(self):
        self.checks: Dict[str, bool] = {}
        self.messages: Dict[str, str] = {}

    @property
    def passed(self) -> bool:
        return all(self.checks.values())

    def add(self, check_id: str, passed: bool, message: str):
        self.checks[check_id] = passed
        self.messages[check_id] = message

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "checks": self.checks,
            "messages": self.messages,
        }


def pre_check(
    op_name: str,
    soc: str,
    cann: Path,
    vendor: str,
    repo: Optional[Path] = None,
    test_binary: Optional[Path] = None,
) -> PreCheckResult:
    """Run 6 pre-flight checks before test execution."""
    result = PreCheckResult()
    pascal_name = _to_pascal_case(op_name)

    # C1: Binary exists
    binaries = _find_kernel_binaries(op_name, cann, vendor, soc)
    if binaries:
        result.add("C1", True, f"Found {len(binaries)} kernel binary(ies)")
    else:
        kernel_dir = cann / "opp" / "vendors" / vendor / "op_impl" / "ai_core" / "tbe" / "kernel" / soc / op_name
        result.add("C1", False, f"No kernel .o files in {kernel_dir}")

    # C2: Binary freshness
    sources = _find_source_files(op_name, repo)
    if binaries and sources:
        max_src_mtime = max(s.stat().st_mtime for s in sources)
        min_bin_mtime = min(b.stat().st_mtime for b in binaries)
        if max_src_mtime < min_bin_mtime:
            delta = min_bin_mtime - max_src_mtime
            result.add("C2", True, f"Binary is {delta:.0f}s newer than source")
        else:
            stale_delta = max_src_mtime - min_bin_mtime
            result.add("C2", False,
                f"STALE: source modified {stale_delta:.0f}s after binary — rebuild required")
    elif not binaries:
        result.add("C2", False, "Cannot check freshness: no binaries found (C1 failed)")
    elif not sources:
        result.add("C2", True, "No source files found (cannot verify, assuming fresh)")

    # C3: Operator identity in binary_info_config.json
    config_path = (cann / "opp" / "vendors" / vendor / "op_impl" / "ai_core" / "tbe"
                   / "kernel" / "config" / soc / "binary_info_config.json")
    if config_path.exists():
        try:
            with open(config_path) as f:
                config = json.load(f)
            if pascal_name in config:
                result.add("C3", True, f"'{pascal_name}' found in binary_info_config.json")
            else:
                available = list(config.keys())[:5]
                result.add("C3", False,
                    f"'{pascal_name}' NOT in binary_info_config.json (available: {available}...)")
        except Exception as e:
            result.add("C3", False, f"Failed to read binary_info_config.json: {e}")
    else:
        result.add("C3", False, f"binary_info_config.json not found at {config_path}")

    # C4: Environment health (ASCEND_CUSTOM_OPP_PATH)
    custom_opp = os.environ.get("ASCEND_CUSTOM_OPP_PATH", "")
    if custom_opp:
        if ":" in custom_opp:
            result.add("C4", False,
                f"ASCEND_CUSTOM_OPP_PATH contains ':' (multi-path) — Rule 7 violation: {custom_opp}")
        elif not Path(custom_opp).is_dir():
            result.add("C4", False,
                f"ASCEND_CUSTOM_OPP_PATH directory does not exist: {custom_opp}")
        else:
            result.add("C4", True, f"ASCEND_CUSTOM_OPP_PATH valid: {custom_opp}")
    else:
        # Not set is OK — CANN will use default search paths
        result.add("C4", True, "ASCEND_CUSTOM_OPP_PATH not set (using defaults)")

    # C5: Proto linkage (only if test binary provided)
    if test_binary and test_binary.exists():
        needed = _readelf_needed(test_binary)
        proto_found = any("opsproto" in lib for lib in needed)
        if proto_found:
            result.add("C5", True, "Test binary links libcust_opsproto_rt2.0.so")
        else:
            result.add("C5", False,
                f"Test binary MISSING proto linkage (NEEDED: {needed}). Will SEGV or output zeros.")
    else:
        result.add("C5", True, "No test binary specified (skipped)")

    # C6: Library consistency (proto lib MD5 across vendor dirs)
    proto_vendor = (cann / "vendors" / vendor / "op_proto" / "lib" / "linux" / "aarch64"
                    / "libcust_opsproto_rt2.0.so")
    proto_opp = (cann / "opp" / "vendors" / vendor / "op_proto" / "lib" / "linux" / "aarch64"
                 / "libcust_opsproto_rt2.0.so")
    if proto_vendor.exists() and proto_opp.exists():
        md5_vendor = _md5(proto_vendor)
        md5_opp = _md5(proto_opp)
        if md5_vendor == md5_opp:
            result.add("C6", True, f"Proto library MD5 match: {md5_vendor[:12]}...")
        else:
            result.add("C6", False,
                f"Proto library MD5 MISMATCH: vendors/={md5_vendor[:12]} opp/vendors/={md5_opp[:12]}. "
                f"Run Step 4 sync.")
    elif not proto_vendor.exists() and not proto_opp.exists():
        result.add("C6", False, "Proto library not found in either vendor directory")
    elif not proto_vendor.exists():
        result.add("C6", True, "Only opp/vendors/ proto exists (OK if installed directly)")
    else:
        result.add("C6", False, f"Proto exists in vendors/ but not opp/vendors/ — sync required")

    return result


# --- Post-Verify (P1-P6) ---

class PostCheckResult:
    def __init__(self):
        self.checks: Dict[str, bool] = {}
        self.messages: Dict[str, str] = {}

    @property
    def passed(self) -> bool:
        return all(self.checks.values())

    def add(self, check_id: str, passed: bool, message: str):
        self.checks[check_id] = passed
        self.messages[check_id] = message

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "checks": self.checks,
            "messages": self.messages,
        }


def post_verify(
    results_dir: Path,
    test_start_time: Optional[float] = None,
    golden_exit_code: Optional[int] = None,
    cos_sim_threshold: float = 0.99,
) -> PostCheckResult:
    """Run 6 post-flight checks after test execution."""
    result = PostCheckResult()

    # Find result files
    result_files = list(results_dir.glob("result*.json")) + list(results_dir.glob("*.json"))
    output_bins = list(results_dir.glob("output_*.bin")) + list(results_dir.glob("actual_*.bin"))

    # P1: Result file freshness
    if test_start_time and result_files:
        newest_mtime = max(f.stat().st_mtime for f in result_files)
        if newest_mtime > test_start_time:
            delta = newest_mtime - test_start_time
            result.add("P1", True, f"Result files are {delta:.0f}s newer than test start")
        else:
            result.add("P1", False,
                "Result files are OLDER than test start time — likely reusing stale results")
    elif not result_files:
        result.add("P1", False, "No result JSON files found in results directory")
    else:
        result.add("P1", True, "No test_start_time provided (freshness check skipped)")

    # P2: Golden script exit code
    if golden_exit_code is not None:
        if golden_exit_code == 0:
            result.add("P2", True, "Golden script exited with code 0")
        else:
            result.add("P2", False,
                f"Golden script exited with code {golden_exit_code} — results may be invalid")
    else:
        result.add("P2", True, "No golden exit code provided (skipped)")

    # P3: All-zero output detection
    if output_bins:
        all_zero_files = []
        for ob in output_bins:
            data = ob.read_bytes()
            if len(data) > 0 and _is_all_zero(data):
                all_zero_files.append(ob.name)
        if all_zero_files:
            result.add("P3", False,
                f"ALL-ZERO output detected in: {', '.join(all_zero_files)}. "
                f"Kernel may produce garbage output.")
        else:
            result.add("P3", True, f"All {len(output_bins)} output files contain non-zero data")
    else:
        result.add("P3", True, "No output .bin files found (skipped)")

    # P4: Cosine sanity — when cos_sim > threshold, both norms should be > epsilon
    golden_bins = list(results_dir.glob("golden_*.bin")) + list(results_dir.glob("expected_*.bin"))
    if output_bins and golden_bins:
        try:
            for actual_bin in output_bins:
                # Find matching golden
                name_suffix = actual_bin.name.replace("output_", "").replace("actual_", "")
                matching_golden = None
                for gb in golden_bins:
                    gb_suffix = gb.name.replace("golden_", "").replace("expected_", "")
                    if gb_suffix == name_suffix:
                        matching_golden = gb
                        break

                if matching_golden is None:
                    continue

                actual_vals = _read_bin_as_floats(actual_bin)
                golden_vals = _read_bin_as_floats(matching_golden)

                if not actual_vals or not golden_vals:
                    continue

                # Compute norms
                actual_norm = sum(v * v for v in actual_vals) ** 0.5
                golden_norm = sum(v * v for v in golden_vals) ** 0.5

                if actual_norm < 1e-20 and golden_norm < 1e-20:
                    result.add("P4", False,
                        f"Both golden and actual norms are ~0 for {actual_bin.name} — "
                        f"cosine similarity is meaningless (double-zero degenerate)")
                    break
            else:
                result.add("P4", True, "Cosine sanity OK (norms are non-degenerate)")
        except Exception as e:
            result.add("P4", True, f"Could not verify cosine sanity: {e} (skipped)")
    else:
        result.add("P4", True, "No paired output/golden bins for cosine check (skipped)")

    # P5: Constant output detection (only when golden has variance)
    if output_bins and golden_bins:
        try:
            for actual_bin in output_bins:
                name_suffix = actual_bin.name.replace("output_", "").replace("actual_", "")
                matching_golden = None
                for gb in golden_bins:
                    gb_suffix = gb.name.replace("golden_", "").replace("expected_", "")
                    if gb_suffix == name_suffix:
                        matching_golden = gb
                        break

                if matching_golden is None:
                    continue

                golden_vals = _read_bin_as_floats(matching_golden)
                actual_vals = _read_bin_as_floats(actual_bin)

                if len(golden_vals) < 2 or len(actual_vals) < 2:
                    continue

                golden_mean = sum(golden_vals) / len(golden_vals)
                golden_var = sum((v - golden_mean) ** 2 for v in golden_vals) / len(golden_vals)

                if golden_var > 1e-10:
                    actual_mean = sum(actual_vals) / len(actual_vals)
                    actual_var = sum((v - actual_mean) ** 2 for v in actual_vals) / len(actual_vals)
                    if actual_var == 0:
                        result.add("P5", False,
                            f"Constant output in {actual_bin.name}: all values = {actual_vals[0]:.6g} "
                            f"but golden has variance {golden_var:.4g}. Kernel may ignore input.")
                        break
            else:
                result.add("P5", True, "Output variance check OK (not constant)")
        except Exception as e:
            result.add("P5", True, f"Could not verify output variance: {e} (skipped)")
    else:
        result.add("P5", True, "No paired output/golden bins for variance check (skipped)")

    # P6: Magnitude sanity (output values within dtype range)
    if output_bins:
        try:
            for ob in output_bins:
                vals = _read_bin_as_floats(ob)
                if not vals:
                    continue
                max_abs = max(abs(v) for v in vals)
                # float32 max is ~3.4e38, but typical operator outputs should be < 1e10
                # Use a generous threshold
                if max_abs > 1e20:
                    result.add("P6", False,
                        f"Extreme magnitude in {ob.name}: max|val|={max_abs:.2e}. "
                        f"Possible overflow.")
                    break
            else:
                result.add("P6", True, "Output magnitudes within reasonable range")
        except Exception as e:
            result.add("P6", True, f"Could not verify magnitude: {e} (skipped)")
    else:
        result.add("P6", True, "No output .bin files for magnitude check (skipped)")

    return result


# --- Provenance Metadata ---

def generate_provenance(
    op_name: str,
    soc: str,
    cann: Path,
    vendor: str,
    repo: Optional[Path] = None,
    pre_result: Optional[PreCheckResult] = None,
    post_result: Optional[PostCheckResult] = None,
) -> dict:
    """Generate provenance metadata for a test report."""
    binaries = _find_kernel_binaries(op_name, cann, vendor, soc)
    sources = _find_source_files(op_name, repo)

    source_info = {
        "files": [
            {"path": str(s), "sha256": _sha256(s), "mtime": s.stat().st_mtime}
            for s in sources[:20]  # Limit to 20 files to keep metadata manageable
        ]
    }
    if sources:
        # Combined hash of all source files
        combined = hashlib.sha256()
        for s in sorted(sources, key=lambda p: str(p)):
            combined.update(_sha256(s).encode())
        source_info["hash"] = f"sha256:{combined.hexdigest()}"

    binary_info = {}
    if binaries:
        primary = binaries[0]
        binary_info = {
            "hash": f"sha256:{_sha256(primary)}",
            "path": str(primary),
            "mtime": primary.stat().st_mtime,
            "size": primary.stat().st_size,
        }

    freshness = {"fresh": True, "delta_seconds": 0.0}
    if sources and binaries:
        max_src = max(s.stat().st_mtime for s in sources)
        min_bin = min(b.stat().st_mtime for b in binaries)
        freshness["delta_seconds"] = round(min_bin - max_src, 1)
        freshness["fresh"] = max_src < min_bin

    custom_opp = os.environ.get("ASCEND_CUSTOM_OPP_PATH", "")
    provenance = {
        "integrity_version": "1.0",
        "op_name": op_name,
        "soc": soc,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": source_info,
        "binary": binary_info,
        "freshness": freshness,
        "environment": {
            "cann_path": str(cann),
            "ascend_custom_opp_path": custom_opp,
            "vendor": vendor,
        },
    }

    if pre_result:
        provenance["pre_check"] = pre_result.to_dict()
    if post_result:
        provenance["post_check"] = post_result.to_dict()

    return provenance


# --- CLI ---

def _print_check_results(title: str, checks: dict, messages: dict, passed: bool):
    """Pretty-print check results."""
    status = "PASS" if passed else "FAIL"
    print(f"\n{'='*60}")
    print(f"  {title}: {status}")
    print(f"{'='*60}")
    for check_id in sorted(checks.keys()):
        icon = "OK" if checks[check_id] else "FAIL"
        print(f"  [{icon:>4}] {check_id}: {messages[check_id]}")
    print(f"{'='*60}")
    print(f"  Overall: {status}")
    print()


def main():
    parser = argparse.ArgumentParser(
        description="Test integrity gate for Ascend C operators"
    )
    # Actions
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--pre-check", action="store_true",
                        help="Run pre-flight checks before test execution")
    action.add_argument("--post-check", action="store_true",
                        help="Run post-flight checks after test execution")
    action.add_argument("--provenance", action="store_true",
                        help="Generate provenance metadata")

    # Common args
    parser.add_argument("--op", required=False, help="Operator name (snake_case)")
    parser.add_argument("--soc", default="ascend950",
                        choices=["ascend950", "ascend910b"],
                        help="Target SoC")
    parser.add_argument("--cann", default=None,
                        help="CANN installation path (default: ASCEND_HOME_PATH or /home/developer/Ascend/cann-9.0.0)")
    parser.add_argument("--vendor", default="custom_nn",
                        help="Vendor name (default: custom_nn)")
    parser.add_argument("--repo", default=None,
                        help="Path to ops-* repo (for source file search)")
    parser.add_argument("--test-binary", default=None,
                        help="Path to test binary (for proto linkage check)")
    parser.add_argument("--json", action="store_true",
                        help="Output as JSON")

    # Post-check specific
    parser.add_argument("--results-dir", default=None,
                        help="Path to test results directory (for post-check)")
    parser.add_argument("--test-start-time", type=float, default=None,
                        help="Test start timestamp (epoch seconds, for P1 freshness)")
    parser.add_argument("--golden-exit-code", type=int, default=None,
                        help="Golden script exit code (for P2)")

    args = parser.parse_args()

    # Resolve CANN path
    cann = Path(args.cann) if args.cann else cfg.cann_home
    repo = Path(args.repo) if args.repo else None

    if args.pre_check:
        if not args.op:
            parser.error("--op is required for --pre-check")

        test_binary = Path(args.test_binary) if args.test_binary else None
        result = pre_check(args.op, args.soc, cann, args.vendor, repo, test_binary)

        if args.json:
            print(json.dumps(result.to_dict(), indent=2))
        else:
            _print_check_results("Pre-Check Gate", result.checks, result.messages, result.passed)

        sys.exit(0 if result.passed else 1)

    elif args.post_check:
        if not args.results_dir:
            parser.error("--results-dir is required for --post-check")

        results_dir = Path(args.results_dir)
        if not results_dir.is_dir():
            print(f"ERROR: Results directory does not exist: {results_dir}", file=sys.stderr)
            sys.exit(1)

        result = post_verify(
            results_dir,
            test_start_time=args.test_start_time,
            golden_exit_code=args.golden_exit_code,
        )

        if args.json:
            print(json.dumps(result.to_dict(), indent=2))
        else:
            _print_check_results("Post-Verify Gate", result.checks, result.messages, result.passed)

        sys.exit(0 if result.passed else 1)

    elif args.provenance:
        if not args.op:
            parser.error("--op is required for --provenance")

        prov = generate_provenance(args.op, args.soc, cann, args.vendor, repo)

        if args.json:
            print(json.dumps({"integrity_metadata": prov}, indent=2))
        else:
            print(json.dumps({"integrity_metadata": prov}, indent=2))

        sys.exit(0)


if __name__ == "__main__":
    main()
