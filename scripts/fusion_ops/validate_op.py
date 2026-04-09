#!/usr/bin/env python3
"""Validate the structure of a generated operator directory — v2.

Platform-aware, repo-aware validation with cross-file consistency checks.
Supports --auto-fix to automatically repair deterministic errors before validation.

Usage:
    python scripts/validate_op.py /path/to/op_directory
    python scripts/validate_op.py /path/to/op_directory --json
    python scripts/validate_op.py /path/to/op_directory --severity error
    python scripts/validate_op.py /path/to/op_directory --auto-fix
    python scripts/validate_op.py /path/to/op_directory --auto-fix --json
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Issue:
    severity: str  # "error" | "warning" | "info"
    check: str     # short check id
    message: str
    file: Optional[str] = None

    def to_dict(self):
        d = {"severity": self.severity, "check": self.check, "message": self.message}
        if self.file:
            d["file"] = self.file
        return d


@dataclass
class ValidationResult:
    op_name: str
    op_dir: str
    repo: Optional[str] = None
    platforms: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    files_found: list = field(default_factory=list)

    @property
    def errors(self):
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self):
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def infos(self):
        return [i for i in self.issues if i.severity == "info"]

    @property
    def valid(self):
        return len(self.errors) == 0

    def to_dict(self):
        return {
            "op_name": self.op_name,
            "op_dir": self.op_dir,
            "repo": self.repo,
            "platforms": self.platforms,
            "valid": self.valid,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "info_count": len(self.infos),
            "files_found": self.files_found,
            "issues": [i.to_dict() for i in self.issues],
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _read(path: str) -> Optional[str]:
    """Read file content, return None if not found."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except (OSError, IOError):
        return None


def _detect_repo(op_dir: str) -> Optional[str]:
    """Detect which repo an operator belongs to from its path."""
    p = os.path.abspath(op_dir)
    for repo in ("ops-math", "ops-nn", "ops-cv", "ops-transformer"):
        if f"/{repo}/" in p or p.endswith(f"/{repo}"):
            return repo
    # For test-output dirs: ascendc-agent/test-output/<repo>/...
    m = re.search(r"test-output/(ops-(?:math|nn|cv|transformer))/", p)
    if m:
        return m.group(1)
    return None


def _detect_platforms(def_content: str) -> list:
    """Extract target SoCs from AddConfig calls in _def.cpp."""
    platforms = []
    for m in re.finditer(r'AddConfig\("(\w+)"', def_content):
        soc = m.group(1)
        if soc not in platforms:
            platforms.append(soc)
    return platforms


def _platform_category(soc: str) -> str:
    """Map SoC name to paradigm category."""
    regbase_socs = {"ascend950", "mc62cm12a"}
    if soc in regbase_socs:
        return "regbase"
    return "membase"


def _extract_class_name_from_op_add(content: str) -> Optional[str]:
    """Extract class name from OP_ADD(ClassName)."""
    m = re.search(r"OP_ADD\((\w+)\)", content)
    return m.group(1) if m else None


def _extract_impl_op_names(content: str) -> list:
    """Extract op names from IMPL_OP(Name) or IMPL_OP_OPTILING(Name)."""
    names = []
    for m in re.finditer(r"IMPL_OP(?:_OPTILING)?\((\w+)\)", content):
        name = m.group(1)
        if name not in names:
            names.append(name)
    return names


def _extract_tiling_keys(content: str) -> list:
    """Extract TILING_KEY_IS(value) constants from kernel code."""
    keys = []
    for m in re.finditer(r"TILING_KEY_IS\((\w+)\)", content):
        keys.append(m.group(1))
    return keys


def _extract_tiling_key_defs(content: str) -> dict:
    """Extract constexpr tiling key definitions: name -> value."""
    result = {}
    for m in re.finditer(
        r"constexpr\s+uint64_t\s+(\w+)\s*=\s*(\d+)", content
    ):
        result[m.group(1)] = m.group(2)
    return result


def _extract_tiling_data_class(content: str) -> Optional[str]:
    """Extract TilingData class name from BEGIN_TILING_DATA_DEF or struct."""
    m = re.search(r"BEGIN_TILING_DATA_DEF\((\w+)\)", content)
    if m:
        return m.group(1)
    # fallback: struct XxxTilingData
    m = re.search(r"struct\s+(\w+TilingData)", content)
    if m:
        return m.group(1)
    return None


def _extract_get_tiling_data_types(content: str) -> list:
    """Extract types used in GET_TILING_DATA* macros.

    GET_TILING_DATA(varName, tilingSrc)          — first arg is variable, skip
    GET_TILING_DATA_WITH_STRUCT(Type, var, src)  — first arg is type
    GET_TILING_DATA_PTR_WITH_STRUCT(Type, var, src)  — first arg is type
    """
    types = []
    # Only extract from _WITH_STRUCT variants where first arg is the type
    for m in re.finditer(
        r"GET_TILING_DATA_(?:PTR_)?WITH_STRUCT\((\w+)", content
    ):
        t = m.group(1)
        if t not in types:
            types.append(t)
    return types


def _camel_to_snake(name: str) -> str:
    """Convert CamelCase to snake_case.

    Examples:
        L2Loss -> l2_loss
        L1LossGrad -> l1_loss_grad
        ReluGradV2 -> relu_grad_v2
        SiluMul -> silu_mul
        AbsGrad -> abs_grad
    """
    # Insert _ before uppercase letters that follow a lowercase letter or digit
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', name)
    # Insert _ before uppercase letters that are followed by lowercase (handles "V2" -> "_v2")
    s = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1_\2', s)
    return s.lower()


def _count_dtype_entries(content: str, field_name: str) -> Optional[int]:
    """Count number of DT_ entries in a DataType({...}) call for a given input/output."""
    # Find the field definition chain: .<field_name>("xxx").DataType({...})
    pattern = re.compile(
        rf'\.(?:Input|Output)\("{re.escape(field_name)}"\).*?\.DataType\(\{{([^}}]+)\}}\)',
        re.DOTALL,
    )
    m = pattern.search(content)
    if m:
        dt_str = m.group(1)
        return len(re.findall(r"DT_\w+", dt_str))
    return None


# ---------------------------------------------------------------------------
# Platform-specific file checks
# ---------------------------------------------------------------------------

def _check_regbase_files(op_dir: str, op_name: str, result: ValidationResult):
    """Check files expected for regbase (ascend950) paradigm."""
    # Required for regbase: _apt.cpp kernel entry
    apt = os.path.join(op_dir, "op_kernel", f"{op_name}_apt.cpp")
    if not os.path.isfile(apt):
        # Also check without _apt suffix
        alt = os.path.join(op_dir, "op_kernel", "arch35", f"{op_name}_apt.cpp")
        if not os.path.isfile(alt):
            result.issues.append(Issue(
                "error", "regbase_missing_apt",
                f"Missing kernel entry point: op_kernel/{op_name}_apt.cpp",
                f"op_kernel/{op_name}_apt.cpp",
            ))
        else:
            result.files_found.append(f"op_kernel/arch35/{op_name}_apt.cpp")
    else:
        result.files_found.append(f"op_kernel/{op_name}_apt.cpp")

    # arch35 directory should exist
    arch35 = os.path.join(op_dir, "op_kernel", "arch35")
    op_host_arch35 = os.path.join(op_dir, "op_host", "arch35")
    if not os.path.isdir(arch35) and not os.path.isdir(op_host_arch35):
        result.issues.append(Issue(
            "warning", "regbase_missing_arch35",
            "No arch35/ directory found in op_kernel/ or op_host/",
        ))

    # _struct.h (tiling data structure) — may also be _tiling_struct.h or in arch35/
    struct_candidates = [
        (f"op_kernel/{op_name}_struct.h", os.path.join(op_dir, "op_kernel", f"{op_name}_struct.h")),
        (f"op_kernel/arch35/{op_name}_struct.h", os.path.join(op_dir, "op_kernel", "arch35", f"{op_name}_struct.h")),
        (f"op_kernel/{op_name}_tiling_struct.h", os.path.join(op_dir, "op_kernel", f"{op_name}_tiling_struct.h")),
        (f"op_kernel/arch35/{op_name}_tiling_struct.h", os.path.join(op_dir, "op_kernel", "arch35", f"{op_name}_tiling_struct.h")),
    ]
    found_struct = False
    for rel_path, abs_path in struct_candidates:
        if os.path.isfile(abs_path):
            result.files_found.append(rel_path)
            found_struct = True
            break
    if not found_struct:
        result.issues.append(Issue(
            "info", "regbase_no_struct",
            f"No tiling data struct file found (may use framework-provided tiling)",
        ))

    # Kernel implementation: _regbase.h or _dag.h (DAG computation graph)
    regbase_h = os.path.join(op_dir, "op_kernel", "arch35", f"{op_name}_regbase.h")
    dag_h = os.path.join(op_dir, "op_kernel", "arch35", f"{op_name}_dag.h")
    if os.path.isfile(regbase_h):
        result.files_found.append(f"op_kernel/arch35/{op_name}_regbase.h")
    elif os.path.isfile(dag_h):
        result.files_found.append(f"op_kernel/arch35/{op_name}_dag.h")
    else:
        result.issues.append(Issue(
            "warning", "regbase_missing_kernel_impl",
            f"Missing regbase kernel impl: op_kernel/arch35/{op_name}_regbase.h or _dag.h",
        ))


