#!/usr/bin/env python3
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
import argparse
import logging
import os
import shutil
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


SCRIPT_DIR = Path(__file__).resolve().parent
WORKDIR = SCRIPT_DIR.parent

# Import shared functions from ops-lab build_ascendc.py
_OPSLAB_SCRIPTS = (
    Path(__file__).resolve().parents[4]
    / "ops-lab"
    / "tilelang-to-ascendc"
    / "skills"
    / "ascendc-translator"
    / "scripts"
)
if str(_OPSLAB_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_OPSLAB_SCRIPTS))

from build_ascendc import (  # noqa: E402
    _detect_ascend_path,
    _find_kernel_sources,
    _extract_pybind_module_name,
    _format_cmake_list,
    _generate_cmakelists,
    _run,
    BuildConfig,
)


def _resolve_task_dir(op: str) -> Path:
    """Resolve task directory, using local WORKDIR (not ops-lab's)."""
    op_path = Path(op)
    if op_path.is_dir():
        return op_path.resolve()

    direct = WORKDIR / op
    if direct.is_dir():
        return direct

    raise FileNotFoundError(f"Cannot find task directory for op '{op}'")


def build(task: str, soc_version: str, build_type: str, clean: bool) -> Path:
    task_dir = _resolve_task_dir(task)
    kernel_dir = task_dir / "kernel"
    pybind_path = kernel_dir / "pybind11.cpp"
    if not kernel_dir.is_dir():
        raise FileNotFoundError(f"Kernel directory not found: {kernel_dir}")
    if not pybind_path.is_file():
        raise FileNotFoundError(f"Missing pybind11 entry: {pybind_path}")

    sources = _find_kernel_sources(kernel_dir)
    module_name = _extract_pybind_module_name(pybind_path)
    build_dir = kernel_dir / "build"
    cmake_dir = build_dir / "_autogen_cmake"
    ascend_path = _detect_ascend_path()

    if clean and build_dir.exists():
        shutil.rmtree(build_dir)

    cmake_dir.mkdir(parents=True, exist_ok=True)
    cmakelists_path = cmake_dir / "CMakeLists.txt"
    cmakelists_path.write_text(
        _generate_cmakelists(
            BuildConfig(
                kernel_dir=kernel_dir,
                build_dir=build_dir,
                module_name=module_name,
                sources=sources,
                ascend_path=ascend_path,
                entry_path=pybind_path,
            ),
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["ASCEND_HOME_PATH"] = str(ascend_path)
    cmake_configure = [
        "cmake",
        "-S",
        str(cmake_dir),
        "-B",
        str(build_dir),
        f"-DSOC_VERSION={soc_version}",
        f"-DASCEND_CANN_PACKAGE_PATH={ascend_path}",
        f"-DCMAKE_BUILD_TYPE={build_type}",
    ]
    cmake_build = ["cmake", "--build", str(build_dir), "-j"]

    _run(cmake_configure, cwd=task_dir, env=env)
    _run(cmake_build, cwd=task_dir, env=env)
    return build_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Build AscendC kernels for a task without task-local run.sh")
    parser.add_argument("task", help="Task directory name or path")
    parser.add_argument("-v", "--soc-version", default="Ascend910B2", help="Ascend SoC version")
    parser.add_argument("--build-type", default="Debug", help="CMake build type")
    parser.add_argument("--clean", action="store_true", help="Remove kernel/build before configuring")
    args = parser.parse_args()

    build_dir = build(
        task=args.task,
        soc_version=args.soc_version,
        build_type=args.build_type,
        clean=args.clean,
    )
    logger.info("[build_ascendc] Build completed: %s", build_dir)


if __name__ == "__main__":
    main()
