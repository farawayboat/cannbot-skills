#!/usr/bin/env python3
"""Module 1: Code structure comparison between original and AI-generated operators."""

import difflib
import re
from pathlib import Path


# AscendC API patterns to scan for in kernel source
ASCENDC_API_PATTERN = re.compile(
    r'\b(DataCopy|DataCopyPad|Duplicate|Mul|Add|Sub|Div|Abs|Exp|Log|Reciprocal|'
    r'Sqrt|Rsqrt|Max|Min|Relu|Sigmoid|Tanh|Gelu|Softmax|'
    r'ReduceSum|ReduceMax|ReduceMin|WholeReduceSum|WholeReduceMax|WholeReduceMin|'
    r'SetAtomicAdd|SetAtomicMax|SetMaskCount|SetMaskNorm|'
    r'GetBlockNum|GetBlockIdx|GetTilingData|'
    r'LocalTensor|GlobalTensor|TPipe|TBuf|TQue|'
    r'EnQue|DeQue|FreeTensor|AllocTensor|'
    r'Init|Process|CopyIn|Compute|CopyOut|'
    r'pipe_barrier|set_flag|wait_flag|'
    r'AscendC)\b'
)


def code_diff(op_name: str, original_dir: Path, generated_dir: Path) -> dict:
    """Compare original vs AI-generated operator code."""
    result = {"op_name": op_name}

    if not original_dir.is_dir():
        result["error"] = f"Original directory not found: {original_dir}"
        return result
    if not generated_dir.is_dir():
        result["error"] = f"Generated directory not found: {generated_dir}"
        return result

    result["file_completeness"] = _file_completeness(original_dir, generated_dir)
    result["metrics"] = {
        "original": _code_metrics(original_dir),
        "generated": _code_metrics(generated_dir),
    }
    result["key_diffs"] = _diff_key_files(op_name, original_dir, generated_dir)
    return result


# Directories/patterns to ignore in file comparison (not operator source code)
_IGNORE_PATTERNS = {
    "log_ca", "log_sim", "build_out", "__pycache__", ".git",
}
_IGNORE_SUFFIXES = {".dump", ".pyc", ".o", ".bin", ".dat", ".log"}


def _list_files(root: Path) -> set[str]:
    """List all source files relative to root, ignoring build artifacts and logs."""
    result = set()
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        rel = str(p.relative_to(root))
        # Skip ignored directories
        if any(ign in rel.split("/") for ign in _IGNORE_PATTERNS):
            continue
        # Skip non-source suffixes
        if p.suffix in _IGNORE_SUFFIXES:
            continue
        result.add(rel)
    return result


def _file_completeness(original_dir: Path, generated_dir: Path) -> dict:
    orig_files = _list_files(original_dir)
    gen_files = _list_files(generated_dir)
    common = orig_files & gen_files
    return {
        "original_count": len(orig_files),
        "generated_count": len(gen_files),
        "common_count": len(common),
        "missing_in_generated": sorted(orig_files - gen_files),
        "extra_in_generated": sorted(gen_files - orig_files),
    }


def _code_metrics(code_dir: Path) -> dict:
    """Compute code metrics for a directory."""
    total_lines = 0
    api_calls = set()
    kernel_functions = 0
    tiling_strategies = []

    for f in code_dir.rglob("*"):
        if not f.is_file():
            continue
        if f.suffix not in (".cpp", ".h", ".cc"):
            continue
        try:
            text = f.read_text(errors="replace")
        except OSError:
            continue
        lines = text.splitlines()
        total_lines += len(lines)

        for match in ASCENDC_API_PATTERN.finditer(text):
            api_calls.add(match.group(1))

        if "void Process()" in text or "void Init(" in text:
            kernel_functions += 1

    arch35 = code_dir / "op_host" / "arch35"
    if arch35.is_dir():
        for f in arch35.glob("*_tiling.cpp"):
            name = f.stem.replace("_tiling", "")
            tiling_strategies.append(name)

    return {
        "total_lines": total_lines,
        "kernel_functions": kernel_functions,
        "unique_apis": sorted(api_calls),
        "unique_api_count": len(api_calls),
        "tiling_strategies": sorted(tiling_strategies),
    }


def _diff_key_files(op_name: str, original_dir: Path, generated_dir: Path) -> dict:
    """Generate unified diffs of key files."""
    diffs = {}
    key_patterns = [
        ("def", f"*{op_name}*_def.cpp"),
        ("infershape", f"*{op_name}*_infershape.cpp"),
        ("cmake", "CMakeLists.txt"),
        ("kernel_apt", f"*_apt.cpp"),
        ("kernel_main", f"*.cpp"),
    ]

    for label, pattern in key_patterns:
        orig_matches = sorted(original_dir.rglob(pattern))
        gen_matches = sorted(generated_dir.rglob(pattern))
        if not orig_matches or not gen_matches:
            continue
        orig_file = orig_matches[0]
        gen_file = gen_matches[0]
        try:
            orig_text = orig_file.read_text(errors="replace").splitlines()
            gen_text = gen_file.read_text(errors="replace").splitlines()
        except OSError:
            continue

        diff = list(difflib.unified_diff(
            orig_text, gen_text,
            fromfile=f"original/{orig_file.relative_to(original_dir)}",
            tofile=f"generated/{gen_file.relative_to(generated_dir)}",
            lineterm="",
        ))
        if diff:
            diffs[label] = {
                "original_file": str(orig_file.relative_to(original_dir)),
                "generated_file": str(gen_file.relative_to(generated_dir)),
                "diff_lines": len(diff),
                "diff_preview": "\n".join(diff[:50]),
            }

    return diffs
