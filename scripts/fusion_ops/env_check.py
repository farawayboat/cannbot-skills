#!/usr/bin/env python3
"""环境预检脚本 — 编译前 Fail Fast 检查。

只检查 3 项编译必需条件，其余（cannsim、numpy/torch 等）推迟到各自 Step 执行前检查。
"""

import argparse
import os
import shutil
import sys
from pathlib import Path

from scripts.fusion_ops.config import cfg


CCEC_CANDIDATES = (
    ("ccec", "bin", "ccec"),
    ("compiler", "ccec", "bin", "ccec"),
    ("aarch64-linux", "bin", "ccec"),
    ("aarch64-linux", "ccec_compiler", "bin", "ccec"),
    ("tools", "ccec_compiler", "bin", "ccec"),
    ("tools", "bisheng_compiler", "bin", "ccec"),
)


def _candidate_cann_roots(cann_path: Path) -> list[Path]:
    """Return likely toolkit roots for a provided CANN path."""
    candidates: list[Path] = []
    seen: set[Path] = set()

    def add(path: Path) -> None:
        try:
            normalized = path.resolve()
        except OSError:
            normalized = path
        if normalized in seen:
            return
        seen.add(normalized)
        candidates.append(normalized)

    add(cann_path)

    nested_same_name = cann_path / cann_path.name
    if nested_same_name.is_dir():
        add(nested_same_name)

    latest = cann_path / "ascend-toolkit" / "latest"
    if latest.is_dir():
        add(latest)

    if cann_path.is_dir():
        for child in cann_path.glob("cann-*"):
            if child.is_dir():
                add(child)

    return candidates


def find_ccec_path(cann_root: str | Path) -> Path | None:
    """Return the first executable ccec path under a toolkit root."""
    root = Path(cann_root)
    for rel_parts in CCEC_CANDIDATES:
        candidate = root.joinpath(*rel_parts)
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    ccec_in_path = shutil.which("ccec")
    return Path(ccec_in_path) if ccec_in_path else None


def resolve_cann_root(cann_path: str | Path) -> Path:
    """Resolve wrapper directories like .../cann-9.0.0 to the actual toolkit root."""
    path = Path(cann_path).expanduser()
    if not path.is_dir():
        return path

    for candidate in _candidate_cann_roots(path):
        if find_ccec_path(candidate) is not None:
            return candidate
        if (candidate / "include").is_dir() and (candidate / "set_env.sh").exists():
            return candidate

    return path.resolve()


def check_ccec(cann_path: str) -> tuple[bool, str]:
    """检查 ASCEND_HOME_PATH 存在 + ccec 编译器可用。"""
    requested = Path(cann_path).expanduser()
    if not requested.is_dir():
        return False, f"ASCEND_HOME_PATH not found: {requested}"

    resolved_root = resolve_cann_root(requested)
    ccec_path = find_ccec_path(resolved_root)
    if ccec_path is not None:
        if resolved_root != requested.resolve():
            return True, f"cann: {resolved_root} (resolved from {requested}); ccec: {ccec_path}"
        return True, f"cann: {resolved_root}; ccec: {ccec_path}"
    return False, f"ccec not found under {resolved_root} or in PATH"


def check_repo(repo_path: str) -> tuple[bool, str]:
    """检查目标 ops-* 仓库目录存在且可写。"""
    if not os.path.isdir(repo_path):
        return False, f"repo not found: {repo_path}"
    if not os.access(repo_path, os.W_OK):
        return False, f"repo not writable: {repo_path}"
    return True, f"repo: {repo_path} (writable)"


def check_cmake() -> tuple[bool, str]:
    """检查 CMake 可用。"""
    cmake = shutil.which("cmake")
    if cmake:
        return True, f"cmake: {cmake}"
    return False, "cmake: not found"


def main():
    parser = argparse.ArgumentParser(description="环境预检（编译必需条件）")
    parser.add_argument("--cann-path", default=os.environ.get("ASCEND_HOME_PATH", ""),
                        help="ASCEND_HOME_PATH (default: $ASCEND_HOME_PATH)")
    parser.add_argument("--repo", required=True, help="目标 ops-* 仓库路径")
    args = parser.parse_args()

    cann_path = args.cann_path
    if not cann_path:
        # Try cfg.cann_home fallback
        default = str(cfg.cann_home)
        if os.path.isdir(default):
            cann_path = default
        else:
            print("FAIL  ASCEND_HOME_PATH not set and default not found")
            sys.exit(1)

    checks = [
        check_ccec(cann_path),
        check_repo(args.repo),
        check_cmake(),
    ]

    failed = False
    for passed, msg in checks:
        status = "PASS" if passed else "FAIL"
        print(f"{status}  {msg}")
        if not passed:
            failed = True

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
