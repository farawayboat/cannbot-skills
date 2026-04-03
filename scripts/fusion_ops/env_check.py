#!/usr/bin/env python3
"""环境预检脚本 — 编译前 Fail Fast 检查。

只检查 3 项编译必需条件，其余（cannsim、numpy/torch 等）推迟到各自 Step 执行前检查。
"""

import argparse
import os
import shutil
import sys

from scripts.fusion_ops.config import cfg


def check_ccec(cann_path: str) -> tuple[bool, str]:
    """检查 ASCEND_HOME_PATH 存在 + ccec 编译器可用。"""
    if not os.path.isdir(cann_path):
        return False, f"ASCEND_HOME_PATH not found: {cann_path}"
    ccec_candidates = [
        os.path.join(cann_path, "ccec", "bin", "ccec"),
        os.path.join(cann_path, "compiler", "ccec", "bin", "ccec"),
    ]
    for ccec in ccec_candidates:
        if os.path.isfile(ccec) and os.access(ccec, os.X_OK):
            return True, f"ccec: {ccec}"
    # Fallback: check PATH
    ccec_in_path = shutil.which("ccec")
    if ccec_in_path:
        return True, f"ccec: {ccec_in_path} (from PATH)"
    return False, f"ccec not found under {cann_path} or in PATH"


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
