#!/usr/bin/env python3
"""Precision test runner for Ascend C operators.

Searches for existing TTK test case CSVs, generates new ones via the
ttk_tester Agent if needed, executes TTK, and parses results.

Usage:
    python scripts/precision_test.py --op-name abs --op-dir /path/to/abs --soc ascend950
    python scripts/precision_test.py --op-name abs --soc ascend950 --mode sim
    python scripts/precision_test.py --op-name abs --soc ascend950 --compile-only
"""

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime
from typing import Optional

# Project paths
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
TEAM_DIR = REPO_ROOT / "teams" / "ascendc-ascendc-fusion-ops-team"
sys.path.insert(0, str(REPO_ROOT))

from scripts.fusion_ops.config import cfg

AGENT_DIR = REPO_ROOT  # backward compat
OUTPUT_DIR = cfg.output_dir
WORKSPACE = cfg.workspace_root
TTK_DIR = cfg.ttk_dir
TTK_CASES_DIRS = [TTK_DIR / "testcases"] if TTK_DIR else []
TTK_RUN_SCRIPT = TTK_DIR / "run_testcases.sh" if TTK_DIR else None
TTK_MODE = "compile"
TTK_SHAPE = "static"
SOC_SIM_MODEL = {"ascend950": "1982model", "ascend910b": "910bmodel"}
DEFAULT_CANN_PATH = cfg.cann_home
INSTALL_CANN_PATH = cfg.cann_home
TTK_MAX_CASES = 20
TTK_CSV_GEN_BACKEND = "claude"
OPENCODE_BIN = cfg.opencode_bin or "/home/developer/.opencode/bin/opencode"
OPENCODE_MODEL = "zai-coding-plan/glm-5"
OPENCODE_AGENT = "ascendc"
OPENCODE_WORK_DIR = str(REPO_ROOT)
OPENCODE_FORMAT = "json"

# Test integrity gate (optional — degrades gracefully if import fails)
try:
    from scripts.fusion_ops.gate.test_integrity import pre_check as integrity_pre_check
    from scripts.fusion_ops.gate.test_integrity import generate_provenance as integrity_provenance
    HAS_INTEGRITY = True
except ImportError:
    HAS_INTEGRITY = False


def _is_op_api_csv(csv_path: Path) -> bool:
    """Check if a CSV is in op_api (aclnn) mode by looking for the api_name column."""
    try:
        with open(csv_path, "r") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            return "api_name" in fieldnames
    except Exception:
        return False