def _check_membase_files(op_dir: str, op_name: str, result: ValidationResult):
    """Check files expected for membase (ascend910b) paradigm."""
    # Kernel .cpp entry
    kernel_cpp = os.path.join(op_dir, "op_kernel", f"{op_name}.cpp")
    if not os.path.isfile(kernel_cpp):
        result.issues.append(Issue(
            "error", "membase_missing_kernel_entry",
            f"Missing kernel entry: op_kernel/{op_name}.cpp",
            f"op_kernel/{op_name}.cpp",
        ))
    else:
        result.files_found.append(f"op_kernel/{op_name}.cpp")

    # Kernel .h implementation
    kernel_h = os.path.join(op_dir, "op_kernel", f"{op_name}.h")
    if not os.path.isfile(kernel_h):
        result.issues.append(Issue(
            "warning", "membase_missing_kernel_header",
            f"Missing kernel header: op_kernel/{op_name}.h",
            f"op_kernel/{op_name}.h",
        ))
    else:
        result.files_found.append(f"op_kernel/{op_name}.h")

    # Tiling in op_host (not in arch35 subdirectory)
    tiling_cpp = os.path.join(op_dir, "op_host", f"{op_name}_tiling.cpp")
    if os.path.isfile(tiling_cpp):
        result.files_found.append(f"op_host/{op_name}_tiling.cpp")
    else:
        result.issues.append(Issue(
            "info", "membase_no_tiling",
            f"No tiling file found at op_host/{op_name}_tiling.cpp",
        ))


# ---------------------------------------------------------------------------
# Kernel code pattern checks
# ---------------------------------------------------------------------------

# Mapping of forbidden C single-precision math functions to their replacements
FORBIDDEN_MATH_FUNCS = {
    "sqrtf": "sqrt", "fabsf": "fabs", "expf": "exp",
    "logf": "log", "log2f": "log2", "powf": "pow",
    "sinf": "sin", "cosf": "cos", "ceilf": "ceil",
    "floorf": "floor", "roundf": "round",
}

_FORBIDDEN_MATH_PATTERN = re.compile(
    r'\b(' + '|'.join(FORBIDDEN_MATH_FUNCS.keys()) + r')\s*\('
)


def _check_forbidden_math_functions(op_dir: str, result: ValidationResult):
    """Check kernel code for C single-precision math functions (sqrtf, fabsf, etc.).

    These cause silent precision loss or compilation errors on Ascend.
    The correct pattern is to use the unprefixed version (sqrt, fabs, etc.)
    which the Ascend toolchain maps to the appropriate hardware instructions.
    """
    kernel_dir = os.path.join(op_dir, "op_kernel")
    if not os.path.isdir(kernel_dir):
        return

    for root, _dirs, files in os.walk(kernel_dir):
        for fname in files:
            if not fname.endswith(('.cpp', '.h', '.cc')):
                continue
            fpath = os.path.join(root, fname)
            content = _read(fpath)
            if not content:
                continue
            rel_path = os.path.relpath(fpath, op_dir)
            for m in _FORBIDDEN_MATH_PATTERN.finditer(content):
                func = m.group(1)
                replacement = FORBIDDEN_MATH_FUNCS[func]
                # Compute line number
                line_no = content[:m.start()].count('\n') + 1
                result.issues.append(Issue(
                    "error", "forbidden_math_function",
                    f"{rel_path}:{line_no}: use of '{func}()' — "
                    f"C single-precision math function not supported on Ascend. "
                    f"Replace with '{replacement}()'. Use --auto-fix to repair.",
                    rel_path,
                ))


def _extract_set_tiling_keys(content: str) -> set:
    """Extract SetTilingKey(N) values from tiling host code."""
    keys = set()
    for m in re.finditer(r'SetTilingKey\s*\(\s*(\d+)\s*\)', content):
        keys.add(m.group(1))
    return keys


def _check_tiling_key_cross_consistency(
    op_dir: str,
    op_name: str,
    result: ValidationResult,
):
    """Cross-check SetTilingKey(N) in op_host/ vs TILING_KEY_IS(N) in op_kernel/.

    Detects:
    - Keys set in tiling but not handled in kernel (ERROR)
    - Keys handled in kernel but not set in tiling (WARNING)
    """
    host_dir = os.path.join(op_dir, "op_host")
    kernel_dir = os.path.join(op_dir, "op_kernel")
    if not os.path.isdir(host_dir) or not os.path.isdir(kernel_dir):
        return

    # Collect SetTilingKey values from op_host/
    set_keys = set()
    for root, _dirs, files in os.walk(host_dir):
        for fname in files:
            if fname.endswith(('.cpp', '.h')):
                content = _read(os.path.join(root, fname))
                if content:
                    set_keys.update(_extract_set_tiling_keys(content))

    # Collect TILING_KEY_IS values from op_kernel/
    is_keys = set()
    for root, _dirs, files in os.walk(kernel_dir):
        for fname in files:
            if fname.endswith(('.cpp', '.h')):
                content = _read(os.path.join(root, fname))
                if content:
                    for m in re.finditer(r'TILING_KEY_IS\s*\(\s*(\d+)\s*\)', content):
                        is_keys.add(m.group(1))

    # Skip if neither side uses tiling keys (many simple ops don't)
    if not set_keys and not is_keys:
        return

    # Keys set in host but not handled in kernel
    unhandled = set_keys - is_keys
    if unhandled:
        result.issues.append(Issue(
            "error", "tiling_key_unhandled",
            f"SetTilingKey values {sorted(unhandled)} set in op_host/ "
            f"but no matching TILING_KEY_IS() in op_kernel/. "
            f"Kernel will not dispatch these tiling branches.",
        ))

    # Keys handled in kernel but not set in host
    unset = is_keys - set_keys
    if unset:
        result.issues.append(Issue(
            "warning", "tiling_key_unset",
            f"TILING_KEY_IS values {sorted(unset)} used in op_kernel/ "
            f"but no matching SetTilingKey() in op_host/. "
            f"These kernel branches will never be reached.",
        ))


def _check_regbase_platform_util(
    op_dir: str,
    op_name: str,
    has_regbase: bool,
    result: ValidationResult,
):
    """Check that arch35 code using platform utility functions includes platform_util.h.

    Only triggers when:
    1. Platform includes regbase (ascend950)
    2. op_kernel/arch35/ directory exists
    3. A file uses GetVRegSize or GetUbBlockSize
    4. Neither that file nor any of its local includes contain platform_util.h
    """
    if not has_regbase:
        return

    arch35_dir = os.path.join(op_dir, "op_kernel", "arch35")
    if not os.path.isdir(arch35_dir):
        return

    platform_funcs_pattern = re.compile(
        r'\b(GetVRegSize|GetUbBlockSize)\s*\('
    )
    include_pattern = re.compile(
        r'#include\s*[\"<](?:.*[/\\])?platform_util\.h[\">]'
    )
    local_include_pattern = re.compile(
        r'#include\s*"([^"]+)"'
    )

    # Build a set of all files in op_kernel/ that include platform_util.h
    # (directly), so we can check transitive includes one level deep.
    kernel_dir = os.path.join(op_dir, "op_kernel")
    files_with_platform_util = set()
    for root, _dirs, files in os.walk(kernel_dir):
        for fname in files:
            if fname.endswith(('.cpp', '.h', '.cc')):
                fpath = os.path.join(root, fname)
                content = _read(fpath)
                if content and include_pattern.search(content):
                    files_with_platform_util.add(fname)

    for root, _dirs, files in os.walk(arch35_dir):
        for fname in files:
            if not fname.endswith(('.cpp', '.h', '.cc')):
                continue
            fpath = os.path.join(root, fname)
            content = _read(fpath)
            if not content:
                continue
            if not platform_funcs_pattern.search(content):
                continue
            # Direct include?
            if include_pattern.search(content):
                continue
            # Transitive: check if any locally-included file has platform_util.h
            has_transitive = False
            for m in local_include_pattern.finditer(content):
                inc_name = os.path.basename(m.group(1))
                if inc_name in files_with_platform_util:
                    has_transitive = True
                    break
            if has_transitive:
                continue
            rel_path = os.path.relpath(fpath, op_dir)
            result.issues.append(Issue(
                "error", "regbase_missing_platform_util",
                f"{rel_path}: uses GetVRegSize/GetUbBlockSize but does not "
                f"include platform_util.h. Add: #include \"platform_util.h\"",
                rel_path,
            ))


# ---------------------------------------------------------------------------
# Core validation
# ---------------------------------------------------------------------------

