#!/usr/bin/env python3
"""Compile-test an operator using build.sh.

Handles operators in test-output/ by temporarily copying them to the target repo,
running build.sh, and cleaning up after.

Usage:
    python scripts/gate/compile_test.py <op_dir> --soc ascend950
    python scripts/gate/compile_test.py <op_dir> --soc ascend910b --json
    python scripts/gate/compile_test.py test-output/ops-math/math/my_op --soc ascend950

The script:
  1. Detects target repo from op_dir path
  2. Runs validate_op.py v2 (abort on errors)
  3. Copies op to repo if in test-output/
  4. Runs build.sh --pkg --soc=<soc> --ops=<op_name> -j16
  5. Parses compiler output for errors/warnings
  6. Cleans up temp files
  7. Outputs structured JSON report
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from scripts.fusion_ops.gate.build_verify import verify_build

from scripts.fusion_ops.config import cfg

AGENT_DIR = cfg.project_root
WORKSPACE = cfg.workspace_root
VALIDATE_SCRIPT = cfg.project_root / "scripts" / "validate_op.py"


def detect_repo_and_category(op_dir: str) -> tuple:
    """Detect repo name and category path from the op directory.

    Returns:
        (repo_name, category_path, op_name, is_test_output)
        category_path is relative to repo, e.g. "math" or "activation"
    """
    p = os.path.abspath(op_dir)
    op_name = os.path.basename(p.rstrip("/"))

    # Check if it's in test-output/
    test_output_match = re.search(
        r"test-output/(ops-(?:math|nn|cv|transformer))/(.+?)/" + re.escape(op_name) + r"/?$",
        p,
    )
    if test_output_match:
        repo = test_output_match.group(1)
        category = test_output_match.group(2)
        return repo, category, op_name, True

    # Check if directly in a repo
    for repo in ("ops-math", "ops-nn", "ops-cv", "ops-transformer"):
        repo_prefix = f"/{repo}/"
        if repo_prefix in p:
            # Extract category between repo and op_name
            idx = p.index(repo_prefix) + len(repo_prefix)
            remainder = p[idx:].rstrip("/")
            parts = remainder.split("/")
            if len(parts) >= 2:
                # last part is op_name, everything before is category path
                category = "/".join(parts[:-1])
                return repo, category, op_name, False
            elif len(parts) == 1:
                return repo, "", op_name, False

    return None, None, op_name, False


def run_auto_fix(op_dir: str) -> dict:
    """Run validate_op.py --auto-fix to repair deterministic errors before compilation."""
    try:
        proc = subprocess.run(
            [sys.executable, str(VALIDATE_SCRIPT), op_dir, "--auto-fix", "--json"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        result = json.loads(proc.stdout)
        return result.get("auto_fix", {"fix_count": 0, "fixes_applied": []})
    except (subprocess.TimeoutExpired, json.JSONDecodeError, Exception):
        return {"fix_count": 0, "fixes_applied": []}


def run_validation(op_dir: str) -> dict:
    """Run validate_op.py and return results."""
    try:
        proc = subprocess.run(
            [sys.executable, str(VALIDATE_SCRIPT), op_dir, "--json"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return json.loads(proc.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, Exception) as e:
        return {"valid": False, "error_count": 1, "issues": [
            {"severity": "error", "check": "validation_failed", "message": str(e)}
        ]}


def copy_to_repo(op_dir: str, repo: str, category: str, op_name: str) -> str:
    """Copy operator from test-output to repo directory. Returns target path."""
    target = WORKSPACE / repo / category / op_name
    if target.exists():
        raise RuntimeError(
            f"Target directory already exists: {target}. "
            "Will not overwrite existing operators."
        )
    shutil.copytree(op_dir, str(target))
    return str(target)


def cleanup_from_repo(repo: str, category: str, op_name: str):
    """Remove temporary operator copy from repo."""
    target = WORKSPACE / repo / category / op_name
    if target.exists():
        shutil.rmtree(str(target))


def check_category_cmake(repo: str, category: str):
    """Check if the category CMakeLists.txt includes our op via glob or add_subdirectory."""
    cat_cmake = WORKSPACE / repo / category / "CMakeLists.txt"
    if not cat_cmake.exists():
        return False, f"Category CMakeLists.txt not found: {cat_cmake}"

    content = cat_cmake.read_text(encoding="utf-8", errors="replace")
    # Most ops-nn categories use file(GLOB) auto-discovery
    if "file(GLOB" in content or "GLOB" in content:
        return True, "Category uses GLOB auto-discovery"
    return True, "Category CMakeLists.txt exists"


def _clean_line(line: str) -> str:
    """Remove timestamp prefixes like [2026-03-02 12:03:05] from build output lines.

    Handles repeated timestamps (e.g. '[ts] [ts] /path').
    """
    return re.sub(r"^(\[\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\]\s*)+", "", line)


def _categorize_error(message: str) -> str:
    """Extract a dedup key from an error message.

    Groups errors by root cause so template instantiation duplicates merge.
    """
    m = re.search(r"no member named '(\w+)'", message)
    if m:
        return f"no_member:{m.group(1)}"
    m = re.search(r"no matching function for call to '(\w+)'", message)
    if m:
        return f"no_matching_function:{m.group(1)}"
    m = re.search(r"'(\w+)' was not declared", message)
    if m:
        return f"undeclared:{m.group(1)}"
    m = re.search(r"use of undeclared identifier '(\w+)'", message)
    if m:
        return f"undeclared:{m.group(1)}"
    m = re.search(r"cannot convert '(.+?)' to '(.+?)'", message)
    if m:
        return f"type_mismatch:{m.group(2)}"
    m = re.search(r"too (few|many) arguments", message)
    if m:
        return f"arg_count:{m.group(1)}"
    m = re.search(r"redefinition of '(\w+)'", message)
    if m:
        return f"redefinition:{m.group(1)}"
    # Fallback: use first 80 chars of message
    return f"other:{message[:80]}"


def parse_compiler_errors(output: str) -> tuple:
    """Parse ccec and g++ compiler output for errors and warnings.

    Each error/warning entry collects trailing note: and caret (^~~~) lines
    for full diagnostic context.

    Returns:
        (errors: list[dict], warnings: list[dict])
    """
    errors = []
    warnings = []

    lines = output.split("\n")
    diag_re = re.compile(r"^(.+?):(\d+):(\d+):\s+(error|warning):\s+(.+)$")
    note_re = re.compile(r"^(.+?):(\d+):(\d+):\s+note:\s+(.+)$")
    caret_re = re.compile(r"^\s*[\^~]+\s*$")

    i = 0
    while i < len(lines):
        cleaned = _clean_line(lines[i])
        m = diag_re.match(cleaned)
        if not m:
            i += 1
            continue

        entry = {
            "file": m.group(1),
            "line": int(m.group(2)),
            "col": int(m.group(3)),
            "message": m.group(5).strip(),
            "notes": [],
            "category": _categorize_error(m.group(5).strip()),
        }
        severity = m.group(4)
        i += 1

        # Collect trailing note:/caret/source-context lines.
        # Compiler output interleaves: error → source → caret → note → signature → caret → note...
        # We skip source/caret lines between diagnostics but cap skips to avoid eating
        # unrelated build output.
        skipped = 0
        max_skip = 3  # max consecutive non-diagnostic lines to skip
        while i < len(lines):
            cl = _clean_line(lines[i])
            nm = note_re.match(cl)
            if nm:
                entry["notes"].append(nm.group(4).strip())
                i += 1
                skipped = 0  # reset skip counter after finding a note
                continue
            if caret_re.match(cl):
                i += 1
                skipped = 0
                continue
            # Source context lines between diagnostics (function signatures, source code)
            if cl and not diag_re.match(cl) and skipped < max_skip:
                skipped += 1
                i += 1
                continue
            break

        if severity == "error":
            errors.append(entry)
        else:
            warnings.append(entry)

    # CMake errors
    for m in re.finditer(r"^CMake Error.*?:\s*(.+)$", output, re.MULTILINE):
        errors.append({
            "file": "CMakeLists.txt", "line": 0, "col": 0,
            "message": m.group(1).strip(),
            "notes": [], "category": "cmake",
        })

    # Linker errors
    for m in re.finditer(r"^.*?undefined reference to .(.+?)..*$", output, re.MULTILINE):
        errors.append({
            "file": "linker", "line": 0, "col": 0,
            "message": f"undefined reference to {m.group(1)}",
            "notes": [], "category": f"linker:{m.group(1)}",
        })

    return errors, warnings


def group_compile_errors(errors: list, max_groups: int = 10) -> list:
    """Deduplicate and group compile errors by root cause.

    Template instantiations produce many duplicate errors from the same source line.
    Groups by (file basename, category) and merges notes.

    Returns list of grouped error dicts with added 'count' field.
    """
    from collections import OrderedDict

    groups = OrderedDict()
    for e in errors:
        # Clean timestamp from file path (old logs may have baked-in timestamps)
        clean_file = _clean_line(e.get("file", "?"))
        basename = os.path.basename(clean_file)
        # Compute category from message if not present (old-format errors)
        cat = e.get("category") or _categorize_error(e.get("message", ""))
        key = (basename, cat)
        if key not in groups:
            groups[key] = {
                "file": clean_file,
                "line": e["line"],
                "col": e["col"],
                "message": e["message"],
                "notes": list(e.get("notes", [])),
                "category": cat,
                "count": 1,
            }
        else:
            groups[key]["count"] += 1
            # Merge any new notes not already present
            existing_notes = set(groups[key]["notes"])
            for note in e.get("notes", []):
                if note not in existing_notes:
                    groups[key]["notes"].append(note)
                    existing_notes.add(note)

    result = list(groups.values())
    # Sort: most frequent first, then by file/line
    result.sort(key=lambda x: (-x["count"], x["file"], x["line"]))
    return result[:max_groups]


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


def _ensure_ci_yaml_registration(repo: str, soc: str, op_name: str):
    """Ensure operator is listed in CI operator list YAML before build.

    The build system validates operators against
    scripts/ci/<soc>/ops_<repo>_operator_list.yaml.
    Missing entries cause 'does not configed op' errors.

    This is a safety net — driver/main.py also does this, but compile_test.py
    may be called independently.
    """
    repo_key = repo.replace("-", "_")
    yaml_path = WORKSPACE / repo / "scripts" / "ci" / soc / f"ops_{repo_key}_operator_list.yaml"
    if not yaml_path.exists():
        return

    content = yaml_path.read_text(encoding="utf-8")
    entry = f"  - {op_name}"

    if entry in content.split("\n"):
        return

    # Append under the last operator_group
    lines = content.rstrip("\n").split("\n")
    lines.append(entry)
    yaml_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_build(repo: str, soc: str, op_name: str, jobs: int = 16) -> dict:
    """Run build.sh and return results."""
    repo_dir = WORKSPACE / repo
    build_cmd = (
        f"bash build.sh --pkg --soc={soc} --ops={op_name} -j{jobs}"
    )

    _clean_build_cache(str(repo_dir))

    start = time.time()
    try:
        proc = subprocess.run(
            ["bash", "-c", build_cmd],
            capture_output=True,
            text=True,
            timeout=600,  # 10 minutes max
            cwd=str(repo_dir),
            env={**os.environ, "LANG": "C"},
        )
        elapsed = time.time() - start

        combined_output = proc.stdout + "\n" + proc.stderr
        comp_errors, comp_warnings = parse_compiler_errors(combined_output)

        # Fallback: check if Python wrapper was generated
        dynamic_py = repo_dir / "build" / "tbe" / "dynamic" / f"{op_name}.py"
        if not dynamic_py.exists() and proc.returncode == 0:
            # Try manual trigger of ascendc_impl_build.py
            impl_build = repo_dir / "scripts" / "util" / "ascendc_impl_build.py"
            ini_file = repo_dir / "build" / "tbe" / "config" / f"aic-{soc}-ops-info.ini"
            if impl_build.exists() and ini_file.exists():
                rebuild_cmd = (
                    f"{sys.executable} {impl_build} {ini_file} "
                    f"{repo_dir / 'build' / 'tbe'}"
                )
                subprocess.run(
                    ["bash", "-c", rebuild_cmd],
                    capture_output=True, text=True, timeout=60,
                    cwd=str(repo_dir),
                )

        return {
            "compile_status": "success" if proc.returncode == 0 else "failed",
            "return_code": proc.returncode,
            "errors": comp_errors,
            "warnings": comp_warnings,
            "time_seconds": round(elapsed, 1),
            "stdout_tail": proc.stdout[-6000:] if len(proc.stdout) > 6000 else proc.stdout,
            "stderr_tail": proc.stderr[-6000:] if len(proc.stderr) > 6000 else proc.stderr,
        }
    except subprocess.TimeoutExpired:
        elapsed = time.time() - start
        return {
            "compile_status": "timeout",
            "return_code": -1,
            "errors": [{"file": "build.sh", "line": 0, "col": 0, "message": "Build timed out after 600s"}],
            "warnings": [],
            "time_seconds": round(elapsed, 1),
            "stdout_tail": "",
            "stderr_tail": "",
        }
    except Exception as e:
        elapsed = time.time() - start
        return {
            "compile_status": "error",
            "return_code": -1,
            "errors": [{"file": "build.sh", "line": 0, "col": 0, "message": str(e)}],
            "warnings": [],
            "time_seconds": round(elapsed, 1),
            "stdout_tail": "",
            "stderr_tail": "",
        }


def compile_test(op_dir: str, soc: str, jobs: int = 16, skip_validation: bool = False) -> dict:
    """Full compile test pipeline.

    Returns structured result dict.
    """
    op_dir = os.path.abspath(op_dir)
    repo, category, op_name, is_test_output = detect_repo_and_category(op_dir)

    result = {
        "op_name": op_name,
        "op_dir": op_dir,
        "repo": repo,
        "category": category,
        "soc": soc,
        "is_test_output": is_test_output,
        "validation": None,
        "compile": None,
    }

    if not repo:
        result["compile"] = {
            "compile_status": "error",
            "errors": [{"file": "", "line": 0, "col": 0,
                        "message": f"Cannot determine repo from path: {op_dir}"}],
            "warnings": [],
            "time_seconds": 0,
        }
        return result

    # Step 0: Auto-fix deterministic errors
    if not skip_validation:
        auto_fix_result = run_auto_fix(op_dir)
        result["auto_fix"] = auto_fix_result

    # Step 1: Validation
    if not skip_validation:
        validation = run_validation(op_dir)
        result["validation"] = validation
        if validation.get("error_count", 0) > 0:
            result["compile"] = {
                "compile_status": "skipped",
                "errors": [{"file": "", "line": 0, "col": 0,
                            "message": "Validation errors found, skipping compilation"}],
                "warnings": [],
                "time_seconds": 0,
            }
            return result

    # Step 2: Copy if test-output
    target_dir = None
    try:
        if is_test_output:
            # Check category cmake
            cmake_ok, cmake_msg = check_category_cmake(repo, category)
            if not cmake_ok:
                result["compile"] = {
                    "compile_status": "error",
                    "errors": [{"file": "CMakeLists.txt", "line": 0, "col": 0,
                                "message": cmake_msg}],
                    "warnings": [],
                    "time_seconds": 0,
                }
                return result

            target_dir = copy_to_repo(op_dir, repo, category, op_name)

        # Step 2b: Ensure CI YAML registration
        _ensure_ci_yaml_registration(repo, soc, op_name)

        # Step 3: Build
        result["compile"] = run_build(repo, soc, op_name, jobs)

        # Step 3b: Four-layer post-build verification
        if result["compile"]["compile_status"] == "success":
            build_output = (
                result["compile"].get("stdout_tail", "")
                + "\n"
                + result["compile"].get("stderr_tail", "")
            )
            bv = verify_build(
                op_name=op_name,
                soc=soc,
                repo=str(WORKSPACE / repo),
                build_output=build_output,
            )
            result["build_verification"] = bv.to_dict()

            if not bv.kernel_compiled:
                result["compile"]["warnings"].append({
                    "file": "kernel_binary",
                    "line": 0,
                    "col": 0,
                    "message": (
                        f"Post-build verification: kernel binary missing. "
                        f"{bv.details}"
                    ),
                })
            if bv.opc_failures:
                result["compile"]["warnings"].append({
                    "file": "opc",
                    "line": 0,
                    "col": 0,
                    "message": (
                        f"Post-build verification: OPC failures detected. "
                        f"{'; '.join(bv.opc_failures[:3])}"
                    ),
                })

    finally:
        # Step 4: Cleanup
        if is_test_output and target_dir:
            cleanup_from_repo(repo, category, op_name)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Compile-test an operator using build.sh"
    )
    parser.add_argument("op_dir", help="Path to operator directory")
    parser.add_argument("--soc", required=True, help="Target SoC (e.g., ascend950, ascend910b)")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("-j", "--jobs", type=int, default=16, help="Parallel jobs (default: 16)")
    parser.add_argument("--skip-validation", action="store_true", help="Skip validate_op.py check")

    args = parser.parse_args()

    result = compile_test(args.op_dir, args.soc, args.jobs, args.skip_validation)

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        # Pretty print
        status = result["compile"]["compile_status"] if result["compile"] else "unknown"
        print(f"\nCompile Test: {result['op_name']} [{status.upper()}]")
        print(f"  Repo: {result['repo']}")
        print(f"  SoC: {result['soc']}")
        if result["compile"]:
            print(f"  Time: {result['compile'].get('time_seconds', 0)}s")
            if result["compile"]["errors"]:
                print(f"\n  Errors ({len(result['compile']['errors'])}):")
                for e in result["compile"]["errors"][:10]:  # show first 10
                    print(f"    {e['file']}:{e['line']}: {e['message']}")
            if result["compile"]["warnings"]:
                print(f"\n  Warnings ({len(result['compile']['warnings'])}):")
                for w in result["compile"]["warnings"][:5]:  # show first 5
                    print(f"    {w['file']}:{w['line']}: {w['message']}")
        print()

    compile_result = result.get("compile", {})
    sys.exit(0 if compile_result.get("compile_status") == "success" else 1)


if __name__ == "__main__":
    main()
