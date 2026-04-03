#!/usr/bin/env python3
"""Post-build verification for Ascend C operators.

Validates that kernel binaries were actually generated after build.sh
reports success. Catches silent OPC compilation failures.

Four-layer verification:
  Layer 1: Build log analysis (ERROR lines, "not generated!" warnings)
  Layer 2: Binary artifact verification (_binary.json → .o files)
  Layer 3: CMakeLists cross-validation (SUPPORT_COMPUTE_UNIT)
  Layer 4: Package existence check

Usage:
    python scripts/gate/build_verify.py --op abs --soc ascend950 --repo <workspace>/ops-math
    python scripts/gate/build_verify.py --op abs --soc ascend950 --repo <workspace>/ops-math --build-output "..."

Adapted from ascendc-agent-dev with path fixes for production binary layout.
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional


@dataclass
class BuildVerification:
    """Result of post-build verification."""
    op_name: str
    soc: str
    repo: str

    # Layer 1: Log analysis
    log_errors: list = field(default_factory=list)
    opc_failures: list = field(default_factory=list)

    # Layer 2: Binary artifact verification
    expected_binaries: list = field(default_factory=list)
    found_binaries: list = field(default_factory=list)
    missing_binaries: list = field(default_factory=list)

    # Layer 3: CMakeLists cross-validation
    cmake_socs: list = field(default_factory=list)

    # Layer 4: Package verification
    package_exists: bool = False

    # Conclusions
    kernel_compiled: bool = False
    overall_success: bool = False
    details: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

    def to_markdown(self) -> str:
        lines = [f"## Build Verification: {self.op_name} ({self.soc})"]
        lines.append(f"- Overall: {'PASS' if self.overall_success else 'FAIL'}")
        lines.append(f"- Kernel compiled: {'Yes' if self.kernel_compiled else 'No'}")

        if self.log_errors:
            lines.append(f"\n### Log Errors ({len(self.log_errors)})")
            for e in self.log_errors[:10]:
                lines.append(f"- {e}")

        if self.opc_failures:
            lines.append(f"\n### OPC Failures ({len(self.opc_failures)})")
            for f in self.opc_failures:
                lines.append(f"- {f}")

        if self.missing_binaries:
            lines.append(f"\n### Missing Binaries ({len(self.missing_binaries)})")
            for b in self.missing_binaries:
                lines.append(f"- {b}")

        if self.expected_binaries:
            lines.append(f"\n### Expected Binaries ({len(self.expected_binaries)})")
            for b in self.expected_binaries:
                status = "found" if b in self.found_binaries else "MISSING"
                lines.append(f"- {b} [{status}]")

        return "\n".join(lines)


def _analyze_build_log(build_output: str) -> tuple:
    """Layer 1: Analyze build log for errors and OPC failures.

    Returns (log_errors, opc_failures).
    """
    log_errors = []
    opc_failures = []

    if not build_output:
        return log_errors, opc_failures

    for line in build_output.split("\n"):
        stripped = line.strip()
        # Catch explicit ERROR lines from build system
        if "[ERROR]" in stripped or "Error:" in stripped:
            log_errors.append(stripped[:200])
        # Catch OPC "not generated!" warnings
        if "not generated!" in stripped.lower() or "not generated" in stripped.lower():
            opc_failures.append(stripped[:200])
        # Catch kernel compile failures that may be warnings
        if re.search(r"kernel.*fail|opc.*fail|ccec.*error", stripped, re.IGNORECASE):
            if stripped not in log_errors:
                log_errors.append(stripped[:200])

    return log_errors, opc_failures


def _find_op_dir(op_name: str, repo: Path) -> Optional[Path]:
    """Find operator directory within repo."""
    for category_dir in repo.iterdir():
        if not category_dir.is_dir() or category_dir.name.startswith("."):
            continue
        op_dir = category_dir / op_name
        if op_dir.is_dir():
            return op_dir
        # Check nested categories (e.g., ops-nn/activation/relu)
        for sub in category_dir.iterdir():
            if sub.is_dir() and sub.name == op_name:
                return sub
    return None


def _get_expected_binaries(op_name: str, soc: str, repo_path: str) -> list:
    """Layer 2a: Parse _binary.json to find expected kernel binary names.

    Searches in op_host/config/<soc>/<op_name>_binary.json.
    Returns list of expected bin_filename values.
    """
    repo = Path(repo_path)
    expected = []

    op_dir = _find_op_dir(op_name, repo)
    if not op_dir:
        return expected

    # Look for binary config: op_host/config/<soc>/<op>_binary.json
    config_dir = op_dir / "op_host" / "config" / soc
    if not config_dir.exists():
        for alt in [op_dir / "config" / soc, op_dir / "op_host" / "config"]:
            if alt.exists():
                config_dir = alt
                break

    binary_json = config_dir / f"{op_name}_binary.json"
    if not binary_json.exists():
        # Try other naming patterns
        for f in config_dir.glob("*_binary.json") if config_dir.exists() else []:
            binary_json = f
            break

    if not binary_json.exists():
        return expected

    try:
        with open(binary_json) as fp:
            data = json.load(fp)
        if isinstance(data, dict):
            # Production format: {"op_type": "...", "op_list": [{"bin_filename": "..."}]}
            op_list = data.get("op_list", [])
            for entry in op_list:
                if isinstance(entry, dict):
                    bf = entry.get("bin_filename", "")
                    if bf:
                        expected.append(bf)
            # Fallback: older format with "binaries" or "bin_list"
            if not expected:
                bins = data.get("binaries", data.get("bin_list", []))
                if isinstance(bins, list):
                    for entry in bins:
                        if isinstance(entry, dict):
                            bf = entry.get("bin_filename", entry.get("bin_file_name", ""))
                            if bf:
                                expected.append(bf)
            # Top-level bin_filename
            if not expected and "bin_filename" in data:
                expected.append(data["bin_filename"])
        elif isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict) and "bin_filename" in entry:
                    expected.append(entry["bin_filename"])
    except (json.JSONDecodeError, OSError):
        pass

    return expected


def _check_binaries(op_name: str, soc: str, repo_path: str, expected: list) -> list:
    """Layer 2b: Check which expected binaries actually exist as .o files.

    Production layout: build/binary/<soc>/bin/<soc>/<op_name>/*.o
    Returns list of found binary names.
    """
    repo = Path(repo_path)
    found = []

    # Production build output directories
    search_dirs = [
        repo / "build" / "binary" / soc / "bin" / soc / op_name,
        repo / "build" / "binary" / soc / "gen" / op_name,
        repo / "build" / "out" / soc / "gen" / op_name,
    ]

    existing_files = []
    for sd in search_dirs:
        if sd.exists():
            for f in sd.rglob("*"):
                existing_files.append(f.name)

    for bin_name in expected:
        # bin_filename is a prefix: "Neg_pipeline_fp16_001"
        # actual .o may be: "Neg_pipeline_fp16_001_high_performance.o"
        matched = any(
            ef.startswith(bin_name) and ef.endswith(".o")
            for ef in existing_files
        )
        if matched:
            found.append(bin_name)

    return found


def _check_cmake_socs(op_name: str, repo_path: str) -> list:
    """Layer 3: Parse CMakeLists.txt for SUPPORT_COMPUTE_UNIT values."""
    repo = Path(repo_path)
    op_dir = _find_op_dir(op_name, repo)
    if not op_dir:
        return []

    cmake_path = op_dir / "CMakeLists.txt"
    if not cmake_path.exists():
        return []

    try:
        content = cmake_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    socs = []
    for m in re.finditer(
        r'SUPPORT_COMPUTE_UNIT\s*["\']?(\w+)["\']?', content
    ):
        socs.append(m.group(1))

    for m in re.finditer(
        r'set\s*\(\s*COMPUTE_UNIT\s+["\']?(\w+)["\']?', content
    ):
        if m.group(1) not in socs:
            socs.append(m.group(1))

    return socs


def _check_package(op_name: str, soc: str, repo_path: str) -> bool:
    """Layer 4: Check if operator package was generated."""
    repo = Path(repo_path)

    pkg_paths = [
        repo / "build_out",  # Primary: CPack output directory
        repo / "build" / "out" / soc / "packages",
        repo / "build" / soc / "packages",
        repo / "build" / "packages",
    ]

    for pp in pkg_paths:
        if pp.exists():
            # Check for .run or .tar.gz files in this directory or subdirectories
            for f in pp.rglob("*"):
                if f.is_file() and (f.suffix == ".run" or f.suffix == ".gz"):
                    # Check if this package contains the operator (by name pattern)
                    if op_name.lower() in f.name.lower() or "ops-math" in f.name.lower():
                        return True

    return False


def verify_build(
    op_name: str,
    soc: str,
    repo: str,
    category: str = "",
    build_output: str = "",
) -> BuildVerification:
    """Run all 4 layers of build verification.

    Args:
        op_name: Operator name
        soc: Target SoC (e.g., "ascend950")
        repo: Repository path (e.g., "<workspace>/ops-math")
        category: Category path (optional, for directory resolution)
        build_output: Combined stdout+stderr from build.sh

    Returns:
        BuildVerification with all check results
    """
    v = BuildVerification(op_name=op_name, soc=soc, repo=repo)

    # Layer 1: Log analysis
    v.log_errors, v.opc_failures = _analyze_build_log(build_output)

    # Layer 2: Binary verification
    v.expected_binaries = _get_expected_binaries(op_name, soc, repo)
    if v.expected_binaries:
        v.found_binaries = _check_binaries(op_name, soc, repo, v.expected_binaries)
        v.missing_binaries = [b for b in v.expected_binaries if b not in v.found_binaries]
        v.kernel_compiled = len(v.missing_binaries) == 0
    else:
        # No binary config found — cannot verify, assume OK if no log errors
        v.kernel_compiled = len(v.log_errors) == 0 and len(v.opc_failures) == 0

    # Layer 3: CMakeLists cross-validation
    v.cmake_socs = _check_cmake_socs(op_name, repo)

    # Layer 4: Package check
    v.package_exists = _check_package(op_name, soc, repo)

    # Overall conclusion
    v.overall_success = (
        v.kernel_compiled
        and len(v.opc_failures) == 0
        and len(v.log_errors) == 0
    )

    # Build details string
    details = []
    if not v.kernel_compiled:
        details.append(f"Missing kernel binaries: {v.missing_binaries}")
    if v.opc_failures:
        details.append(f"OPC failures: {v.opc_failures}")
    if v.log_errors:
        details.append(f"Log errors: {len(v.log_errors)}")
    v.details = "; ".join(details) if details else "All checks passed"

    return v


def main():
    parser = argparse.ArgumentParser(
        description="Post-build verification for Ascend C operators"
    )
    parser.add_argument("--op", required=True, help="Operator name")
    parser.add_argument("--soc", required=True, help="Target SoC (e.g., ascend950)")
    parser.add_argument("--repo", required=True, help="Repository path")
    parser.add_argument("--category", default="", help="Category path within repo")
    parser.add_argument("--build-output", default="", help="Build log output to analyze")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--markdown", action="store_true", help="Output as Markdown")

    args = parser.parse_args()

    v = verify_build(
        op_name=args.op,
        soc=args.soc,
        repo=args.repo,
        category=args.category,
        build_output=args.build_output,
    )

    if args.json:
        print(v.to_json())
    elif args.markdown:
        print(v.to_markdown())
    else:
        status = "PASS" if v.overall_success else "FAIL"
        print(f"\nBuild Verification: {v.op_name} [{status}]")
        print(f"  SoC: {v.soc}")
        print(f"  Kernel compiled: {v.kernel_compiled}")
        print(f"  Package exists: {v.package_exists}")
        print(f"  CMake SoCs: {v.cmake_socs}")
        if v.expected_binaries:
            print(f"  Expected binaries: {len(v.expected_binaries)}")
            print(f"  Found binaries: {len(v.found_binaries)}")
            print(f"  Missing binaries: {len(v.missing_binaries)}")
        if v.log_errors:
            print(f"  Log errors: {len(v.log_errors)}")
        if v.opc_failures:
            print(f"  OPC failures: {len(v.opc_failures)}")
        print(f"  Details: {v.details}")

    sys.exit(0 if v.overall_success else 1)


if __name__ == "__main__":
    main()