def validate_operator(op_dir: str) -> ValidationResult:
    """Validate an operator directory with platform/repo awareness and cross-file checks."""
    op_dir = os.path.abspath(op_dir)
    op_name = os.path.basename(op_dir.rstrip("/"))

    result = ValidationResult(op_name=op_name, op_dir=op_dir)

    # ---- Directory existence ----
    if not os.path.isdir(op_dir):
        result.issues.append(Issue("error", "dir_missing", f"Directory does not exist: {op_dir}"))
        return result

    # ---- Detect repo ----
    result.repo = _detect_repo(op_dir)

    # ---- Find _def.cpp ----
    def_path = os.path.join(op_dir, "op_host", f"{op_name}_def.cpp")
    def_content = _read(def_path)
    if def_content is None:
        result.issues.append(Issue(
            "error", "missing_def",
            f"Missing operator definition: op_host/{op_name}_def.cpp",
            f"op_host/{op_name}_def.cpp",
        ))
        # Can't do much more without _def.cpp — check for alternative naming
        # Some ops use different naming (e.g., compound names)
        return result
    result.files_found.append(f"op_host/{op_name}_def.cpp")

    # ---- Validate _def.cpp content ----
    if not def_content.strip():
        result.issues.append(Issue("error", "empty_def", f"{op_name}_def.cpp is empty"))
        return result

    class_name = _extract_class_name_from_op_add(def_content)
    if not class_name:
        result.issues.append(Issue(
            "error", "missing_op_add",
            f"{op_name}_def.cpp: Missing OP_ADD() registration",
            f"op_host/{op_name}_def.cpp",
        ))

    if "OpDef" not in def_content:
        result.issues.append(Issue(
            "error", "missing_opdef",
            f"{op_name}_def.cpp: Missing OpDef class definition",
            f"op_host/{op_name}_def.cpp",
        ))

    if 'Input(' not in def_content and 'Output(' not in def_content:
        result.issues.append(Issue(
            "warning", "no_io",
            f"{op_name}_def.cpp: No Input() or Output() definitions found",
            f"op_host/{op_name}_def.cpp",
        ))

    # ---- Detect platforms ----
    result.platforms = _detect_platforms(def_content)
    if not result.platforms:
        result.issues.append(Issue(
            "error", "no_platform",
            f"{op_name}_def.cpp: No AddConfig() found — no target platform declared",
            f"op_host/{op_name}_def.cpp",
        ))

    # ---- Platform-specific file checks ----
    has_regbase = any(_platform_category(s) == "regbase" for s in result.platforms)
    has_membase = any(_platform_category(s) == "membase" for s in result.platforms)

    if has_regbase:
        _check_regbase_files(op_dir, op_name, result)
    if has_membase:
        _check_membase_files(op_dir, op_name, result)
    if not has_regbase and not has_membase and result.platforms:
        # Unknown platform — check for any kernel file
        result.issues.append(Issue(
            "info", "unknown_platform",
            f"Platform(s) {result.platforms} not classified as regbase/membase",
        ))

    # ---- Infershape ----
    infershape = os.path.join(op_dir, "op_host", f"{op_name}_infershape.cpp")
    if os.path.isfile(infershape):
        result.files_found.append(f"op_host/{op_name}_infershape.cpp")
    else:
        result.issues.append(Issue(
            "info", "no_infershape",
            f"No infershape file: op_host/{op_name}_infershape.cpp",
        ))

    # ---- CMakeLists.txt ----
    _check_cmake(op_dir, op_name, result)

    # ---- Cross-file consistency ----
    _check_cross_file_consistency(op_dir, op_name, class_name, def_content, result)

    # ---- Config directory ----
    _check_config_directory(op_dir, result.platforms, class_name, result, def_content)

    # ---- Naming consistency: op_name vs CamelCase class name ----
    # When ACLNNTYPE is "aclnn", the build system derives the aclnn filename from
    # _def.cpp (op_name), but the CANN opbuild tool derives it from the CamelCase
    # class name. If CamelCase→snake_case != op_name, aclnn file won't be found.
    if class_name:
        expected_snake = _camel_to_snake(class_name)
        if expected_snake != op_name:
            # Check if ACLNNTYPE is "aclnn" (auto-generate mode)
            cmake_uses_aclnn = False
            for cmake_path in [
                os.path.join(op_dir, "CMakeLists.txt"),
                os.path.join(op_dir, "op_host", "CMakeLists.txt"),
            ]:
                cmake_text = _read(cmake_path)
                if cmake_text and "aclnn" in cmake_text and "aclnn_exclude" not in cmake_text:
                    cmake_uses_aclnn = True
                    break

            if cmake_uses_aclnn:
                result.issues.append(Issue(
                    "error", "aclnn_naming_mismatch",
                    f"Operator name '{op_name}' does not match CamelCase class '{class_name}' "
                    f"→ snake_case '{expected_snake}'. With ACLNNTYPE=aclnn, the build system "
                    f"expects 'aclnn_{op_name}.cpp' but opbuild generates 'aclnn_{expected_snake}.cpp'. "
                    f"Fix: rename directory/files to '{expected_snake}', or use ACLNNTYPE=aclnn_exclude.",
                    f"op_host/{op_name}_def.cpp",
                ))
            else:
                result.issues.append(Issue(
                    "warning", "naming_inconsistency",
                    f"Operator name '{op_name}' does not match CamelCase class '{class_name}' "
                    f"→ snake_case '{expected_snake}'. This may cause issues if ACLNNTYPE is changed to aclnn.",
                    f"op_host/{op_name}_def.cpp",
                ))

    # ---- DAG-specific checks (only relevant when _dag.h exists) ----
    _check_dag_elewise_sch(op_dir, op_name, result)
    _check_dag_struct_wrong_include(op_dir, op_name, result)

    # ---- Regbase no-DAG-residue check ----
    _check_regbase_no_dag_residue(op_dir, op_name, result)

    # ---- Kernel code pattern checks ----
    _check_forbidden_math_functions(op_dir, result)
    _check_regbase_platform_util(op_dir, op_name, has_regbase, result)

    # ---- Example ----
    example = os.path.join(op_dir, "examples", f"test_aclnn_{op_name}.cpp")
    if os.path.isfile(example):
        result.files_found.append(f"examples/test_aclnn_{op_name}.cpp")
    else:
        result.issues.append(Issue(
            "info", "no_example",
            f"No example file: examples/test_aclnn_{op_name}.cpp",
        ))

    # ---- README ----
    readme = os.path.join(op_dir, "README.md")
    if os.path.isfile(readme):
        result.files_found.append("README.md")

    return result


def _check_cmake(op_dir: str, op_name: str, result: ValidationResult):
    """Validate CMakeLists.txt structure based on repo type."""
    repo = result.repo

    # Check for CMakeLists.txt at operator root
    root_cmake = os.path.join(op_dir, "CMakeLists.txt")
    root_cmake_content = _read(root_cmake)

    # Check for CMakeLists.txt at op_host level
    host_cmake = os.path.join(op_dir, "op_host", "CMakeLists.txt")
    host_cmake_content = _read(host_cmake)

    if root_cmake_content is not None:
        result.files_found.append("CMakeLists.txt")
    if host_cmake_content is not None:
        result.files_found.append("op_host/CMakeLists.txt")

    if root_cmake_content is None and host_cmake_content is None:
        result.issues.append(Issue(
            "error", "no_cmake",
            "No CMakeLists.txt found at operator root or op_host/",
        ))
        return

    # Check for empty/comment-only op_host/CMakeLists.txt placeholder.
    # If op_host/CMakeLists.txt exists but has no add_modules_sources call,
    # the build system's add_op_subdirectory macro will skip the root CMakeLists.txt
    # (because it checks `if(NOT EXISTS op_host/CMakeLists.txt)`) and the operator
    # never gets registered, causing "X is not exists" errors from dependency_parser.
    if host_cmake_content is not None:
        stripped = re.sub(r'#.*', '', host_cmake_content).strip()
        if not stripped or (
            "add_modules_sources" not in host_cmake_content
            and "add_all_modules_sources" not in host_cmake_content
        ):
            # Only flag as error if root CMakeLists.txt doesn't handle registration
            # (dual-platform ops may use add_all_modules_sources in root CMakeLists.txt)
            if root_cmake_content and "add_all_modules_sources" not in root_cmake_content and "add_modules_sources" in root_cmake_content:
                result.issues.append(Issue(
                    "error", "cmake_empty_op_host",
                    "op_host/CMakeLists.txt exists but contains no add_modules_sources() call. "
                    "This blocks the root CMakeLists.txt from being processed by the build system. "
                    "Fix: either remove op_host/CMakeLists.txt or move add_modules_sources() into it.",
                    "op_host/CMakeLists.txt",
                ))

    # Check both cmake files — some ops (e.g., ops-math/sub) have add_all_modules_sources
    # in root CMakeLists.txt and an empty add_modules_sources() in op_host/CMakeLists.txt.
    # Use the one that contains OPTYPE (the real build config), fallback to whichever exists.
    if root_cmake_content and "OPTYPE" in root_cmake_content:
        cmake_content = root_cmake_content
        cmake_file = "CMakeLists.txt"
    elif host_cmake_content and "OPTYPE" in host_cmake_content:
        cmake_content = host_cmake_content
        cmake_file = "op_host/CMakeLists.txt"
    else:
        cmake_content = root_cmake_content or host_cmake_content
        cmake_file = "CMakeLists.txt" if root_cmake_content else "op_host/CMakeLists.txt"

    if repo == "ops-math":
        # ops-math uses add_all_modules_sources
        if "add_all_modules_sources" not in cmake_content and "add_modules_sources" not in cmake_content:
            result.issues.append(Issue(
                "error", "cmake_missing_add_modules",
                f"{cmake_file}: Missing add_all_modules_sources or add_modules_sources call",
                cmake_file,
            ))
        if "OPTYPE" not in cmake_content:
            result.issues.append(Issue(
                "error", "cmake_missing_optype",
                f"{cmake_file}: Missing OPTYPE parameter",
                cmake_file,
            ))

    elif repo in ("ops-nn", "ops-cv", "ops-transformer"):
        # ops-nn/cv/transformer: add_modules_sources (single-platform) or
        # add_all_modules_sources (dual-platform with COMPUTE_UNIT/TILING_DIR)
        if "add_modules_sources" not in cmake_content and "add_all_modules_sources" not in cmake_content:
            result.issues.append(Issue(
                "error", "cmake_missing_add_modules",
                f"{cmake_file}: Missing add_modules_sources or add_all_modules_sources call",
                cmake_file,
            ))

        # Check for required parameters in add_modules_sources
        if "add_modules_sources" in cmake_content and "add_all_modules_sources" not in cmake_content:
            if "HOSTNAME" not in cmake_content:
                result.issues.append(Issue(
                    "error", "cmake_missing_hostname",
                    f"{cmake_file}: add_modules_sources missing HOSTNAME parameter",
                    cmake_file,
                ))
            if "OPTYPE" not in cmake_content:
                result.issues.append(Issue(
                    "error", "cmake_missing_optype",
                    f"{cmake_file}: add_modules_sources missing OPTYPE parameter",
                    cmake_file,
                ))

    # Check COMPUTE_UNIT consistency with platforms
    cu_match = re.search(r'SUPPORT_COMPUTE_UNIT\s+"([^"]+)"', cmake_content)
    if cu_match:
        cu_soc = cu_match.group(1)
        if result.platforms and cu_soc not in result.platforms:
            result.issues.append(Issue(
                "warning", "cmake_soc_mismatch",
                f"{cmake_file}: SUPPORT_COMPUTE_UNIT={cu_soc} not in _def.cpp platforms {result.platforms}",
                cmake_file,
            ))

    # Check TILING_DIR list length matches COMPUTE_UNIT
    compute_units = re.findall(r'"(ascend\w+)"', cmake_content)
    tiling_dir_match = re.search(r'set\(SUPPORT_TILING_DIR\s+(.*?)\)', cmake_content)
    if tiling_dir_match:
        tiling_dirs = re.findall(r'"(\w+)"', tiling_dir_match.group(1))
        if len(tiling_dirs) != len(compute_units) and len(compute_units) > 0:
            result.issues.append(Issue(
                "error", "cmake_tiling_dir_length_mismatch",
                f"{cmake_file}: COMPUTE_UNIT has {len(compute_units)} entries but "
                f"TILING_DIR has {len(tiling_dirs)} entries — must be equal",
                cmake_file,
            ))

    # Check ACLNNTYPE
    if "aclnn_exclude" in cmake_content:
        result.issues.append(Issue(
            "info", "aclnn_excluded",
            f"{cmake_file}: ACLNNTYPE=aclnn_exclude — aclnn interface will not be auto-generated",
            cmake_file,
        ))


