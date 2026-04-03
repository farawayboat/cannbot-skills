#!/usr/bin/env python3
"""Deterministic lint checks for Ascend C operator directories.

Performs 5 checks:
  1. API whitelist      — kernel code only uses whitelisted AscendC APIs
  2. dtype consistency  — spec.json dtypes match _def.cpp and binary.json
  3. SoC consistency    — _def.cpp AddConfig SoC matches CMakeLists SUPPORT_COMPUTE_UNIT
  4. TilingKey match    — tiling source key values match simplified_key.ini
  5. namespace check    — kernel .cpp/.h files use AscendC or optiling namespaces

Usage:
    python scripts/lint_operator.py <op_dir>
    python scripts/lint_operator.py <op_dir> --spec <spec.json> --json
    python scripts/lint_operator.py <op_dir> --severity error
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Data model (mirrors validate_op.py)
# ---------------------------------------------------------------------------

@dataclass
class Issue:
    severity: str  # "error" | "warning"
    check: str     # short check id
    message: str
    file: Optional[str] = None

    def to_dict(self):
        d = {"severity": self.severity, "check": self.check, "message": self.message}
        if self.file:
            d["file"] = self.file
        return d


@dataclass
class LintResult:
    op_name: str
    op_dir: str
    issues: list = field(default_factory=list)
    checks_run: list = field(default_factory=list)

    @property
    def errors(self):
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self):
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def clean(self):
        return len(self.errors) == 0

    def to_dict(self):
        return {
            "op_name": self.op_name,
            "op_dir": self.op_dir,
            "clean": self.clean,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "checks_run": self.checks_run,
            "issues": [i.to_dict() for i in self.issues],
        }


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

from scripts.fusion_ops.config import cfg

AGENT_DIR = cfg.project_root
API_WHITELIST_PATH = AGENT_DIR / "docs" / "knowledge" / "api_whitelist.md"

DTYPE_MAP = {
    "fp16": "ge::DT_FLOAT16",
    "float16": "ge::DT_FLOAT16",
    "fp32": "ge::DT_FLOAT",
    "float32": "ge::DT_FLOAT",
    "float": "ge::DT_FLOAT",
    "bf16": "ge::DT_BF16",
    "bfloat16": "ge::DT_BF16",
    "int8": "ge::DT_INT8",
    "int16": "ge::DT_INT16",
    "int32": "ge::DT_INT32",
    "int64": "ge::DT_INT64",
    "uint8": "ge::DT_UINT8",
    "uint16": "ge::DT_UINT16",
    "uint32": "ge::DT_UINT32",
    "uint64": "ge::DT_UINT64",
    "bool": "ge::DT_BOOL",
    "double": "ge::DT_DOUBLE",
    "fp64": "ge::DT_DOUBLE",
    "float64": "ge::DT_DOUBLE",
}

# binary.json dtype names → ge:: mapping
BINARY_DTYPE_MAP = {
    "float16": "ge::DT_FLOAT16",
    "float32": "ge::DT_FLOAT",
    "bfloat16": "ge::DT_BF16",
    "int8": "ge::DT_INT8",
    "int16": "ge::DT_INT16",
    "int32": "ge::DT_INT32",
    "int64": "ge::DT_INT64",
    "uint8": "ge::DT_UINT8",
    "uint16": "ge::DT_UINT16",
    "uint32": "ge::DT_UINT32",
    "uint64": "ge::DT_UINT64",
    "bool": "ge::DT_BOOL",
    "double": "ge::DT_DOUBLE",
}

# AscendC infrastructure types/methods — not compute APIs, safe to ignore
_ASCENDC_INFRA = frozenset({
    # Tensor & buffer types
    "LocalTensor", "GlobalTensor", "TBuf", "TQue", "TPipe",
    # Buffer/queue operations
    "AllocTensor", "FreeTensor", "EnQue", "DeQue", "Get",
    "InitBuffer", "SetGlobalBuffer", "GetBlockIdx", "GetBlockNum",
    # Lifecycle methods (user-defined)
    "Init", "Process", "Compute", "CopyIn", "CopyOut",
    # DAG infrastructure
    "ElementwiseSch", "DAGSch", "Bind", "Elems", "MemOptCfg", "MemLevel",
    # Placeholder namespace
    "In0", "In1", "In2", "Out0", "Out1", "Out2",
    # Op registration
    "OpDef", "OpAICoreConfig",
    # Macros
    "KERNEL_TASK_TYPE_DEFAULT", "REGISTER_TILING_DEFAULT",
    "GET_TILING_DATA_WITH_STRUCT", "TILING_KEY_IS", "GM_ADDR",
    "KERNEL_TYPE_AIV_ONLY", "OP_ADD", "OP_CHECK_NULL_WITH_CONTEXT",
    "OP_CHECK_IF", "OP_LOGE", "OP_LOGD", "OP_LOGI", "OP_LOGW",
    "ASSERT", "DTYPE_X", "DTYPE_Y",
})


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_api_whitelist() -> set:
    """Extract API names from api_whitelist.md backtick-delimited entries."""
    if not API_WHITELIST_PATH.exists():
        return set()
    content = API_WHITELIST_PATH.read_text(encoding="utf-8")
    # Extract backtick-delimited names: `Add`, `Sub`, etc.
    # Also handle `DataCopy<T, LoadDist>` → DataCopy
    raw = re.findall(r'`(\w+)(?:<[^`]*>)?`', content)
    # Also extract Vec:: names from the DAG section code blocks
    vec_apis = re.findall(r'\bVec::(\w+)', content)
    apis = set(raw) | set(vec_apis)
    # Remove section headers and non-API words
    apis -= {"file", "topic", "agents", "platform", "all", "重要", "注意"}
    return apis


def _find_files(op_dir: Path, patterns: list) -> list:
    """Find files matching glob patterns under op_dir."""
    results = []
    for pat in patterns:
        results.extend(op_dir.glob(pat))
    return results


def _strip_comments(content: str) -> str:
    """Remove C and C++ style comments from source code."""
    # Remove block comments /* ... */
    content = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)
    # Remove line comments // ...
    content = re.sub(r'//[^\n]*', '', content)
    return content


def _extract_kernel_api_calls(content: str) -> set:
    """Extract AscendC API calls from kernel source code.

    Conservative approach: only check explicitly qualified AscendC:: calls.
    Bare calls in 'using namespace AscendC' are too noisy to lint reliably.
    """
    content = _strip_comments(content)
    calls = set()
    # Match AscendC::Foo( or AscendC::Foo<
    for m in re.finditer(r'AscendC::(\w+)\s*[<(]', content):
        calls.add(m.group(1))
    return calls


def _extract_def_dtypes(def_content: str) -> set:
    """Extract ge::DT_* types from _def.cpp DataType() calls."""
    return set(re.findall(r'(ge::DT_\w+)', def_content))


def _extract_def_socs(def_content: str) -> set:
    """Extract SoC names from _def.cpp AddConfig() calls."""
    return set(re.findall(r'AddConfig\s*\(\s*"(\w+)"', def_content))


def _extract_cmake_socs(cmake_content: str) -> set:
    """Extract SoC names from CMakeLists.txt SUPPORT_COMPUTE_UNIT."""
    m = re.search(r'set\s*\(\s*SUPPORT_COMPUTE_UNIT\s+(.*?)\)', cmake_content, re.DOTALL)
    if not m:
        return set()
    return set(re.findall(r'"(\w+)"', m.group(1)))


def _extract_tiling_keys(tiling_content: str) -> set:
    """Extract tiling key values from tiling source (SetTilingKey / TILING_KEY_IS)."""
    keys = set()
    # SetTilingKey(CONST_NAME) — look for constexpr uint64_t ... = NNN;
    for m in re.finditer(r'constexpr\s+uint64_t\s+\w+\s*=\s*(\d+)', tiling_content):
        keys.add(m.group(1))
    # Direct numeric: SetTilingKey(101)
    for m in re.finditer(r'SetTilingKey\s*\(\s*(\d+)', tiling_content):
        keys.add(m.group(1))
    return keys


def _extract_kernel_tiling_keys(kernel_content: str) -> set:
    """Extract TILING_KEY_IS values from kernel source."""
    keys = set()
    for m in re.finditer(r'TILING_KEY_IS\s*\(\s*(\d+)', kernel_content):
        keys.add(m.group(1))
    return keys


def _parse_simplified_key_ini(ini_content: str) -> set:
    """Extract key values from simplified_key.ini."""
    keys = set()
    for line in ini_content.splitlines():
        line = line.strip()
        if line.startswith(";") or line.startswith("[") or not line:
            continue
        # format: key_name=value  (e.g., default=0)
        m = re.match(r'\w+\s*=\s*(\d+)', line)
        if m:
            keys.add(m.group(1))
    return keys


# ---------------------------------------------------------------------------
# Check implementations
# ---------------------------------------------------------------------------

def check_api_whitelist(op_dir: Path, result: LintResult):
    """Check 1: Kernel code only uses whitelisted AscendC APIs."""
    result.checks_run.append("api_whitelist")
    whitelist = _parse_api_whitelist()
    if not whitelist:
        result.issues.append(Issue(
            "warning", "api_whitelist",
            "Could not load api_whitelist.md — skipping API check",
        ))
        return

    kernel_files = _find_files(op_dir, [
        "op_kernel/**/*.cpp", "op_kernel/**/*.h",
    ])
    if not kernel_files:
        result.issues.append(Issue(
            "warning", "api_whitelist",
            "No kernel files found under op_kernel/",
        ))
        return

    op_name = op_dir.name
    for kf in kernel_files:
        content = kf.read_text(encoding="utf-8", errors="replace")
        # Only check files that use AscendC namespace
        if "AscendC" not in content and "kernel_operator.h" not in content:
            continue

        # Extract explicitly qualified AscendC:: calls
        calls = _extract_kernel_api_calls(content)

        # Also check Vec:: calls in DAG files
        stripped = _strip_comments(content)
        vec_calls = set(re.findall(r'\bVec::(\w+)', stripped))
        calls |= vec_calls

        # Filter to suspect calls: not in whitelist, not infrastructure, not op-specific
        suspect = set()
        for c in calls:
            if c in _ASCENDC_INFRA:
                continue
            if c in whitelist:
                continue
            # Skip operator-specific class/struct names (contain the op name)
            if op_name.lower() in c.lower():
                continue
            suspect.add(c)
        if suspect:
            rel = str(kf.relative_to(op_dir))
            result.issues.append(Issue(
                "error", "api_whitelist",
                f"Potentially non-whitelisted APIs: {sorted(suspect)}",
                file=rel,
            ))


def check_dtype_consistency(op_dir: Path, spec_path: Optional[Path], result: LintResult):
    """Check 2: spec.json dtypes match _def.cpp and binary.json."""
    result.checks_run.append("dtype_consistency")

    # Find _def.cpp
    def_files = _find_files(op_dir, ["op_host/*_def.cpp"])
    if not def_files:
        result.issues.append(Issue(
            "warning", "dtype_consistency",
            "No _def.cpp found — skipping dtype check",
        ))
        return

    def_content = def_files[0].read_text(encoding="utf-8", errors="replace")
    def_dtypes = _extract_def_dtypes(def_content)

    # Check against spec.json if provided
    if spec_path and spec_path.exists():
        try:
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
            spec_dtypes_raw = set()
            # Look for dtypes in various spec locations
            for key in ("supported_dtypes", "dtypes", "input_dtypes"):
                val = spec.get(key)
                if isinstance(val, list):
                    for item in val:
                        if isinstance(item, str):
                            spec_dtypes_raw.add(item.lower())
                        elif isinstance(item, dict):
                            for v in item.values():
                                if isinstance(v, str):
                                    spec_dtypes_raw.add(v.lower())
                                elif isinstance(v, list):
                                    spec_dtypes_raw.update(s.lower() for s in v if isinstance(s, str))

            if spec_dtypes_raw:
                spec_ge_dtypes = set()
                for dt in spec_dtypes_raw:
                    mapped = DTYPE_MAP.get(dt)
                    if mapped:
                        spec_ge_dtypes.add(mapped)

                if spec_ge_dtypes:
                    missing_in_def = spec_ge_dtypes - def_dtypes
                    if missing_in_def:
                        result.issues.append(Issue(
                            "error", "dtype_consistency",
                            f"spec.json declares dtypes not in _def.cpp: {sorted(missing_in_def)}",
                            file=str(def_files[0].relative_to(op_dir)),
                        ))
        except (json.JSONDecodeError, KeyError):
            pass  # spec parse failure is not a lint error

    # Check binary.json dtypes against _def.cpp
    binary_files = _find_files(op_dir, ["op_host/config/**/*_binary.json"])
    for bf in binary_files:
        try:
            binary = json.loads(bf.read_text(encoding="utf-8"))
            binary_dtypes = set()
            for entry in binary.get("op_list", []):
                for io_list in (entry.get("inputs", []), entry.get("outputs", [])):
                    for io in io_list:
                        dt = io.get("dtype", "")
                        mapped = BINARY_DTYPE_MAP.get(dt)
                        if mapped:
                            binary_dtypes.add(mapped)
            extra_in_binary = binary_dtypes - def_dtypes
            if extra_in_binary:
                rel = str(bf.relative_to(op_dir))
                result.issues.append(Issue(
                    "error", "dtype_consistency",
                    f"binary.json has dtypes not in _def.cpp: {sorted(extra_in_binary)}",
                    file=rel,
                ))
        except (json.JSONDecodeError, KeyError):
            pass


def check_soc_consistency(op_dir: Path, result: LintResult):
    """Check 3: _def.cpp AddConfig SoC matches CMakeLists SUPPORT_COMPUTE_UNIT."""
    result.checks_run.append("soc_consistency")

    def_files = _find_files(op_dir, ["op_host/*_def.cpp"])
    cmake_files = _find_files(op_dir, ["CMakeLists.txt"])

    if not def_files or not cmake_files:
        result.issues.append(Issue(
            "warning", "soc_consistency",
            "Missing _def.cpp or CMakeLists.txt — skipping SoC check",
        ))
        return

    def_content = def_files[0].read_text(encoding="utf-8", errors="replace")
    cmake_content = cmake_files[0].read_text(encoding="utf-8", errors="replace")

    def_socs = _extract_def_socs(def_content)
    cmake_socs = _extract_cmake_socs(cmake_content)

    if not def_socs and not cmake_socs:
        return  # Both empty, nothing to check

    in_def_not_cmake = def_socs - cmake_socs
    in_cmake_not_def = cmake_socs - def_socs

    if in_def_not_cmake:
        result.issues.append(Issue(
            "error", "soc_consistency",
            f"SoC in _def.cpp AddConfig but not in CMakeLists SUPPORT_COMPUTE_UNIT: {sorted(in_def_not_cmake)}",
            file=str(def_files[0].relative_to(op_dir)),
        ))
    if in_cmake_not_def:
        result.issues.append(Issue(
            "error", "soc_consistency",
            f"SoC in CMakeLists SUPPORT_COMPUTE_UNIT but not in _def.cpp AddConfig: {sorted(in_cmake_not_def)}",
            file="CMakeLists.txt",
        ))


def check_tiling_key_consistency(op_dir: Path, result: LintResult):
    """Check 4: Tiling key values match simplified_key.ini."""
    result.checks_run.append("tiling_key_consistency")

    # Collect tiling keys from source
    tiling_files = _find_files(op_dir, [
        "op_host/**/*_tiling*.cpp", "op_host/**/*_tiling*.h",
    ])
    kernel_files = _find_files(op_dir, [
        "op_kernel/**/*.cpp", "op_kernel/**/*.h",
    ])

    source_keys = set()
    for tf in tiling_files:
        content = tf.read_text(encoding="utf-8", errors="replace")
        source_keys |= _extract_tiling_keys(content)
    for kf in kernel_files:
        content = kf.read_text(encoding="utf-8", errors="replace")
        source_keys |= _extract_kernel_tiling_keys(content)

    if not source_keys:
        return  # No tiling keys found — nothing to check

    # Collect keys from simplified_key.ini
    ini_files = _find_files(op_dir, ["op_host/config/**/*_simplified_key.ini"])
    ini_keys = set()
    for ini_f in ini_files:
        content = ini_f.read_text(encoding="utf-8", errors="replace")
        ini_keys |= _parse_simplified_key_ini(content)

    if not ini_files:
        return  # No ini files — can't cross-check

    # simplified_key.ini typically has "default=0" which means mode, not actual tiling keys
    # The check here is informational: if ini declares specific key values, they should
    # exist in code. But since ini usually just has mode=0, this is often a no-op.
    # We still report if there's a clear mismatch in multi-key scenarios.
    if ini_keys and source_keys and len(ini_keys) > 1:
        missing = source_keys - ini_keys
        if missing:
            result.issues.append(Issue(
                "warning", "tiling_key_consistency",
                f"Tiling keys in source not in simplified_key.ini: {sorted(missing)}",
            ))


def check_namespace(op_dir: Path, result: LintResult):
    """Check 5: Kernel .cpp/.h files use AscendC or optiling namespaces."""
    result.checks_run.append("namespace")

    kernel_files = _find_files(op_dir, [
        "op_kernel/**/*.cpp", "op_kernel/**/*.h",
    ])
    host_files = _find_files(op_dir, [
        "op_host/**/*.cpp", "op_host/**/*.h",
    ])

    # Kernel files should reference AscendC namespace
    for kf in kernel_files:
        content = kf.read_text(encoding="utf-8", errors="replace")
        # Skip pure struct/header files that don't contain compute logic
        if "kernel_operator.h" not in content and "AscendC" not in content and "dag.h" not in content:
            # Check if it's a tiling data struct or similar — those don't need AscendC
            if "_struct.h" in kf.name or "_tiling_data.h" in kf.name or "_tiling_key.h" in kf.name:
                continue
            rel = str(kf.relative_to(op_dir))
            result.issues.append(Issue(
                "warning", "namespace",
                f"Kernel file does not reference AscendC namespace",
                file=rel,
            ))

    # Host tiling files should use optiling or ops namespace
    for hf in host_files:
        if "_tiling" not in hf.name:
            continue
        content = hf.read_text(encoding="utf-8", errors="replace")
        if "namespace optiling" not in content and "namespace ops" not in content:
            rel = str(hf.relative_to(op_dir))
            result.issues.append(Issue(
                "warning", "namespace",
                f"Host tiling file does not use optiling or ops namespace",
                file=rel,
            ))


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------

def lint_operator(op_dir: str, spec_path: Optional[str] = None) -> LintResult:
    """Run all lint checks on an operator directory."""
    op_dir_p = Path(op_dir).resolve()
    op_name = op_dir_p.name
    result = LintResult(op_name=op_name, op_dir=str(op_dir_p))

    if not op_dir_p.is_dir():
        result.issues.append(Issue("error", "structure", f"Directory does not exist: {op_dir}"))
        return result

    spec_p = Path(spec_path).resolve() if spec_path else None

    check_api_whitelist(op_dir_p, result)
    check_dtype_consistency(op_dir_p, spec_p, result)
    check_soc_consistency(op_dir_p, result)
    check_tiling_key_consistency(op_dir_p, result)
    check_namespace(op_dir_p, result)

    return result


def main():
    parser = argparse.ArgumentParser(description="Lint an Ascend C operator directory")
    parser.add_argument("op_dir", help="Path to operator directory")
    parser.add_argument("--spec", help="Path to spec.json for dtype cross-check")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument(
        "--severity", choices=["error", "warning"],
        help="Filter to minimum severity level",
    )
    args = parser.parse_args()

    result = lint_operator(args.op_dir, args.spec)

    # Filter by severity if requested
    if args.severity == "error":
        result.issues = [i for i in result.issues if i.severity == "error"]

    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(f"Lint: {result.op_name} ({result.op_dir})")
        print(f"Checks: {', '.join(result.checks_run)}")
        print(f"Result: {'CLEAN' if result.clean else 'ISSUES FOUND'}")
        print(f"  Errors:   {len(result.errors)}")
        print(f"  Warnings: {len(result.warnings)}")
        if result.issues:
            print()
            for issue in result.issues:
                prefix = "ERROR" if issue.severity == "error" else "WARN "
                loc = f" [{issue.file}]" if issue.file else ""
                print(f"  [{prefix}] {issue.check}{loc}: {issue.message}")

    sys.exit(0 if result.clean else 1)


if __name__ == "__main__":
    main()