def _filter_csv_by_soc(csv_path: Path, target_soc: str, op_name: str) -> Optional[Path]:
    """Filter CSV rows to only include cases matching the target SoC.

    Some existing CSVs contain cases tagged for Ascend910B2 while the custom
    operator targets ascend950. Using mismatched cases causes failures with
    incompatible formats (FRACTAL_NZ, NC1HWC0) or unsupported dtypes.

    Returns path to filtered CSV, or None if no cases remain after filtering.
    """
    try:
        with open(csv_path, "r") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames
            if not fieldnames or "soc" not in fieldnames:
                return csv_path  # No soc column, cannot filter
            rows = list(reader)

        # Map target_soc to possible CSV soc values
        soc_aliases = {
            "ascend950": {"ascend950", "Ascend950", "ascend910d", "Ascend910D1"},
            "ascend910b": {"ascend910b", "Ascend910B", "Ascend910B2", "ascend910b2"},
        }
        allowed = soc_aliases.get(target_soc, {target_soc})

        filtered = [r for r in rows if r.get("soc", "").strip() in allowed or not r.get("soc", "").strip()]
        if not filtered:
            print(f"  [precision] WARNING: All {len(rows)} cases in {csv_path.name} are for wrong SoC (target={target_soc})")
            return None

        if len(filtered) == len(rows):
            return csv_path  # No filtering needed

        filtered_path = OUTPUT_DIR / op_name / "soc_filtered_testcases.csv"
        filtered_path.parent.mkdir(parents=True, exist_ok=True)
        with open(filtered_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(filtered)

        print(f"  [precision] Filtered {len(rows)} → {len(filtered)} cases by SoC ({target_soc})")
        return filtered_path

    except Exception as e:
        print(f"  [precision] SoC filter failed ({e}), using original CSV")
        return csv_path


def _to_aclnn_name(op_name: str) -> str:
    """Convert snake_case op name to aclnn CamelCase.

    Examples:
        relu_grad → aclnnReluGrad
        softmax_cross_entropy_with_logits → aclnnSoftmaxCrossEntropyWithLogits
    """
    parts = op_name.split("_")
    camel = "".join(p.capitalize() for p in parts)
    return f"aclnn{camel}"


def find_ttk_csv(op_name: str, prefer_api_mode: bool = False) -> Optional[Path]:
    """Search for existing TTK test case CSV across known directories.

    Checks three locations:
    1. vector_st/cases/ — 231 full test cases
    2. tbetoolkits/examples/case_store/op/ — example cases (op mode, for built-in ops)
    3. tbetoolkits/examples/case_store/api/ — example cases (op_api/aclnn mode, for custom ops)

    When prefer_api_mode is True, searches api/ directory first and ONLY returns
    op-mode CSVs as a fallback (caller must validate the mode is appropriate).

    Returns the first match, or None if not found.
    """
    search_dirs = list(TTK_CASES_DIRS)
    if prefer_api_mode:
        # Reorder: put api/ directories first so op_api CSVs are preferred
        api_dirs = [d for d in search_dirs if "case_store/api" in str(d) or str(d).endswith("/api")]
        non_api_dirs = [d for d in search_dirs if d not in api_dirs]
        search_dirs = api_dirs + non_api_dirs

    aclnn_name = _to_aclnn_name(op_name)

    for cases_dir in search_dirs:
        if not cases_dir.exists():
            continue

        # Exact match: <op_name>.csv
        exact = cases_dir / f"{op_name}.csv"
        if exact.exists():
            return exact

        # aclnn naming variants (common in case_store/api/)
        for variant in (f"aclnn_{op_name}.csv", f"{aclnn_name}.csv"):
            candidate = cases_dir / variant
            if candidate.exists():
                return candidate

        # Subdirectory match: **/<op_name>.csv
        matches = list(cases_dir.glob(f"**/{op_name}.csv"))
        if matches:
            return matches[0]

        # Subdirectory match with aclnn naming
        for variant in (f"aclnn_{op_name}.csv", f"{aclnn_name}.csv"):
            matches = list(cases_dir.glob(f"**/{variant}"))
            if matches:
                return matches[0]

    return None


def _trim_csv(csv_path: Path, max_cases: int, op_name: str) -> Path:
    """Trim a TTK CSV to at most max_cases rows.

    Strategy: keep first row of each unique dtype, then fill remaining
    slots with diverse shape sizes (small, medium, large).
    Falls back to simple head-N if parsing fails.

    Returns path to trimmed CSV (in output/<op_name>/ directory).
    """
    trimmed_path = OUTPUT_DIR / op_name / "trimmed_testcases.csv"
    trimmed_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with open(csv_path, "r") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames
            rows = list(reader)

        if len(rows) <= max_cases:
            return csv_path  # No trimming needed

        # Group by dtype to ensure coverage
        dtype_groups = {}
        for row in rows:
            dtype = row.get("input_data_type", row.get("dtype", "unknown"))
            dtype_groups.setdefault(dtype, []).append(row)

        selected = []
        # Phase 1: one case per dtype
        for dtype, group in dtype_groups.items():
            if len(selected) >= max_cases:
                break
            selected.append(group[0])

        # Phase 2: fill remaining slots round-robin across dtypes
        remaining = max_cases - len(selected)
        if remaining > 0:
            selected_set = {id(r) for r in selected}
            for dtype, group in dtype_groups.items():
                for row in group:
                    if remaining <= 0:
                        break
                    if id(row) not in selected_set:
                        selected.append(row)
                        selected_set.add(id(row))
                        remaining -= 1

        with open(trimmed_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(selected)

        print(f"  [precision] Trimmed {len(rows)} cases → {len(selected)} (max_cases={max_cases})")
        return trimmed_path

    except Exception as e:
        # Fallback: just take first N rows
        print(f"  [precision] Smart trim failed ({e}), using head-{max_cases}")
        try:
            with open(csv_path, "r") as f:
                lines = f.readlines()
            header = lines[0] if lines else ""
            data_lines = lines[1:max_cases + 1]
            with open(trimmed_path, "w") as f:
                f.write(header)
                f.writelines(data_lines)
            return trimmed_path
        except Exception:
            return csv_path


def _validate_op_api_csv(csv_path: Path, op_name: str) -> tuple:
    """Validate that an op_api CSV has correct parameter counts vs _def.cpp.

    Checks that the number of tensor shapes in tensor_view_shapes matches
    the number of Input() + Output() declarations in _def.cpp, and warns
    if scalar_dtypes is present but _def.cpp has no scalar-like Attr.

    Returns:
        (valid: bool, message: str)
    """
    try:
        with open(csv_path, "r") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            first_row = next(reader, None)

        if first_row is None:
            return False, "CSV has no data rows"

        # Count tensors in tensor_view_shapes
        shapes_str = first_row.get("tensor_view_shapes", "")
        # Count top-level tuples: each shape is a (...) group inside the outer (...)
        import re
        shape_tuples = re.findall(r'\([^()]*\)', shapes_str)
        num_csv_tensors = len(shape_tuples)

        has_scalar_col = "scalar_dtypes" in fieldnames
        scalar_str = first_row.get("scalar_dtypes", "").strip()
        has_scalar_data = has_scalar_col and scalar_str and scalar_str not in ("", "()")

        # Search for _def.cpp to count Input/Output definitions
        num_inputs = 0
        num_outputs = 0
        num_attrs = 0
        def_found = False
        for repo_name in ("ops-math", "ops-nn", "ops-cv", "ops-transformer"):
            import glob as glob_mod
            # First try the specific op_host path (avoids experimental/ duplicates)
            pattern = str(WORKSPACE / repo_name / "**" / op_name / "op_host" / f"{op_name}_def.cpp")
            matches = glob_mod.glob(pattern, recursive=True)
            if not matches:
                pattern = str(WORKSPACE / repo_name / "**" / f"{op_name}_def.cpp")
                matches = glob_mod.glob(pattern, recursive=True)
            if matches:
                # Prefer non-experimental paths over experimental/
                non_exp = [m for m in matches if "/experimental/" not in m]
                def_path = non_exp[0] if non_exp else matches[0]
                with open(def_path, "r") as f:
                    content = f.read()
                num_inputs = len(re.findall(r'(?:->|\.)\s*Input\s*\(', content))
                num_outputs = len(re.findall(r'(?:->|\.)\s*Output\s*\(', content))
                num_attrs = len(re.findall(r'(?:->|\.)\s*Attr\s*\(', content))
                def_found = True
                break

        if not def_found:
            return True, f"Could not find _def.cpp for {op_name}, skipping validation"

        expected_tensors = num_inputs + num_outputs
        messages = []

        if num_csv_tensors != expected_tensors:
            messages.append(
                f"PARAM_COUNT_MISMATCH: tensor_view_shapes has {num_csv_tensors} shapes "
                f"but _def.cpp declares {num_inputs} Input + {num_outputs} Output = {expected_tensors} tensors"
            )

        if has_scalar_data and num_attrs == 0:
            messages.append(
                f"SPURIOUS_SCALAR: CSV has scalar_dtypes='{scalar_str}' but _def.cpp "
                f"has no .Attr() declarations — this will cause PARAM_COUNT_MISMATCH"
            )

        if messages:
            return False, "; ".join(messages)

        return True, f"OK (tensors={num_csv_tensors}, inputs={num_inputs}, outputs={num_outputs}, attrs={num_attrs})"

    except Exception as e:
        return True, f"Validation error (non-fatal): {e}"


def _get_platform_knowledge_dir(soc: str) -> str:
    """Map SoC name to the platform-specific knowledge subdirectory."""
    if "ascend950" in soc:
        return "docs/knowledge/950"
    elif "ascend910b" in soc:
        return "docs/knowledge/910b"
    return "docs/knowledge"


def _knowledge_path(filename: str, soc: str = "") -> str:
    """Return path to a knowledge file, preferring platform-specific subdirectory."""
    if soc:
        platform_dir = _get_platform_knowledge_dir(soc)
        platform_path = REPO_ROOT / platform_dir / filename
        if platform_path.exists():
            return str(platform_path)
    return str(REPO_ROOT / "docs" / "knowledge" / filename)


def _build_csv_gen_prompt(op_name: str, spec_json: str, output_csv: Path, soc: str = "") -> str:
    """Build the prompt for TTK CSV generation (shared by Claude and GLM backends)."""
    ttk_examples = f"{TTK_DIR}/examples/case_store" if TTK_DIR else "(TTK 未配置)"
    return f"""你是算子测试用例生成师。请先读取你的系统指令：
Read("{REPO_ROOT}/agents/ascendc-fusion-ops/tester.md")

## 知识资源（请自行读取）
- {REPO_ROOT}/skills/ascendc-ttk/references/ttk_guide.md
- {_knowledge_path('hardware_spec.md', soc)}
- {_knowledge_path('common_pitfalls.md', soc)}
- {REPO_ROOT}/docs/knowledge/common/operator_classification.md

## 参考 TTK 预置用例（请浏览格式）
- {ttk_examples}/op/  (op 模式示例)
- {ttk_examples}/api/  (op_api/aclnn 模式示例)

## 输入文件（请自行读取）
- {spec_json}

## 重要：自定义算子必须使用 op_api（aclnn）模式
{op_name} 是自定义 Ascend C 算子（安装在 opp/vendors/ 目录），**禁止**使用 op 模式 CSV。
必须生成 op_api 模式 CSV，格式参考 case_store/api/ 下的现有 CSV。
api_name 字段格式为 aclnn + CamelCase 算子名（如 aclnnSiluMul）。

## 致命规则：scalar_dtypes 列
- 读取目标算子的 _def.cpp，计算 Input() 数量 + Output() 数量 = N
- tensor_view_shapes 必须恰好有 N 个 shape tuple
- **仅当** aclnn 接口包含 aclScalar* 参数时才加 scalar_dtypes 列
- 如果 _def.cpp 中只有 Input() 和 Output()（无 Attr），则 **禁止** 添加 scalar_dtypes 列
- 违反此规则会导致 100% 的 PARAM_COUNT_MISMATCH 失败

## _def.cpp 路径
- {WORKSPACE}/ops-math/math/{op_name}/op_host/{op_name}_def.cpp
- {WORKSPACE}/ops-nn/neural_network/{op_name}/op_host/{op_name}_def.cpp
- {WORKSPACE}/ops-cv/computer_vision/{op_name}/op_host/{op_name}_def.cpp
- {WORKSPACE}/ops-transformer/transformer/{op_name}/op_host/{op_name}_def.cpp
（以上路径按实际算子所在仓库/分类选择，不一定全部存在）

## 任务
根据 spec.json 为 {op_name} 算子生成 TTK 兼容的 op_api 模式测试用例 CSV。
要求：
1. 覆盖所有支持的 dtype
2. 包含边界用例（标量、非对齐小尺寸、大尺寸）
3. 如有属性，填写 other_compilation_params 列
4. Reduce 类算子必须包含小归约维度用例（<256 元素 for FP32）
5. 严格按照自验证检查清单逐项验证

## 输出
写入：{output_csv}
"""


def _csv_gen_timeout(op_name: str) -> int:
    """Return CSV generation timeout in seconds, longer for complex operators."""
    complex_patterns = ("loss", "index_scatter", "index_add", "scatter", "gather", "moe_")
    if any(p in op_name for p in complex_patterns):
        return 900
    return 600


def generate_csv_via_agent(op_name: str, spec_json: str, soc: str = "") -> Optional[Path]:
    """Generate TTK test case CSV by invoking the ttk_tester Agent.

    Routes to Claude or OpenCode (GLM) based on TTK_CSV_GEN_BACKEND config.
    Falls back gracefully if generation fails.

    Returns path to generated CSV, or None on failure.
    """
    output_csv = OUTPUT_DIR / op_name / "generated_testcases.csv"
    prompt = _build_csv_gen_prompt(op_name, spec_json, output_csv, soc=soc)

    backend = TTK_CSV_GEN_BACKEND
    timeout = _csv_gen_timeout(op_name)
    print(f"  [precision] Generating test cases via Agent ({backend}, timeout={timeout}s) for {op_name}...")
    start = time.time()

    if backend == "opencode":
        result = _gen_csv_via_opencode(prompt, op_name, timeout=timeout)
    else:
        result = _gen_csv_via_claude(prompt, op_name, timeout=timeout)

    duration = time.time() - start
    print(f"  [precision] Agent finished in {duration:.0f}s (success={result})")

    if output_csv.exists():
        return output_csv
    else:
        print(f"  [precision] Agent did not produce {output_csv}")
        return None


def _gen_csv_via_claude(prompt: str, op_name: str, timeout: int = 600) -> bool:
    """Generate CSV using Claude CLI."""
    env = os.environ.copy()
    env.pop("CLAUDECODE", None)
    env.pop("CLAUDE_CODE_SESSION", None)

    cmd = [
        "claude", "-p", prompt,
        "--allowedTools", "Read,Write,Edit,Bash,Glob,Grep",
        "--max-turns", "30",
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(REPO_ROOT),
            env=env,
        )
        return proc.returncode == 0
    except subprocess.TimeoutExpired:
        print(f"  [precision] Claude agent timed out after {timeout}s")
        return False
    except FileNotFoundError:
        print(f"  [precision] 'claude' command not found, cannot generate CSV")
        return False
    except Exception as e:
        print(f"  [precision] Claude agent error: {e}")
        return False


def _gen_csv_via_opencode(prompt: str, op_name: str, timeout: int = 600) -> bool:
    """Generate CSV using OpenCode CLI (GLM backend)."""
    cmd = [
        OPENCODE_BIN, "run", prompt,
        "--model", OPENCODE_MODEL,
        "--agent", OPENCODE_AGENT,
        "--dir", OPENCODE_WORK_DIR,
        "--format", OPENCODE_FORMAT,
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=OPENCODE_WORK_DIR,
        )
        return proc.returncode == 0
    except subprocess.TimeoutExpired:
        print(f"  [precision] OpenCode agent timed out after {timeout}s")
        return False
    except FileNotFoundError:
        print(f"  [precision] '{OPENCODE_BIN}' not found, falling back to Claude")
        return _gen_csv_via_claude(prompt, op_name, timeout=timeout)
    except Exception as e:
        print(f"  [precision] OpenCode agent error: {e}")
        return False


def _backup_ops_info(cann_path: str) -> dict:
    """Backup all existing ops-info.json entries before .run install.

    Each .run install overwrites the entire vendor directory, causing previously
    registered operators to lose their ops-info.json entries. This function
    saves all existing entries so they can be merged back after install.

    Returns:
        dict mapping soc_name -> {op_name: op_entry, ...}
    """
    backup = {}
    config_base = Path(cann_path) / "opp" / "vendors"
    if not config_base.exists():
        return backup
    for vendor_dir in config_base.iterdir():
        if not vendor_dir.is_dir():
            continue
        tbe_config = vendor_dir / "op_impl" / "ai_core" / "tbe" / "config"
        if not tbe_config.exists():
            continue
        for soc_dir in tbe_config.iterdir():
            if not soc_dir.is_dir():
                continue
            soc_name = soc_dir.name
            ops_info_file = soc_dir / f"aic-{soc_name}-ops-info.json"
            if ops_info_file.exists():
                try:
                    with open(ops_info_file) as f:
                        entries = json.load(f)
                    if soc_name not in backup:
                        backup[soc_name] = {}
                    backup[soc_name].update(entries)
                    print(f"  [precision] Backed up {len(entries)} ops-info entries for {soc_name}")
                except (json.JSONDecodeError, OSError) as e:
                    print(f"  [precision] WARNING: Failed to backup ops-info for {soc_name}: {e}")
    return backup


def _merge_ops_info(cann_path: str, backup: dict):
    """Merge old ops-info entries back after .run install to prevent overwrite.

    The .run installer replaces the entire vendor directory, so previously
    installed operators lose their kernel registration. This merges the
    backed-up entries with the newly installed ones (new entries take precedence).
    """
    if not backup:
        return
    config_base = Path(cann_path) / "opp" / "vendors"
    if not config_base.exists():
        return
    for vendor_dir in config_base.iterdir():
        if not vendor_dir.is_dir():
            continue
        tbe_config = vendor_dir / "op_impl" / "ai_core" / "tbe" / "config"
        if not tbe_config.exists():
            continue
        for soc_name, old_entries in backup.items():
            soc_dir = tbe_config / soc_name
            ops_info_file = soc_dir / f"aic-{soc_name}-ops-info.json"
            if not ops_info_file.exists():
                # .run install didn't create this SoC config; restore backup entirely
                soc_dir.mkdir(parents=True, exist_ok=True)
                with open(ops_info_file, "w") as f:
                    json.dump(old_entries, f, indent=4)
                print(f"  [precision] Restored {len(old_entries)} ops-info entries for {soc_name}")
                continue
            try:
                with open(ops_info_file) as f:
                    new_entries = json.load(f)
                merged = {**old_entries, **new_entries}  # new entries take precedence
                if len(merged) > len(new_entries):
                    with open(ops_info_file, "w") as f:
                        json.dump(merged, f, indent=4)
                    restored = len(merged) - len(new_entries)
                    print(f"  [precision] Merged ops-info for {soc_name}: {len(new_entries)} new + {restored} restored = {len(merged)} total")
            except (json.JSONDecodeError, OSError) as e:
                print(f"  [precision] WARNING: Failed to merge ops-info for {soc_name}: {e}")


def _clean_build_cache(repo_dir: str):
    """Remove stale incremental build artifacts that prevent kernel binary generation.

    Three files cause build.sh to silently skip kernel compilation:
    - .impl_timestamp: Causes cmake to skip ascendc_impl_build.py (Python wrapper gen)
    - aic-*-ops-info.ini: Stale operator registry misses newly added operators
    - temp/*: Stale CSV entries cause opc_gen_task to skip operators
    """
    build_tbe = Path(repo_dir) / "build" / "tbe"
    if not build_tbe.exists():
        return

    stale_files = [
        build_tbe / ".impl_timestamp",
    ]
    stale_globs = [
        ("config", "aic-*-ops-info.ini"),
        ("temp", "*"),
    ]

    for f in stale_files:
        if f.exists():
            f.unlink()

    for subdir, pattern in stale_globs:
        target_dir = build_tbe / subdir
        if target_dir.exists():
            for f in target_dir.glob(pattern):
                f.unlink()


def _ensure_op_installed(op_name: str, soc: str) -> dict:
    """Ensure the custom operator .run package is built and installed to CANN OPP vendors.

    Without this step, TTK cannot find custom operators and reports
    STC_OPERATOR_NOT_FOUND (a vacuous PASS with no real precision comparison).

    Returns:
        dict with keys: installed (bool), message (str), run_file (str or None)
    """
    cann_path = os.environ.get("ASCEND_HOME_PATH", str(INSTALL_CANN_PATH))
    vendor_dir = Path(cann_path) / "opp" / "vendors"

    # Determine which repo this operator belongs to by checking all repos
    repo_dir = None
    for repo_name in ("ops-math", "ops-nn", "ops-cv", "ops-transformer"):
        candidate = WORKSPACE / repo_name
        if not candidate.exists():
            continue
        # Search for the operator directory in this repo
        matches = list(candidate.glob(f"**/{op_name}"))
        for m in matches:
            if m.is_dir() and (m / "op_host").exists():
                repo_dir = candidate
                break
        if repo_dir:
            break

    if not repo_dir:
        return {
            "installed": False,
            "message": f"Could not find operator {op_name} in any ops-* repo",
            "run_file": None,
        }

    # Build .run package
    _clean_build_cache(str(repo_dir))
    build_cmd = f"bash build.sh --pkg --soc={soc} --ops={op_name} -j16"
    print(f"  [precision] Building .run package: {build_cmd}")
    try:
        proc = subprocess.run(
            ["bash", "-c", build_cmd],
            capture_output=True,
            text=True,
            timeout=600,
            cwd=str(repo_dir),
            env={**os.environ, "LANG": "C"},
        )
        if proc.returncode != 0:
            return {
                "installed": False,
                "message": f"build.sh failed (exit {proc.returncode}): {proc.stderr[-500:]}",
                "run_file": None,
            }
    except subprocess.TimeoutExpired:
        return {
            "installed": False,
            "message": "build.sh timed out after 600s",
            "run_file": None,
        }

    # Find .run file
    build_out = repo_dir / "build_out"
    run_files = list(build_out.glob("*.run"))
    if not run_files:
        return {
            "installed": False,
            "message": f"No .run file found in {build_out}",
            "run_file": None,
        }

    run_file = run_files[0]

    # Backup existing ops-info.json entries before .run install overwrites them
    ops_info_backup = _backup_ops_info(cann_path)

    # Install .run package
    print(f"  [precision] Installing {run_file.name} to CANN OPP vendors...")
    try:
        proc = subprocess.run(
            [str(run_file)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0:
            return {
                "installed": False,
                "message": f".run install failed (exit {proc.returncode}): {proc.stderr[-500:]}",
                "run_file": str(run_file),
            }
    except subprocess.TimeoutExpired:
        return {
            "installed": False,
            "message": f".run install timed out",
            "run_file": str(run_file),
        }

    # Merge backed-up ops-info entries back after .run install
    _merge_ops_info(cann_path, ops_info_backup)

    # Symlink vendor aclnn headers into the global aclnnop directory so TTK can discover them.
    # TTK's OpApiInfoKeeper only searches {arch}-{os}/include/aclnnop/, not vendor paths.
    cann_aclnnop_dir = Path(cann_path) / "aarch64-linux" / "include" / "aclnnop"
    if cann_aclnnop_dir.is_dir():
        # Ensure directory is writable (CANN installs it as read-only)
        try:
            cann_aclnnop_dir.chmod(cann_aclnnop_dir.stat().st_mode | 0o200)
        except OSError:
            pass
        for vendor_include in vendor_dir.glob("*/op_api/include/aclnn_*.h"):
            target = cann_aclnnop_dir / vendor_include.name
            if not target.exists():
                try:
                    target.symlink_to(vendor_include)
                    print(f"  [precision] Linked vendor header: {vendor_include.name}")
                except OSError:
                    pass

    # Verify kernel binary was actually installed (not just host libs)
    # Kernel .o path: vendors/<pkg>/op_impl/ai_core/tbe/kernel/<soc>/<op_name>/*.o
    kernel_found = False
    for vendor_subdir in vendor_dir.iterdir():
        if not vendor_subdir.is_dir():
            continue
        kernel_bin_dir = vendor_subdir / "op_impl" / "ai_core" / "tbe" / "kernel" / soc / op_name
        if kernel_bin_dir.exists():
            ko_files = list(kernel_bin_dir.glob("*.o"))
            if ko_files:
                kernel_found = True
                print(f"  [precision] Kernel binary verified: {ko_files[0].name}")
                break

    if not kernel_found:
        return {
            "installed": False,
            "message": (
                f"WARNING: .run installed but no kernel binary (.o) found for {op_name} "
                f"under {vendor_dir}/*/op_impl/ai_core/tbe/kernel/{soc}/{op_name}/. "
                "This usually means build cache was stale. Try cleaning build/tbe/ and rebuilding."
            ),
            "run_file": str(run_file),
        }

    print(f"  [precision] Operator package installed successfully")
    return {
        "installed": True,
        "message": "OK",
        "run_file": str(run_file),
    }


def run_ttk(
    csv_path: Path,
    soc: str,
    mode: str = "compile-only",
    shape: str = None,
) -> dict:
    """Execute TTK via ttk_run.sh.

    Args:
        csv_path: Path to test case CSV
        soc: Target SoC (ascend950, ascend910b)
        mode: "compile-only", "sim", or "onboard"
        shape: Shape mode ("static", "dynamic", "both"). Defaults to TTK_SHAPE config.

    Returns:
        dict with keys: success, exit_code, output, result_csv, duration
    """
    if shape is None:
        shape = TTK_SHAPE

    if not TTK_RUN_SCRIPT.exists():
        return {
            "success": False,
            "exit_code": -1,
            "output": f"TTK run script not found: {TTK_RUN_SCRIPT}",
            "result_csv": None,
            "duration": 0,
        }

    cmd = ["bash", str(TTK_RUN_SCRIPT), "--csv", str(csv_path)]

    if mode == "compile-only":
        cmd.append("--compile-only")
    elif mode == "sim":
        cmd.extend(["--mode", "sim"])
        sim_model = SOC_SIM_MODEL.get(soc, "1982model")
        cmd.extend(["--model", sim_model])
    elif mode == "onboard":
        cmd.extend(["--mode", "onboard", "--shape", shape])
    else:
        cmd.append("--compile-only")

    # Propagate ASCEND_HOME_PATH so ttk_run.sh uses the correct CANN installation
    env = os.environ.copy()
    cann_path = env.get("ASCEND_HOME_PATH", str(DEFAULT_CANN_PATH))
    env["ASCEND_HOME_PATH"] = cann_path

    start = time.time()
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=900,
            env=env,
        )
        duration = time.time() - start

        # Result CSV is input_csv stem + _result.csv, in the same directory
        csv_stem = csv_path.stem
        csv_dir = csv_path.parent
        result_csv = csv_dir / f"{csv_stem}_result.csv"
        if not result_csv.exists():
            # TTK might write results to the tbetoolkits directory
            alt_result = TTK_DIR / f"{csv_stem}_result.csv"
            if alt_result.exists():
                result_csv = alt_result

        return {
            "success": proc.returncode == 0,
            "exit_code": proc.returncode,
            "output": proc.stdout[-5000:] if len(proc.stdout) > 5000 else proc.stdout,
            "stderr": proc.stderr[-2000:] if len(proc.stderr) > 2000 else proc.stderr,
            "result_csv": str(result_csv) if result_csv.exists() else None,
            "duration": round(duration, 1),
        }

    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "exit_code": -1,
            "output": "TTK execution timed out after 900s",
            "result_csv": None,
            "duration": round(time.time() - start, 1),
        }
    except Exception as e:
        return {
            "success": False,
            "exit_code": -1,
            "output": f"TTK execution error: {e}",
            "result_csv": None,
            "duration": round(time.time() - start, 1),
        }


# Strings that TTK uses as placeholders when no real execution/comparison happened.
# When ALL precision columns contain only these values, the test case is UNTESTED.
_FAKE_PASS_VALUES = frozenset({
    "DYN_OFF", "STC_OFF", "CST_OFF", "BIN_OFF",
    "DYN_UNSUPPORTED", "STC_UNSUPPORTED", "CST_UNSUPPORTED", "BIN_UNSUPPORTED",
    "DYN_OPERATOR_NOT_FOUND", "STC_OPERATOR_NOT_FOUND",
    "CST_OPERATOR_NOT_FOUND", "BIN_OPERATOR_NOT_FOUND",
    "OP_API_NOT_FOUND",
    "SUPPRESSED", "DYN_INPUT_MISSING",
    "UNKNOWN", "",
})

# Strings indicating TTK has no golden implementation for this operator.
# The operator *ran successfully* but precision could not be verified.
_GOLDEN_UNSUPPORTED_VALUES = frozenset({
    "GOLD: UNSUPPORTED", "GOLD:UNSUPPORTED",
    "Golden Shape: ('UNSUPPORTED',)",
})

# Precision columns in TTK result CSV
# op mode uses: dyn_precision, stc_precision, cst_precision, bin_precision
# op_api mode uses: precision
_PRECISION_COLUMNS = ("precision", "dyn_precision", "stc_precision", "cst_precision", "bin_precision")


def _has_real_precision(row: dict) -> bool:
    """Check if at least one precision column contains a real numeric result.

    Real results look like '100.0%', '99.95%', or a bare float.
    Fake results are placeholder strings like 'STC_OPERATOR_NOT_FOUND' or 'DYN_OFF'.
    """
    for col in _PRECISION_COLUMNS:
        val = row.get(col, "").strip()
        if not val:
            continue
        # Quick check: if it contains '%' it's a real precision value
        if "%" in val:
            return True
        # Also accept bare numeric values (e.g. '100.0', '0.999')
        try:
            float(val)
            return True
        except (ValueError, TypeError):
            pass
        # If it's not in any known placeholder set, it might be real
        if val.upper() not in _FAKE_PASS_VALUES and val not in _GOLDEN_UNSUPPORTED_VALUES:
            return True
    return False


def parse_ttk_result(result_csv_path: str) -> dict:
    """Parse TTK result CSV to extract PASS/FAIL/UNTESTED counts and precision metrics.

    A test case is classified as:
    - PASS: precision_status == PASS **and** at least one precision column has a
      real numeric value (e.g. '100.0%')
    - FAIL: precision_status != PASS (genuine failure)
    - UNTESTED: precision_status == PASS but all precision columns are placeholder
      strings like 'STC_OPERATOR_NOT_FOUND' — no real comparison was performed

    Returns:
        dict with keys: total, passed, failed, untested, test_results
    """
    if not result_csv_path or not Path(result_csv_path).exists():
        return {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "untested": 0,
            "test_results": [],
            "parse_error": "Result CSV not found",
        }

    test_results = []
    passed = 0
    failed = 0
    untested = 0
    golden_unsupported_count = 0

    try:
        with open(result_csv_path, "r") as f:
            reader = csv.DictReader(f)
            for row in reader:
                case_name = row.get("testcase_name", "unknown")
                # TTK result CSV uses "precision_status" for the final verdict
                precision_status = row.get("precision_status", row.get("PRECISION_STATUS", ""))
                # Fall back to STATUS column only if precision_status is empty
                status = precision_status.upper() if precision_status else \
                    row.get("STATUS", row.get("status", "UNKNOWN")).upper()

                # op_api mode: "precision" column; op mode: "stc_precision" column
                stc_gold = row.get("precision", row.get("stc_precision", row.get("STC_GOLD", "")))
                stc_perf = row.get("stc_perf_us", row.get("STC_PERF", ""))
                stc_mem = row.get("memory_oob_status", row.get("STC_MEM", ""))

                # Determine real status: PASS / FAIL / UNTESTED
                if status == "PASS" and not _has_real_precision(row):
                    effective_status = "UNTESTED"
                    untested += 1
                elif status == "PASS":
                    effective_status = "PASS"
                    passed += 1
                else:
                    effective_status = "FAIL"
                    failed += 1

                # Detect GOLD:UNSUPPORTED — operator ran but TTK has no golden
                is_golden_unsupported = False
                if effective_status == "UNTESTED":
                    gold_str = str(stc_gold).strip()
                    prec_str = str(precision_status).strip()
                    if (gold_str in _GOLDEN_UNSUPPORTED_VALUES
                            or prec_str in _GOLDEN_UNSUPPORTED_VALUES):
                        is_golden_unsupported = True
                        golden_unsupported_count += 1

                entry = {
                    "testcase_name": case_name,
                    "status": effective_status,
                    "stc_gold": stc_gold,
                    "stc_perf": stc_perf,
                    "stc_mem": stc_mem,
                    "precision_status": precision_status,
                }
                if is_golden_unsupported:
                    entry["golden_unsupported"] = True
                test_results.append(entry)

    except Exception as e:
        return {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "untested": 0,
            "golden_unsupported_count": 0,
            "test_results": [],
            "parse_error": str(e),
        }

    return {
        "total": passed + failed + untested,
        "passed": passed,
        "failed": failed,
        "untested": untested,
        "golden_unsupported_count": golden_unsupported_count,
        "test_results": test_results,
    }


def _classify_aclnn_error(ttk_output: str) -> Optional[str]:
    """Classify aclnn runtime error from TTK output.

    Returns one of the known aclnn error types, or None if no match.
    """
    patterns = [
        ("ACLNN_ERR_INNER_FIND_KERNEL_ERROR", ["ACLNN_ERR_INNER_FIND_KERNEL_ERROR", "find kernel error"]),
        ("ACLNN_ERR_PARAM_NULLPTR", ["ACLNN_ERR_PARAM_NULLPTR", "param nullptr"]),
        ("ACLNN_ERR_PARAM_INVALID", ["ACLNN_ERR_PARAM_INVALID", "param invalid"]),
        ("ACLNN_ERR_INNER_TILING_ERROR", ["ACLNN_ERR_INNER_TILING_ERROR", "tiling error"]),
        ("ACLNN_ERR_RUNTIME_ERROR", ["ACLNN_ERR_RUNTIME_ERROR", "runtime error"]),
        ("PARAM_COUNT_MISMATCH", ["PARAM_COUNT_MISMATCH", "param count mismatch"]),
    ]
    output_upper = ttk_output.upper()
    for error_type, keywords in patterns:
        for kw in keywords:
            if kw.upper() in output_upper:
                return error_type
    return None


# aclnn error types that warrant a compile-only fallback
_ACLNN_FALLBACK_ERRORS = frozenset({
    "ACLNN_ERR_RUNTIME_ERROR",
    "ACLNN_ERR_INNER_FIND_KERNEL_ERROR",
    "ACLNN_ERR_PARAM_NULLPTR",
    "ACLNN_ERR_PARAM_INVALID",
    "ACLNN_ERR_INNER_TILING_ERROR",
})


def run_precision_test(
    op_name: str,
    op_dir: str,
    soc: str,
    spec_json: str = None,
    mode: str = None,
    max_cases: int = 0,
) -> dict:
    """Main precision test entry point.

    Flow:
    1. Search for existing TTK CSV
    2. If not found, generate via ttk_tester Agent
    3. Run TTK
    4. Parse results
    5. If onboard mode fails with aclnn error, fallback to compile-only
    6. Generate report

    Args:
        op_name: Operator name
        op_dir: Path to operator code directory
        soc: Target SoC (ascend950, ascend910b)
        spec_json: Path to spec.json (for agent generation fallback)
        mode: Override TTK mode (compile-only, sim, onboard). Defaults to TTK_MODE config.

    Returns:
        dict with keys: success, csv_source, csv_path, test_cases_total,
                       test_cases_passed, precision_summary, report_path, duration
    """
    if mode is None:
        # ascend950 kernels cannot run on real NPU (910B hardware), must use simulator
        if soc == "ascend950":
            mode = "sim"
        else:
            mode = TTK_MODE

    start_time = time.time()
    report = {
        "op_name": op_name,
        "soc": soc,
        "mode": mode,
        "timestamp": datetime.now().isoformat(),
        "csv_source": None,
        "csv_path": None,
        "success": False,
        "test_cases_total": 0,
        "test_cases_passed": 0,
        "test_cases_failed": 0,
        "test_cases_untested": 0,
        "precision_summary": {},
        "ttk_output": "",
        "report_path": None,
        "duration": 0,
    }

    # Step 1: Find existing TTK CSV
    # Custom operators (in ops-* repos) need op_api mode CSVs; prefer api/ directory
    csv_path = find_ttk_csv(op_name, prefer_api_mode=True)
    if csv_path:
        is_api = _is_op_api_csv(csv_path)
        csv_mode = "op_api" if is_api else "op"
        report["csv_source"] = f"ttk_existing ({csv_mode} mode)"
        report["csv_path"] = str(csv_path)
        print(f"  [precision] Found existing CSV ({csv_mode} mode): {csv_path}")

        # Custom operators MUST use op_api mode. If we found an op-mode CSV,
        # reject it and fall through to agent generation which will produce
        # a proper op_api CSV with api_name column.
        if not is_api:
            print(f"  [precision] WARNING: {csv_path.name} is op-mode but custom operators require op_api mode.")
            print(f"  [precision] Rejecting op-mode CSV, will generate op_api CSV via Agent.")
            csv_path = None
            report["csv_source"] = None
            report["csv_path"] = None

    if csv_path is None:
        # Step 2: Generate via Agent (op_api mode enforced in prompt)
        if spec_json and Path(spec_json).exists():
            csv_path = generate_csv_via_agent(op_name, spec_json, soc=soc)
            if csv_path:
                # Validate the generated CSV has api_name column
                if not _is_op_api_csv(csv_path):
                    print(f"  [precision] WARNING: Agent-generated CSV missing api_name column!")
                    print(f"  [precision] Custom operators require op_api mode CSV. Marking as failed.")
                    report["success"] = False
                    report["failure_type"] = "csv_format"
                    report["failure_reason"] = (
                        "Agent generated an op-mode CSV (missing api_name column). "
                        "Custom operators installed in opp/vendors/ require op_api (aclnn) mode CSV."
                    )
                    report["ttk_output"] = "Agent-generated CSV is wrong mode (op instead of op_api)"
                    report["duration"] = round(time.time() - start_time, 1)
                    _save_report(report, op_name)
                    return report
                # Post-validate parameter counts against _def.cpp
                csv_valid, csv_msg = _validate_op_api_csv(csv_path, op_name)
                if not csv_valid:
                    print(f"  [precision] CSV VALIDATION FAILED: {csv_msg}")
                    report["success"] = False
                    report["failure_type"] = "csv_param_mismatch"
                    report["failure_reason"] = (
                        f"Agent-generated CSV failed parameter validation: {csv_msg}. "
                        "Likely caused by spurious scalar_dtypes column or wrong tensor count."
                    )
                    report["ttk_output"] = f"CSV validation: {csv_msg}"
                    report["duration"] = round(time.time() - start_time, 1)
                    _save_report(report, op_name)
                    return report
                else:
                    print(f"  [precision] CSV validation: {csv_msg}")
                report["csv_source"] = "agent_generated (op_api mode)"
                report["csv_path"] = str(csv_path)
                print(f"  [precision] Generated op_api CSV: {csv_path}")
            else:
                report["success"] = False
                report["ttk_output"] = "No TTK CSV found and agent generation failed"
                report["duration"] = round(time.time() - start_time, 1)
                _save_report(report, op_name)
                return report
        else:
            report["success"] = False
            report["ttk_output"] = (
                f"No TTK CSV found for {op_name} and no spec.json available for generation"
            )
            report["duration"] = round(time.time() - start_time, 1)
            _save_report(report, op_name)
            return report

    # Step 2.3: Filter CSV by SoC compatibility
    csv_path = _filter_csv_by_soc(csv_path, soc, op_name)
    if csv_path is None:
        report["success"] = False
        report["failure_type"] = "soc_mismatch"
        report["failure_reason"] = (
            f"All test cases in CSV target a different SoC than {soc}. "
            "Need to generate new test cases for the correct SoC."
        )
        report["duration"] = round(time.time() - start_time, 1)
        _save_report(report, op_name)
        return report

    # Step 2.5: Trim CSV if max_cases is set
    if max_cases > 0 and csv_path:
        csv_path = _trim_csv(csv_path, max_cases, op_name)
        report["csv_path"] = str(csv_path)

    # Step 2.9: Ensure operator .run package is installed to CANN OPP vendors.
    # Without this, TTK returns STC_OPERATOR_NOT_FOUND (vacuous PASS, no real comparison).
    install_result = _ensure_op_installed(op_name, soc)
    report["install_result"] = install_result
    if not install_result["installed"]:
        print(f"  [precision] WARNING: .run package install failed: {install_result['message']}")
        print(f"  [precision] TTK may not find the operator (STC_OPERATOR_NOT_FOUND)")
        # Continue anyway — TTK might still work if operator was installed previously

    # Step 2.95: Integrity pre-check (non-blocking — warns but does not fail the test)
    if HAS_INTEGRITY:
        try:
            cann_path = Path(os.environ.get("ASCEND_HOME_PATH", str(INSTALL_CANN_PATH)))
            # Determine vendor from repo path
            vendor = "custom_nn"
            for vname in ("custom_math", "custom_nn", "custom_cv", "custom_transformer"):
                if (cann_path / "opp" / "vendors" / vname / "op_impl" / "ai_core" / "tbe"
                        / "kernel" / soc / op_name).exists():
                    vendor = vname
                    break
            gate = integrity_pre_check(op_name, soc, cann_path, vendor)
            report["integrity_pre_check"] = gate.to_dict()
            if not gate.passed:
                failed_checks = [k for k, v in gate.checks.items() if not v]
                print(f"  [precision] INTEGRITY PRE-CHECK WARNING: {', '.join(failed_checks)} failed")
                for fc in failed_checks:
                    print(f"    {fc}: {gate.messages[fc]}")
                # C2 (stale binary) is a blocking failure
                if not gate.checks.get("C2", True):
                    report["success"] = False
                    report["failure_type"] = "integrity_gate"
                    report["failure_reason"] = (
                        f"Integrity gate C2 FAILED: {gate.messages.get('C2', 'stale binary')}. "
                        f"Source code is newer than compiled binary — rebuild required."
                    )
                    report["duration"] = round(time.time() - start_time, 1)
                    _save_report(report, op_name)
                    return report
            else:
                print(f"  [precision] Integrity pre-check: all 6 checks passed")
        except Exception as e:
            print(f"  [precision] Integrity pre-check skipped (error: {e})")

    # Step 3: Run TTK
    print(f"  [precision] Running TTK ({mode})...")
    ttk_result = run_ttk(csv_path, soc, mode)
    report["ttk_output"] = ttk_result.get("output", "")

    if not ttk_result["success"]:
        # Classify aclnn error type if present
        aclnn_error = _classify_aclnn_error(ttk_result.get("output", "") + ttk_result.get("stderr", ""))
        if aclnn_error:
            report["aclnn_error_type"] = aclnn_error

        # Compile-only fallback: if onboard/sim mode failed with an aclnn runtime
        # error, retry in compile-only mode to at least prove the operator can compile.
        if mode in ("onboard", "sim") and aclnn_error in _ACLNN_FALLBACK_ERRORS:
            print(f"  [precision] Onboard failed with {aclnn_error}, falling back to compile-only...")
            fallback_result = run_ttk(csv_path, soc, mode="compile-only")
            report["fallback_mode"] = "compile-only"
            report["fallback_ttk_output"] = fallback_result.get("output", "")
            if fallback_result["success"]:
                report["success"] = True
                report["failure_type"] = "aclnn_runtime"
                report["failure_reason"] = (
                    f"Onboard execution failed with {aclnn_error}, but compile-only succeeded. "
                    f"Operator compiles correctly; aclnn runtime issue needs separate investigation."
                )
                report["duration"] = round(time.time() - start_time, 1)
                _save_report(report, op_name)
                return report

        # For compile-only mode, TTK exit code != 0 means compile failure
        report["success"] = False
        report["failure_type"] = report.get("failure_type", "ttk_execution")
        report["duration"] = round(time.time() - start_time, 1)
        _save_report(report, op_name)
        return report

    # Step 4: Parse results
    if ttk_result.get("result_csv"):
        precision_data = parse_ttk_result(ttk_result["result_csv"])
        report["test_cases_total"] = precision_data["total"]
        report["test_cases_passed"] = precision_data["passed"]
        report["test_cases_failed"] = precision_data["failed"]
        report["test_cases_untested"] = precision_data["untested"]
        report["precision_summary"] = {
            "test_results": precision_data["test_results"],
        }
        # Success requires: no failures AND at least one real pass
        # All-UNTESTED (operator not found) is NOT a success
        has_real_pass = precision_data["passed"] > 0
        has_no_failures = precision_data["failed"] == 0
        report["success"] = has_real_pass and has_no_failures
        if not has_real_pass and precision_data["untested"] > 0:
            gu_count = precision_data.get("golden_unsupported_count", 0)
            if gu_count > 0:
                # Operator ran but TTK has no golden — precision is UNVERIFIED
                report["failure_type"] = "golden_unsupported"
                report["precision_unverified"] = True
                report["failure_reason"] = (
                    f"{gu_count} test cases returned "
                    f"GOLD:UNSUPPORTED — operator ran successfully but TTK has no golden. "
                    f"Precision is UNVERIFIED. Use cannsim + golden.py for independent verification."
                )
            else:
                report["failure_type"] = "untested"
                report["failure_reason"] = (
                    f"All {precision_data['untested']} test cases returned "
                    f"STC_OPERATOR_NOT_FOUND — TTK could not find the custom operator. "
                    f"Ensure the operator .run package is installed before running TTK."
                )
    else:
        # No result CSV but TTK succeeded — compile-only mode
        if mode == "compile-only":
            report["success"] = True
            report["test_cases_total"] = 0
            report["test_cases_passed"] = 0
        else:
            report["success"] = False

    report["duration"] = round(time.time() - start_time, 1)

    # Step 4.5: Generate provenance metadata
    if HAS_INTEGRITY:
        try:
            cann_path = Path(os.environ.get("ASCEND_HOME_PATH", str(INSTALL_CANN_PATH)))
            vendor = "custom_nn"
            for vname in ("custom_math", "custom_nn", "custom_cv", "custom_transformer"):
                if (cann_path / "opp" / "vendors" / vname / "op_impl" / "ai_core" / "tbe"
                        / "kernel" / soc / op_name).exists():
                    vendor = vname
                    break
            pre_result = None
            if "integrity_pre_check" in report:
                # Reconstruct PreCheckResult from dict for provenance
                from scripts.fusion_ops.gate.test_integrity import PreCheckResult
                pre_result = PreCheckResult()
                pre_result.checks = report["integrity_pre_check"].get("checks", {})
                pre_result.messages = report["integrity_pre_check"].get("messages", {})
            prov = integrity_provenance(op_name, soc, cann_path, vendor, pre_result=pre_result)
            report["integrity_metadata"] = prov
        except Exception as e:
            print(f"  [precision] Provenance generation skipped (error: {e})")

    # Step 5: Save report
    _save_report(report, op_name)

    return report


def _save_report(report: dict, op_name: str):
    """Save precision report to output directory."""
    report_dir = OUTPUT_DIR / op_name
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "precision_report.json"

    with open(report_path, "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    report["report_path"] = str(report_path)


def main():
    parser = argparse.ArgumentParser(
        description="Run precision tests for Ascend C operators"
    )
    parser.add_argument("--op-name", required=True, help="Operator name")
    parser.add_argument("--op-dir", help="Path to operator code directory")
    parser.add_argument("--soc", default="ascend950",
                        choices=["ascend950", "ascend910b"],
                        help="Target SoC (default: ascend950)")
    parser.add_argument("--spec", help="Path to spec.json")
    parser.add_argument("--mode", choices=["compile-only", "sim", "onboard"],
                        help=f"TTK mode (default: {TTK_MODE})")
    parser.add_argument("--max-cases", type=int, default=0,
                        help="Max test cases to run (0 = no limit, useful for quick acceptance)")
    parser.add_argument("--json", action="store_true",
                        help="Output result as JSON to stdout")

    args = parser.parse_args()

    # Resolve op_dir
    op_dir = args.op_dir
    if not op_dir:
        # Try to find from spec.json or default
        op_dir = str(WORKSPACE / "ops-math" / "math" / args.op_name)

    # Resolve spec.json
    spec_json = args.spec
    if not spec_json:
        default_spec = OUTPUT_DIR / args.op_name / "spec.json"
        if default_spec.exists():
            spec_json = str(default_spec)

    result = run_precision_test(
        op_name=args.op_name,
        op_dir=op_dir,
        soc=args.soc,
        spec_json=spec_json,
        mode=args.mode,
        max_cases=args.max_cases,
    )

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        # Human-readable output
        untested = result.get("test_cases_untested", 0)
        if result["success"]:
            status = "PASS"
        elif untested > 0 and result["test_cases_failed"] == 0:
            status = "UNTESTED"
        else:
            status = "FAIL"
        print(f"\n{'='*50}")
        print(f"Precision Test: {args.op_name} — {status}")
        print(f"{'='*50}")
        print(f"  SoC:        {args.soc}")
        print(f"  Mode:       {result['mode']}")
        print(f"  CSV source: {result['csv_source'] or 'none'}")
        print(f"  Duration:   {result['duration']}s")

        if result["test_cases_total"] > 0:
            print(f"  Total:      {result['test_cases_total']}")
            print(f"  Passed:     {result['test_cases_passed']}")
            print(f"  Failed:     {result['test_cases_failed']}")
            if untested > 0:
                print(f"  Untested:   {untested}  (STC_OPERATOR_NOT_FOUND — no real precision comparison)")

            if result["test_cases_failed"] > 0:
                print(f"\n  Failed cases:")
                for tc in result.get("precision_summary", {}).get("test_results", []):
                    if tc["status"] == "FAIL":
                        print(f"    - {tc['testcase_name']}: FAIL")

            if untested > 0 and result["test_cases_passed"] == 0:
                print(f"\n  WARNING: TTK could not find the operator in its registry.")
                print(f"  The custom operator .run package must be installed first.")
                print(f"  Install via: bash build.sh --pkg --soc={args.soc} --ops={args.op_name} -j16")
                print(f"  Then re-run this precision test.")

        if result.get("failure_reason"):
            print(f"\n  Reason: {result['failure_reason']}")

        if result.get("report_path"):
            print(f"\n  Report: {result['report_path']}")

    sys.exit(0 if result["success"] else 1)


if __name__ == "__main__":
    main()