def _check_cross_file_consistency(
    op_dir: str,
    op_name: str,
    class_name: Optional[str],
    def_content: str,
    result: ValidationResult,
):
    """Cross-file consistency checks between host and kernel code."""
    if not class_name:
        return

    # ---- Check 1: OP_ADD class == IMPL_OP registration name ----
    # Search tiling and infershape files for IMPL_OP
    impl_op_names = set()
    for subdir in ("op_host",):
        for root, _, files in os.walk(os.path.join(op_dir, subdir)):
            for f in files:
                if f.endswith((".cpp", ".h")) and not f.endswith("_def.cpp"):
                    content = _read(os.path.join(root, f))
                    if content:
                        names = _extract_impl_op_names(content)
                        impl_op_names.update(names)

    if impl_op_names and class_name not in impl_op_names:
        result.issues.append(Issue(
            "error", "class_name_mismatch",
            f"OP_ADD({class_name}) but IMPL_OP uses {impl_op_names}. "
            "Class name must match across _def.cpp and _tiling.cpp/_infershape.cpp.",
        ))

    # ---- Check 2: TilingData type consistency ----
    # Collect TilingData class names from host side
    host_tiling_types = set()
    for root, _, files in os.walk(os.path.join(op_dir, "op_host")):
        for f in files:
            if "tiling" in f.lower() and f.endswith((".cpp", ".h")):
                content = _read(os.path.join(root, f))
                if content:
                    td = _extract_tiling_data_class(content)
                    if td:
                        host_tiling_types.add(td)

    # Collect from struct files
    for root, _, files in os.walk(os.path.join(op_dir, "op_kernel")):
        for f in files:
            if "struct" in f.lower() and f.endswith(".h"):
                content = _read(os.path.join(root, f))
                if content:
                    td = _extract_tiling_data_class(content)
                    if td:
                        host_tiling_types.add(td)

    # Collect from kernel side (GET_TILING_DATA usage)
    kernel_tiling_types = set()
    for root, _, files in os.walk(os.path.join(op_dir, "op_kernel")):
        for f in files:
            if f.endswith((".cpp", ".h")):
                content = _read(os.path.join(root, f))
                if content:
                    types = _extract_get_tiling_data_types(content)
                    kernel_tiling_types.update(types)

    if host_tiling_types and kernel_tiling_types:
        if not host_tiling_types.intersection(kernel_tiling_types):
            # Check if kernel types are specializations (contain the host type name as prefix)
            host_names = list(host_tiling_types)
            is_specialization = any(
                any(kt.startswith(ht.replace("TilingData", "")) for ht in host_names)
                for kt in kernel_tiling_types
            )
            severity = "warning" if is_specialization else "error"
            result.issues.append(Issue(
                severity, "tiling_data_mismatch",
                f"TilingData type mismatch: host defines {host_tiling_types}, "
                f"kernel uses {kernel_tiling_types}",
            ))

    # ---- Check 3: DataType array length consistency ----
    # Check that Input and Output DataType arrays have matching lengths
    io_pattern = re.compile(
        r'this->(?:Input|Output)\("(\w+)"\).*?\.DataType\(\{([^}]+)\}\).*?\.Format\(\{([^}]+)\}\)',
        re.DOTALL,
    )
    for m in io_pattern.finditer(def_content):
        field_name = m.group(1)
        dt_count = len(re.findall(r"DT_\w+", m.group(2)))
        fmt_count = len(re.findall(r"FORMAT_\w+", m.group(3)))
        if dt_count != fmt_count:
            result.issues.append(Issue(
                "error", "dtype_format_count_mismatch",
                f"Field '{field_name}': DataType count ({dt_count}) != Format count ({fmt_count})",
                f"op_host/{op_name}_def.cpp",
            ))

    # ---- Check 4: opFile.value matches kernel file ----
    opfile_match = re.search(r'ExtendCfgInfo\("opFile\.value",\s*"(\w+)"\)', def_content)
    if opfile_match:
        opfile_name = opfile_match.group(1)
        # Check that the corresponding kernel entry file exists
        kernel_cpp = os.path.join(op_dir, "op_kernel", f"{opfile_name}.cpp")
        if not os.path.isfile(kernel_cpp):
            result.issues.append(Issue(
                "warning", "opfile_missing",
                f"opFile.value=\"{opfile_name}\" but op_kernel/{opfile_name}.cpp not found",
                f"op_kernel/{opfile_name}.cpp",
            ))

    # ---- Check 5: graph/types.h must not be included in kernel code ----
    kernel_dir = os.path.join(op_dir, "op_kernel")
    if os.path.isdir(kernel_dir):
        for root, _dirs, files in os.walk(kernel_dir):
            for fname in files:
                if fname.endswith(('.cpp', '.h', '.cc')):
                    fpath = os.path.join(root, fname)
                    try:
                        with open(fpath, 'r', encoding='utf-8', errors='ignore') as f:
                            content = f.read()
                        if re.search(r'#include\s*[\"<]graph/types\.h[\">]', content):
                            rel_path = os.path.relpath(fpath, op_dir)
                            result.issues.append(Issue(
                                "error", "kernel_host_header",
                                f"{rel_path}: includes graph/types.h which is a host-only header. "
                                "This causes 237+ ccec compilation errors (enum conflicts). "
                                "Remove this include from kernel code.",
                                rel_path,
                            ))
                    except OSError:
                        pass

    # ---- Check 6: BEGIN_TILING_DATA_DEF must not appear in kernel code ----
    if os.path.isdir(kernel_dir):
        for root, _dirs, files in os.walk(kernel_dir):
            for fname in files:
                if fname.endswith(('.cpp', '.h', '.cc')):
                    fpath = os.path.join(root, fname)
                    try:
                        with open(fpath, 'r', encoding='utf-8', errors='ignore') as f:
                            content = f.read()
                        if re.search(r'BEGIN_TILING_DATA_DEF', content):
                            rel_path = os.path.relpath(fpath, op_dir)
                            result.issues.append(Issue(
                                "error", "kernel_tiling_macro",
                                f"{rel_path}: uses BEGIN_TILING_DATA_DEF macro in kernel code. "
                                "This macro includes register/tilingdata_base.h which conflicts "
                                "with kernel_operator.h on ascend910b. Kernel-side TilingData "
                                "must use a plain C struct. Use REGISTER_TILING_DEFAULT() in "
                                "the kernel entry .cpp and a separate host-side tiling_def.h "
                                "with REGISTER_TILING_DATA_CLASS for framework registration.",
                                rel_path,
                            ))
                    except OSError:
                        pass

    # ---- Check 7: Tiling key cross-consistency ----
    _check_tiling_key_cross_consistency(op_dir, op_name, result)


# ---------------------------------------------------------------------------
# Auto-fix functions (deterministic, no AI needed)
# ---------------------------------------------------------------------------

def _coerce_attr_value(value, dtype: str):
    """Coerce a string-encoded attr value to native JSON type based on dtype.

    OPC expects native JSON types: int/float as numbers, bool as true/false,
    list_int/list_float as arrays.  Generated code sometimes writes these as
    strings (e.g. "[]", "false", "0.0").

    Returns (coerced_value, was_changed).
    """
    if not isinstance(value, str):
        return value, False

    dtype_lower = dtype.lower().replace(" ", "_") if dtype else ""

    # bool: "true"/"false" → True/False
    if dtype_lower == "bool":
        if value.lower() == "true":
            return True, True
        if value.lower() == "false":
            return False, True
        return value, False

    # int: "0" → 0
    if dtype_lower == "int":
        try:
            return int(value), True
        except ValueError:
            return value, False

    # float: "0.0" → 0.0
    if dtype_lower == "float":
        try:
            return float(value), True
        except ValueError:
            return value, False

    # list types: "[]", "[-1]", "[1.5, 2.0]" → actual arrays
    if dtype_lower.startswith("list"):
        stripped = value.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return parsed, True
            except (json.JSONDecodeError, ValueError):
                pass
        return value, False

    # string dtype: value should stay as string — no change
    return value, False


def _auto_fix_binary_json_schema(op_dir: str, op_name: str) -> list:
    """Fix binary.json attrs: wrong keys and string-encoded values.

    Fixes two classes of errors:
    1. Wrong keys: "type"/"defaultValue" → "dtype"/"value"
    2. Wrong value types: string-encoded values → native JSON types
       e.g. "[]" → [], "false" → false, "0.0" → 0.0

    OPC (CANN 9.0.0) expects native JSON types for attr values.

    Returns list of fix descriptions.
    """
    fixes = []
    config_dir = os.path.join(op_dir, "op_host", "config")
    if not os.path.isdir(config_dir):
        return fixes

    for platform in os.listdir(config_dir):
        plat_dir = os.path.join(config_dir, platform)
        if not os.path.isdir(plat_dir):
            continue
        for fname in os.listdir(plat_dir):
            if not fname.endswith("_binary.json"):
                continue
            bf_path = os.path.join(plat_dir, fname)
            try:
                with open(bf_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, OSError):
                continue

            key_fixed = False
            value_fixed = False
            for op_entry in data.get("op_list", []):
                for attr in op_entry.get("attrs", []):
                    if "type" in attr and "dtype" not in attr:
                        attr["dtype"] = attr.pop("type")
                        key_fixed = True
                    if "defaultValue" in attr and "value" not in attr:
                        attr["value"] = attr.pop("defaultValue")
                        key_fixed = True

                    # Coerce string-encoded values to native JSON types
                    dt = attr.get("dtype", "")
                    if "value" in attr:
                        coerced, changed = _coerce_attr_value(attr["value"], dt)
                        if changed:
                            attr["value"] = coerced
                            value_fixed = True

            if key_fixed or value_fixed:
                with open(bf_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=4, ensure_ascii=False)
                rel = os.path.relpath(bf_path, op_dir)
                parts = []
                if key_fixed:
                    parts.append("keys")
                if value_fixed:
                    parts.append("value types")
                fixes.append(
                    f"binary_json_wrong_schema: fixed attrs {'+'.join(parts)} in {rel}"
                )

    return fixes


def _auto_fix_binary_json_op_type(op_dir: str, op_name: str) -> list:
    """Fix binary.json op_type to match OP_ADD(ClassName) in _def.cpp.

    The build system uses op_type to locate kernel binaries. If it doesn't
    match the class name registered via OP_ADD(), compilation fails with
    "does not configed op" or kernel binary not found.

    Returns list of fix descriptions.
    """
    fixes = []
    def_path = os.path.join(op_dir, "op_host", f"{op_name}_def.cpp")
    def_content = _read(def_path)
    if not def_content:
        return fixes

    class_name = _extract_class_name_from_op_add(def_content)
    if not class_name:
        return fixes

    config_dir = os.path.join(op_dir, "op_host", "config")
    if not os.path.isdir(config_dir):
        return fixes

    for platform in os.listdir(config_dir):
        plat_dir = os.path.join(config_dir, platform)
        if not os.path.isdir(plat_dir):
            continue
        for fname in os.listdir(plat_dir):
            if not fname.endswith("_binary.json"):
                continue
            bf_path = os.path.join(plat_dir, fname)
            try:
                with open(bf_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, OSError):
                continue

            fixed = False
            json_op_type = data.get("op_type", "")
            if json_op_type and json_op_type != class_name:
                data["op_type"] = class_name
                fixed = True

            if fixed:
                with open(bf_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=4, ensure_ascii=False)
                rel = os.path.relpath(bf_path, op_dir)
                fixes.append(
                    f"binary_json_op_type: fixed op_type "
                    f'"{json_op_type}" → "{class_name}" in {rel}'
                )

    return fixes


def _auto_fix_class_name_mismatch(op_dir: str, op_name: str) -> list:
    """Fix IMPL_OP(WrongName) to match OP_ADD(ClassName) in _def.cpp.

    Only fixes when there is exactly one mismatched name (safe replacement).
    Multiple mismatched names are left for AI to resolve.

    Returns list of fix descriptions.
    """
    fixes = []
    def_path = os.path.join(op_dir, "op_host", f"{op_name}_def.cpp")
    def_content = _read(def_path)
    if not def_content:
        return fixes

    class_name = _extract_class_name_from_op_add(def_content)
    if not class_name:
        return fixes

    # Collect all IMPL_OP / IMPL_OP_OPTILING names from op_host/ (excluding _def.cpp)
    mismatched_names = set()
    host_dir = os.path.join(op_dir, "op_host")
    if not os.path.isdir(host_dir):
        return fixes

    for root, _, files in os.walk(host_dir):
        for fname in files:
            if fname.endswith((".cpp", ".h")) and not fname.endswith("_def.cpp"):
                fpath = os.path.join(root, fname)
                content = _read(fpath)
                if content:
                    names = _extract_impl_op_names(content)
                    for name in names:
                        if name != class_name:
                            mismatched_names.add(name)

    # Only auto-fix if exactly one wrong name (unambiguous replacement)
    if len(mismatched_names) != 1:
        return fixes

    wrong_name = mismatched_names.pop()

    # Replace in all op_host/ files (excluding _def.cpp)
    for root, _, files in os.walk(host_dir):
        for fname in files:
            if fname.endswith((".cpp", ".h")) and not fname.endswith("_def.cpp"):
                fpath = os.path.join(root, fname)
                content = _read(fpath)
                if content and wrong_name in content:
                    new_content = content.replace(
                        f"IMPL_OP({wrong_name})", f"IMPL_OP({class_name})"
                    ).replace(
                        f"IMPL_OP_OPTILING({wrong_name})",
                        f"IMPL_OP_OPTILING({class_name})",
                    )
                    if new_content != content:
                        with open(fpath, "w", encoding="utf-8") as f:
                            f.write(new_content)
                        rel = os.path.relpath(fpath, op_dir)
                        fixes.append(
                            f"class_name_mismatch: {rel}: "
                            f"IMPL_OP({wrong_name}) → IMPL_OP({class_name})"
                        )

    return fixes


def _auto_fix_forbidden_math_functions(op_dir: str, op_name: str) -> list:
    """Replace C single-precision math functions with their generic counterparts.

    sqrtf→sqrt, fabsf→fabs, expf→exp, etc.

    Returns list of fix descriptions.
    """
    fixes = []
    kernel_dir = os.path.join(op_dir, "op_kernel")
    if not os.path.isdir(kernel_dir):
        return fixes

    for root, _dirs, files in os.walk(kernel_dir):
        for fname in files:
            if not fname.endswith(('.cpp', '.h', '.cc')):
                continue
            fpath = os.path.join(root, fname)
            content = _read(fpath)
            if not content:
                continue
            new_content = content
            file_funcs = set()
            for m in _FORBIDDEN_MATH_PATTERN.finditer(content):
                file_funcs.add(m.group(1))
            if not file_funcs:
                continue
            for func in sorted(file_funcs):
                replacement = FORBIDDEN_MATH_FUNCS[func]
                # Replace function calls: sqrtf( → sqrt(
                new_content = re.sub(
                    rf'\b{func}\s*\(', f'{replacement}(', new_content
                )
            if new_content != content:
                with open(fpath, "w", encoding="utf-8") as f:
                    f.write(new_content)
                rel = os.path.relpath(fpath, op_dir)
                fixes.append(
                    f"forbidden_math_function: {rel}: "
                    f"replaced {sorted(file_funcs)} with generic versions"
                )
    return fixes


# ---------------------------------------------------------------------------
# New auto-fix functions (structural errors)
# ---------------------------------------------------------------------------

# SoC → tiling directory mapping (canonical)
_SOC_TILING_MAP = {
    "ascend950": "arch35",
    "ascend910b": "membase",
}

# Workspace root for CI YAML paths
_WORKSPACE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _auto_fix_ci_yaml_registration(op_dir: str, op_name: str) -> list:
    """Ensure operator is registered in CI operator list YAML for each SoC.

    The build system validates operators against
    scripts/ci/<soc>/ops_<repo>_operator_list.yaml.
    Missing entries cause 'does not configed op' errors.

    Returns list of fix descriptions.
    """
    fixes = []
    repo = _detect_repo(op_dir)
    if not repo:
        return fixes

    # Detect platforms from _def.cpp
    def_path = os.path.join(op_dir, "op_host", f"{op_name}_def.cpp")
    def_content = _read(def_path)
    if not def_content:
        return fixes

    platforms = _detect_platforms(def_content)
    if not platforms:
        return fixes

    repo_key = repo.replace("-", "_")
    for soc in platforms:
        yaml_path = os.path.join(
            _WORKSPACE, repo, "scripts", "ci", soc,
            f"ops_{repo_key}_operator_list.yaml"
        )
        if not os.path.exists(yaml_path):
            continue

        with open(yaml_path, "r", encoding="utf-8") as f:
            content = f.read()

        entry = f"  - {op_name}"
        if entry in content.split("\n"):
            continue

        # Append entry
        lines = content.rstrip("\n").split("\n")
        lines.append(entry)
        with open(yaml_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

        rel = os.path.relpath(yaml_path, _WORKSPACE)
        fixes.append(f"ci_yaml_registration: added {op_name} to {rel}")

    return fixes


def _auto_fix_cmake_comment_syntax(op_dir: str, op_name: str) -> list:
    """Fix C/C++ comment syntax in CMakeLists.txt (// → #, remove block comments).

    AI-generated CMakeLists.txt sometimes uses C++ comments which CMake doesn't support.

    Returns list of fix descriptions.
    """
    fixes = []
    cmake_paths = []
    top_cmake = os.path.join(op_dir, "CMakeLists.txt")
    host_cmake = os.path.join(op_dir, "op_host", "CMakeLists.txt")
    if os.path.exists(top_cmake):
        cmake_paths.append(top_cmake)
    if os.path.exists(host_cmake):
        cmake_paths.append(host_cmake)

    for cmake_path in cmake_paths:
        content = _read(cmake_path)
        if not content:
            continue

        new_content = content
        # Replace // line comments with # (but NOT inside strings)
        new_content = re.sub(r'(?m)^\s*//(.*)$', lambda m: '#' + m.group(1), new_content)
        # Replace inline // comments (after actual content)
        new_content = re.sub(r'(?m)(\S.*?)\s+//(.*)$', lambda m: m.group(1) + '  #' + m.group(2), new_content)
        # Remove /* ... */ block comments
        new_content = re.sub(r'/\*.*?\*/', '', new_content, flags=re.DOTALL)

        if new_content != content:
            with open(cmake_path, "w", encoding="utf-8") as f:
                f.write(new_content)
            rel = os.path.relpath(cmake_path, op_dir)
            fixes.append(f"cmake_comment_syntax: fixed C/C++ comments in {rel}")

    return fixes


def _auto_fix_cmake_tiling_dir_dedup(op_dir: str, op_name: str) -> list:
    """Remove duplicate values in SUPPORT_TILING_DIR in CMakeLists.txt.

    AI sometimes generates set(SUPPORT_TILING_DIR "arch35" "arch35").

    Returns list of fix descriptions.
    """
    fixes = []
    cmake_path = os.path.join(op_dir, "CMakeLists.txt")
    content = _read(cmake_path)
    if not content:
        return fixes

    # Match: set(SUPPORT_TILING_DIR "arch35" "arch35" ...)
    m = re.search(r'(set\(SUPPORT_TILING_DIR\s+)((?:"[^"]*"\s*)+)(\))', content)
    if not m:
        return fixes

    values = re.findall(r'"([^"]*)"', m.group(2))
    unique_values = list(dict.fromkeys(values))  # preserve order, deduplicate

    if len(unique_values) == len(values):
        return fixes  # no duplicates

    new_vals = " ".join(f'"{v}"' for v in unique_values)
    new_line = f"{m.group(1)}{new_vals}{m.group(3)}"
    new_content = content[:m.start()] + new_line + content[m.end():]

    with open(cmake_path, "w", encoding="utf-8") as f:
        f.write(new_content)
    fixes.append(
        f"cmake_tiling_dir_dedup: removed duplicate SUPPORT_TILING_DIR values "
        f"({values} → {unique_values}) in CMakeLists.txt"
    )

    # Also dedup SUPPORT_COMPUTE_UNIT
    content = _read(cmake_path)
    m2 = re.search(r'(set\(SUPPORT_COMPUTE_UNIT\s+)((?:"[^"]*"\s*)+)(\))', content)
    if m2:
        cu_values = re.findall(r'"([^"]*)"', m2.group(2))
        unique_cu = list(dict.fromkeys(cu_values))
        if len(unique_cu) != len(cu_values):
            new_cu = " ".join(f'"{v}"' for v in unique_cu)
            new_line2 = f"{m2.group(1)}{new_cu}{m2.group(3)}"
            new_content = content[:m2.start()] + new_line2 + content[m2.end():]
            with open(cmake_path, "w", encoding="utf-8") as f:
                f.write(new_content)
            fixes.append(
                f"cmake_tiling_dir_dedup: removed duplicate SUPPORT_COMPUTE_UNIT values in CMakeLists.txt"
            )

    return fixes


def _auto_fix_binary_json_inputs_count(op_dir: str, op_name: str) -> list:
    """Sync binary.json input/output count with _def.cpp declarations.

    If _def.cpp has 2 inputs but binary.json only has 1, append missing
    entries using the first entry as template. If binary.json has more
    than _def.cpp, truncate.

    Returns list of fix descriptions.
    """
    fixes = []
    def_path = os.path.join(op_dir, "op_host", f"{op_name}_def.cpp")
    def_content = _read(def_path)
    if not def_content:
        return fixes

    # Count inputs and outputs from _def.cpp
    def_input_count = len(re.findall(r'this->Input\(', def_content))
    def_output_count = len(re.findall(r'this->Output\(', def_content))
    if def_input_count == 0 and def_output_count == 0:
        return fixes

    # Extract input/output names from _def.cpp
    def_input_names = re.findall(r'this->Input\("(\w+)"\)', def_content)
    def_output_names = re.findall(r'this->Output\("(\w+)"\)', def_content)

    config_dir = os.path.join(op_dir, "op_host", "config")
    if not os.path.isdir(config_dir):
        return fixes

    for platform in os.listdir(config_dir):
        plat_dir = os.path.join(config_dir, platform)
        if not os.path.isdir(plat_dir):
            continue

        for fname in os.listdir(plat_dir):
            if not fname.endswith("_binary.json"):
                continue

            fpath = os.path.join(plat_dir, fname)
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, OSError):
                continue

            modified = False
            for entry in data.get("op_list", []):
                inputs = entry.get("inputs", [])
                outputs = entry.get("outputs", [])

                # Fix input count
                if len(inputs) < def_input_count and len(inputs) > 0:
                    template = inputs[0].copy()
                    for i in range(len(inputs), def_input_count):
                        new_input = template.copy()
                        new_input["index"] = i
                        if i < len(def_input_names):
                            new_input["name"] = def_input_names[i]
                        else:
                            new_input["name"] = f"x{i}"
                        inputs.append(new_input)
                    entry["inputs"] = inputs
                    modified = True
                elif len(inputs) > def_input_count and def_input_count > 0:
                    entry["inputs"] = inputs[:def_input_count]
                    modified = True

                # Fix output count
                if len(outputs) < def_output_count and len(outputs) > 0:
                    template = outputs[0].copy()
                    for i in range(len(outputs), def_output_count):
                        new_output = template.copy()
                        new_output["index"] = i
                        if i < len(def_output_names):
                            new_output["name"] = def_output_names[i]
                        else:
                            new_output["name"] = f"y{i}"
                        outputs.append(new_output)
                    entry["outputs"] = outputs
                    modified = True
                elif len(outputs) > def_output_count and def_output_count > 0:
                    entry["outputs"] = outputs[:def_output_count]
                    modified = True

            if modified:
                with open(fpath, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                    f.write("\n")
                rel = os.path.relpath(fpath, op_dir)
                fixes.append(
                    f"binary_json_inputs_count: synced input/output count "
                    f"(def: {def_input_count}in/{def_output_count}out) in {rel}"
                )

    return fixes


def _auto_fix_addconfig_compute_unit_sync(op_dir: str, op_name: str) -> list:
    """Sync CMakeLists.txt SUPPORT_COMPUTE_UNIT/TILING_DIR with _def.cpp AddConfig.

    _def.cpp is the source of truth for which platforms are supported.
    CMakeLists.txt must list exactly the same platforms.

    Returns list of fix descriptions.
    """
    fixes = []
    def_path = os.path.join(op_dir, "op_host", f"{op_name}_def.cpp")
    def_content = _read(def_path)
    if not def_content:
        return fixes

    platforms = _detect_platforms(def_content)
    if not platforms:
        return fixes

    cmake_path = os.path.join(op_dir, "CMakeLists.txt")
    content = _read(cmake_path)
    if not content:
        return fixes

    # Extract current COMPUTE_UNIT from CMakeLists
    cu_match = re.search(r'set\(SUPPORT_COMPUTE_UNIT\s+((?:"[^"]*"\s*)+)\)', content)
    if not cu_match:
        return fixes

    current_units = re.findall(r'"([^"]*)"', cu_match.group(1))

    # Check if they match
    if sorted(current_units) == sorted(platforms):
        return fixes

    # Rebuild COMPUTE_UNIT and TILING_DIR from _def.cpp platforms
    new_cu = " ".join(f'"{p}"' for p in platforms)
    new_td = " ".join(f'"{_SOC_TILING_MAP.get(p, "arch35")}"' for p in platforms)

    new_content = content
    # Replace SUPPORT_COMPUTE_UNIT
    new_content = re.sub(
        r'set\(SUPPORT_COMPUTE_UNIT\s+(?:"[^"]*"\s*)+\)',
        f'set(SUPPORT_COMPUTE_UNIT {new_cu})',
        new_content,
    )
    # Replace SUPPORT_TILING_DIR
    new_content = re.sub(
        r'set\(SUPPORT_TILING_DIR\s+(?:"[^"]*"\s*)+\)',
        f'set(SUPPORT_TILING_DIR {new_td})',
        new_content,
    )

    if new_content != content:
        with open(cmake_path, "w", encoding="utf-8") as f:
            f.write(new_content)
        fixes.append(
            f"addconfig_compute_unit_sync: updated CMakeLists.txt "
            f"COMPUTE_UNIT={platforms} TILING_DIR={[_SOC_TILING_MAP.get(p, 'arch35') for p in platforms]} "
            f"(was COMPUTE_UNIT={current_units})"
        )

    return fixes


def _auto_fix_cmake_macro_by_repo(op_dir: str, op_name: str) -> list:
    """Fix CMakeLists.txt macro usage based on which repo the operator belongs to.

    ops-math: add_all_modules_sources() at top-level CMakeLists.txt
    ops-nn/cv/transformer: add_modules_sources() with HOSTNAME at op_host/CMakeLists.txt

    Only fixes the macro call if it uses the wrong pattern for the repo.
    Does NOT restructure directory layout (that's too invasive for auto-fix).

    Returns list of fix descriptions.
    """
    fixes = []
    repo = _detect_repo(op_dir)
    if not repo:
        return fixes

    cmake_path = os.path.join(op_dir, "CMakeLists.txt")
    content = _read(cmake_path)
    if not content:
        return fixes

    if repo == "ops-math":
        # ops-math should use add_all_modules_sources at top level
        if "add_modules_sources(" in content and "add_all_modules_sources(" not in content:
            # Extract the OPTYPE from the existing macro call
            m = re.search(r'add_modules_sources\([^)]*OPTYPE\s+(\S+)', content)
            if not m:
                return fixes
            optype = m.group(1)

            # Check for COMPUTE_UNIT/TILING_DIR in existing call
            cu_match = re.search(r'COMPUTE_UNIT\s+((?:\$\{[^}]+\}|"[^"]*"\s*)+)', content)
            td_match = re.search(r'TILING_DIR\s+((?:\$\{[^}]+\}|"[^"]*"\s*)+)', content)

            # If COMPUTE_UNIT/TILING_DIR come from set() variables, use ${} form
            if 'set(SUPPORT_COMPUTE_UNIT' in content:
                cu_str = '${SUPPORT_COMPUTE_UNIT}'
                td_str = '${SUPPORT_TILING_DIR}'
            elif cu_match:
                cu_str = cu_match.group(1).strip()
                td_str = td_match.group(1).strip() if td_match else '"arch35"'
            else:
                return fixes  # Can't determine platform info

            # Replace entire macro line
            new_macro = (
                f'add_all_modules_sources(OPTYPE {optype} ACLNNTYPE aclnn '
                f'COMPUTE_UNIT {cu_str} TILING_DIR {td_str} DISABLE_IN_OPP TRUE)'
            )
            # Remove the old macro call and replace
            new_content = re.sub(
                r'add_modules_sources\([^)]*\)',
                new_macro,
                content,
            )
            # Remove HOSTNAME-related lines if present
            new_content = re.sub(r'.*HOSTNAME\s+\$\{OPHOST_NAME\}.*\n?', '', new_content)

            if new_content != content:
                with open(cmake_path, "w", encoding="utf-8") as f:
                    f.write(new_content)
                fixes.append(
                    f"cmake_macro_by_repo: changed add_modules_sources → "
                    f"add_all_modules_sources in CMakeLists.txt (ops-math repo)"
                )

    return fixes


def _auto_fix_opapi_dir_removal(op_dir: str, op_name: str) -> list:
    """Remove empty op_api/ directory if present.

    Custom operators should NOT have op_api/ — the aclnn interface is
    auto-generated by the build system when ACLNNTYPE=aclnn.

    Only removes if the directory is empty. Non-empty op_api/ gets a warning only.

    Returns list of fix descriptions.
    """
    fixes = []
    opapi_dir = os.path.join(op_dir, "op_api")
    if not os.path.isdir(opapi_dir):
        return fixes

    # Check if empty
    contents = os.listdir(opapi_dir)
    if not contents:
        os.rmdir(opapi_dir)
        fixes.append("opapi_dir_removal: removed empty op_api/ directory")
    else:
        # Non-empty: just warn (recorded as fix for visibility)
        fixes.append(
            f"opapi_dir_removal: WARNING: op_api/ exists with {len(contents)} files "
            f"— custom operators should not have op_api/ (ACLNNTYPE=aclnn auto-generates it)"
        )

    return fixes


def auto_fix_operator(op_dir: str) -> dict:
    """Run all auto-fix routines on an operator directory.

    Returns dict with fix summary:
        {"op_name": str, "fixes_applied": list[str], "fix_count": int}
    """
    op_dir = os.path.abspath(op_dir)
    op_name = os.path.basename(op_dir.rstrip("/"))
    all_fixes = []

    # Original fixes
    all_fixes.extend(_auto_fix_binary_json_schema(op_dir, op_name))
    all_fixes.extend(_auto_fix_binary_json_op_type(op_dir, op_name))
    all_fixes.extend(_auto_fix_class_name_mismatch(op_dir, op_name))
    all_fixes.extend(_auto_fix_forbidden_math_functions(op_dir, op_name))

    # New structural fixes (order matters: CI YAML last since it reads from _def.cpp)
    all_fixes.extend(_auto_fix_cmake_comment_syntax(op_dir, op_name))
    all_fixes.extend(_auto_fix_cmake_tiling_dir_dedup(op_dir, op_name))
    all_fixes.extend(_auto_fix_addconfig_compute_unit_sync(op_dir, op_name))
    all_fixes.extend(_auto_fix_cmake_macro_by_repo(op_dir, op_name))
    all_fixes.extend(_auto_fix_binary_json_inputs_count(op_dir, op_name))
    all_fixes.extend(_auto_fix_opapi_dir_removal(op_dir, op_name))
    all_fixes.extend(_auto_fix_ci_yaml_registration(op_dir, op_name))

    # Simplified key empty auto-fix
    all_fixes.extend(_auto_fix_simplified_key_empty(op_dir, op_name))

    return {
        "op_name": op_name,
        "fixes_applied": all_fixes,
        "fix_count": len(all_fixes),
    }


# ---------------------------------------------------------------------------
# DAG-specific checks (A2: benchmark failure prevention)
# ---------------------------------------------------------------------------

def _check_dag_elewise_sch(op_dir: str, op_name: str, result: ValidationResult):
    """Check: _apt.cpp includes _dag.h but missing elewise_sch.h → error.

    Without elewise_sch.h the DAG scheduler type is undefined, causing
    a hard compile error that AI often fails to fix.
    """
    apt_path = os.path.join(op_dir, "op_kernel", f"{op_name}_apt.cpp")
    apt_content = _read(apt_path)
    if apt_content is None:
        return

    has_dag_include = f"{op_name}_dag.h" in apt_content or "_dag.h" in apt_content
    has_elewise_sch = "elewise_sch.h" in apt_content

    if has_dag_include and not has_elewise_sch:
        result.issues.append(Issue(
            "error", "dag_missing_elewise_sch",
            f"{op_name}_apt.cpp includes _dag.h but is missing "
            f'#include "atvoss/elewise/elewise_sch.h" — '
            f"the DAG scheduler header. This will cause a compile error.",
            f"op_kernel/{op_name}_apt.cpp",
        ))


def _check_dag_struct_wrong_include(op_dir: str, op_name: str, result: ValidationResult):
    """Check: kernel _struct.h uses host-side tiling macros → error.

    BEGIN_TILING_DATA_DEF and register/tilingdata_base.h are host-side only.
    DAG kernel structs must use atvoss/elewise/elewise_base_struct.h with
    EleBaseTilingData.
    """
    struct_path = os.path.join(op_dir, "op_kernel", f"{op_name}_struct.h")
    struct_content = _read(struct_path)
    if struct_content is None:
        return

    # Check if this is a DAG operator (has _dag.h reference or elewise_base)
    dag_h = os.path.join(op_dir, "op_kernel", "arch35", f"{op_name}_dag.h")
    is_dag = os.path.isfile(dag_h) or "elewise_base_struct.h" in struct_content

    if not is_dag:
        return

    # Strip comments before checking
    code_lines = [l for l in struct_content.split("\n") if not l.strip().startswith("//")]
    code_only = "\n".join(code_lines)

    if "BEGIN_TILING_DATA_DEF" in code_only:
        result.issues.append(Issue(
            "error", "dag_struct_wrong_macro",
            f"{op_name}_struct.h uses BEGIN_TILING_DATA_DEF which is host-side only. "
            f"DAG kernel structs must use EleBaseTilingData from "
            f'"atvoss/elewise/elewise_base_struct.h".',
            f"op_kernel/{op_name}_struct.h",
        ))

    if "register/tilingdata_base.h" in code_only:
        result.issues.append(Issue(
            "error", "dag_struct_wrong_include",
            f'{op_name}_struct.h includes "register/tilingdata_base.h" which is host-side only. '
            f'DAG kernel structs must include "atvoss/elewise/elewise_base_struct.h".',
            f"op_kernel/{op_name}_struct.h",
        ))


def _check_regbase_no_dag_residue(op_dir: str, op_name: str, result: ValidationResult):
    """Check: regbase operator should not have DAG residue files/includes.

    When no _dag.h exists (i.e., regbase mode), the operator should not
    reference DAG-specific headers like elewise_sch.h or elewise_base_struct.h.
    """
    dag_h = os.path.join(op_dir, "op_kernel", "arch35", f"{op_name}_dag.h")
    regbase_h = os.path.join(op_dir, "op_kernel", "arch35", f"{op_name}_regbase.h")

    # Only applies when _regbase.h exists and _dag.h does not (pure regbase mode)
    if not os.path.isfile(regbase_h) or os.path.isfile(dag_h):
        return

    # Check _apt.cpp for DAG-only includes
    apt_path = os.path.join(op_dir, "op_kernel", f"{op_name}_apt.cpp")
    apt_content = _read(apt_path)
    if apt_content and "elewise_sch.h" in apt_content:
        result.issues.append(Issue(
            "error", "regbase_dag_residue_apt",
            f"{op_name}_apt.cpp includes elewise_sch.h but this is a regbase operator "
            f"(no _dag.h). Remove the elewise_sch.h include.",
            f"op_kernel/{op_name}_apt.cpp",
        ))

    # Check _struct.h for DAG-only includes/types
    struct_path = os.path.join(op_dir, "op_kernel", f"{op_name}_struct.h")
    struct_content = _read(struct_path)
    if struct_content:
        if "elewise_base_struct.h" in struct_content:
            result.issues.append(Issue(
                "error", "regbase_dag_residue_struct",
                f"{op_name}_struct.h includes elewise_base_struct.h but this is a regbase "
                f"operator. Use a plain struct with manual tiling fields.",
                f"op_kernel/{op_name}_struct.h",
            ))
        if "EleBaseTilingData" in struct_content:
            result.issues.append(Issue(
                "error", "regbase_dag_residue_elebase",
                f"{op_name}_struct.h uses EleBaseTilingData but this is a regbase operator. "
                f"Use manual tiling fields (totalLength, tileLength, etc.).",
                f"op_kernel/{op_name}_struct.h",
            ))

    # Check tiling files for DAG-only framework
    tiling_dir = os.path.join(op_dir, "op_host", "arch35")
    if os.path.isdir(tiling_dir):
        for fname in os.listdir(tiling_dir):
            if fname.endswith(".cpp") or fname.endswith(".h"):
                fpath = os.path.join(tiling_dir, fname)
                content = _read(fpath)
                if content and "ElewiseBaseTiling" in content:
                    result.issues.append(Issue(
                        "warning", "regbase_dag_residue_tiling",
                        f"{fname} uses ElewiseBaseTiling but this is a regbase operator. "
                        f"Consider using hand-written tiling instead.",
                        f"op_host/arch35/{fname}",
                    ))


def _auto_fix_simplified_key_empty(op_dir: str, op_name: str) -> list:
    """Auto-fix: fill empty simplified_key.ini with [ClassName]\\ndefault=0.

    An empty ini causes OPC to silently skip kernel compilation (§30).
    """
    fixes = []
    config_dir = os.path.join(op_dir, "op_host", "config")
    if not os.path.isdir(config_dir):
        return fixes

    # Derive class name from _def.cpp
    def_path = os.path.join(op_dir, "op_host", f"{op_name}_def.cpp")
    def_content = _read(def_path)
    class_name = None
    if def_content:
        class_name = _extract_class_name_from_op_add(def_content)
    if not class_name:
        # Fallback: PascalCase from op_name
        class_name = "".join(w.capitalize() for w in op_name.split("_"))

    for entry in os.listdir(config_dir):
        plat_dir = os.path.join(config_dir, entry)
        if not os.path.isdir(plat_dir):
            continue
        for ini_file in os.listdir(plat_dir):
            if not ini_file.endswith("_simplified_key.ini"):
                continue
            ini_path = os.path.join(plat_dir, ini_file)
            content = _read(ini_path)
            if content is not None and content.strip() == "":
                new_content = f"[{class_name}]\ndefault=0\n"
                with open(ini_path, "w", encoding="utf-8") as f:
                    f.write(new_content)
                fixes.append(
                    f"simplified_key_empty: filled {ini_file} with "
                    f"[{class_name}]/default=0"
                )
    return fixes


def _check_config_directory(
    op_dir: str,
    platforms: list,
    class_name: Optional[str],
    result: ValidationResult,
    def_content: Optional[str] = None,
):
    """Check config/ directory completeness."""
    config_dir = os.path.join(op_dir, "op_host", "config")
    if not os.path.isdir(config_dir):
        result.issues.append(Issue(
            "warning", "config_dir_missing",
            "op_host/config/ directory not found",
        ))
        return

    for platform in platforms:
        plat_dir = os.path.join(config_dir, platform)
        if not os.path.isdir(plat_dir):
            result.issues.append(Issue(
                "warning", "config_platform_missing",
                f"config/{platform}/ directory missing",
            ))
            continue

        # Check binary.json
        binary_files = [f for f in os.listdir(plat_dir) if f.endswith("_binary.json")]
        if not binary_files:
            result.issues.append(Issue(
                "warning", "config_binary_json_missing",
                f"config/{platform}/ has no *_binary.json file",
            ))
        else:
            # Validate binary.json attrs schema
            # OPC tool (CANN 9.0.0) expects "dtype"/"value" for ALL platforms.
            # The new schema ("type"/"defaultValue") causes OPC to fail with
            # "Attr key:[dtype] is not exist in json".
            for bf in binary_files:
                bf_path = os.path.join(plat_dir, bf)
                try:
                    import json as _json
                    with open(bf_path, "r") as _f:
                        bdata = _json.load(_f)

                    # --- op_type must match OP_ADD class name ---
                    json_op_type = bdata.get("op_type", "")
                    if class_name and json_op_type and json_op_type != class_name:
                        result.issues.append(Issue(
                            "error", "binary_json_op_type_mismatch",
                            f'{bf}: op_type "{json_op_type}" does not match '
                            f'OP_ADD("{class_name}"). Must match exactly '
                            f'(use --auto-fix to repair).',
                            f"op_host/config/{platform}/{bf}",
                        ))

                    # --- inputs count sanity check ---
                    input_count_in_def = len(re.findall(
                        r'(?:this->|\.)\s*Input\s*\(', def_content
                    )) if def_content else 0
                    for op_entry in bdata.get("op_list", []):
                        inputs_in_json = len(op_entry.get("inputs", []))
                        if (input_count_in_def > 0
                                and inputs_in_json > 0
                                and inputs_in_json < input_count_in_def):
                            result.issues.append(Issue(
                                "warning",
                                "binary_json_inputs_incomplete",
                                f'{bf}: op_list entry has {inputs_in_json} input(s) '
                                f'but _def.cpp declares {input_count_in_def} Input(). '
                                f'Missing inputs may cause kernel dispatch failure.',
                                f"op_host/config/{platform}/{bf}",
                            ))
                            break  # one warning per file is enough

                    for op_entry in bdata.get("op_list", []):
                        for attr in op_entry.get("attrs", []):
                            if "type" in attr and "dtype" not in attr:
                                result.issues.append(Issue(
                                    "error", "binary_json_wrong_schema",
                                    f'{bf}: attrs uses "type"/"defaultValue" but OPC expects '
                                    f'"dtype"/"value". Change to {{"name": "{attr.get("name","?")}", '
                                    f'"dtype": "...", "value": ...}}',
                                ))
                            # Check for string-encoded values that should be native JSON types
                            dt = attr.get("dtype", attr.get("type", ""))
                            val = attr.get("value", attr.get("defaultValue"))
                            if isinstance(val, str) and dt and dt.lower() != "string":
                                _, would_change = _coerce_attr_value(val, dt)
                                if would_change:
                                    result.issues.append(Issue(
                                        "error", "binary_json_string_value",
                                        f'{bf}: attr "{attr.get("name","?")}" has string-encoded '
                                        f'value "{val}" but dtype is "{dt}". '
                                        f'OPC expects a native JSON {dt} (use --auto-fix to repair).',
                                    ))
                except Exception:
                    pass  # JSON parse error handled elsewhere

        # Check simplified_key.ini
        ini_files = [f for f in os.listdir(plat_dir) if f.endswith("_simplified_key.ini")]
        if not ini_files:
            result.issues.append(Issue(
                "warning", "config_simplified_key_missing",
                f"config/{platform}/ has no *_simplified_key.ini file",
            ))
        else:
            # Check for empty simplified_key.ini (§30 — causes silent kernel skip)
            for ini_f in ini_files:
                ini_path = os.path.join(plat_dir, ini_f)
                ini_content = _read(ini_path)
                if ini_content is not None and ini_content.strip() == "":
                    result.issues.append(Issue(
                        "warning", "simplified_key_empty",
                        f"config/{platform}/{ini_f} is empty — OPC will silently skip "
                        f"kernel compilation, producing no binary. "
                        f"Must contain at least [ClassName]\\ndefault=0 "
                        f"(use --auto-fix to repair).",
                        f"op_host/config/{platform}/{ini_f}",
                    ))


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def print_results(result: ValidationResult, min_severity: str = "info"):
    """Pretty-print validation results."""
    severity_order = {"error": 0, "warning": 1, "info": 2}
    min_level = severity_order.get(min_severity, 2)

    status = "PASS" if result.valid else "FAIL"
    print(f"\nOperator Validation: {result.op_name} [{status}]")
    print(f"Directory: {result.op_dir}")
    if result.repo:
        print(f"Repository: {result.repo}")
    if result.platforms:
        print(f"Platforms: {', '.join(result.platforms)}")
    print("=" * 70)

    if result.files_found:
        print(f"\nFiles found ({len(result.files_found)}):")
        for f in sorted(result.files_found):
            print(f"  [OK] {f}")

    for sev in ("error", "warning", "info"):
        if severity_order[sev] > min_level:
            continue
        items = [i for i in result.issues if i.severity == sev]
        if not items:
            continue
        label = {"error": "ERRORS", "warning": "WARNINGS", "info": "INFO"}[sev]
        icon = {"error": "!!", "warning": "!", "info": "--"}[sev]
        print(f"\n{label} ({len(items)}):")
        for i in items:
            file_str = f" [{i.file}]" if i.file else ""
            print(f"  [{icon}] {i.check}: {i.message}{file_str}")

    print()


def main():
    parser = argparse.ArgumentParser(
        description="Validate operator directory structure (v2 — platform/repo aware)"
    )
    parser.add_argument("op_dir", help="Path to operator directory")
    parser.add_argument(
        "--json", action="store_true", help="Output results as JSON"
    )
    parser.add_argument(
        "--severity",
        choices=["error", "warning", "info"],
        default="info",
        help="Minimum severity to display (default: info)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 on any warning (not just errors)",
    )
    parser.add_argument(
        "--auto-fix",
        action="store_true",
        help="Auto-fix deterministic errors (binary_json_wrong_schema, "
             "class_name_mismatch, forbidden_math_function) before validation",
    )

    args = parser.parse_args()

    # Auto-fix pass (modifies files in-place, then validation runs on fixed code)
    fix_result = None
    if args.auto_fix:
        fix_result = auto_fix_operator(args.op_dir)

    result = validate_operator(args.op_dir)

    # Merge fix info into output
    if fix_result and fix_result["fix_count"] > 0:
        for fix_desc in fix_result["fixes_applied"]:
            result.issues.append(Issue("info", "auto_fixed", fix_desc))

    if args.json:
        out = result.to_dict()
        if fix_result:
            out["auto_fix"] = fix_result
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        if fix_result and fix_result["fix_count"] > 0:
            print(f"\nAuto-fix: applied {fix_result['fix_count']} fix(es)")
            for desc in fix_result["fixes_applied"]:
                print(f"  [FIX] {desc}")
        print_results(result, min_severity=args.severity)

    if args.strict and result.warnings:
        sys.exit(1)
    sys.exit(0 if result.valid else 1)


if __name__ == "__main__":
    main()
