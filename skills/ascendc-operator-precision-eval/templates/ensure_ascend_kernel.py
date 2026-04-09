# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Licensed under the CANN Open Software License Agreement Version 2.0.
"""Shared bootstrap: import ascend_kernel or load built .so from project tree."""

from __future__ import annotations

import glob
import os

import torch


def ensure_ascend_kernel_loaded() -> None:
    try:
        import ascend_kernel  # noqa: F401
    except ImportError as exc:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = script_dir
        for _ in range(5):
            if os.path.exists(os.path.join(project_root, "build.sh")):
                break
            project_root = os.path.dirname(project_root)
        lib_pattern = os.path.join(
            project_root, "python/ascend_kernel/ascend_kernel/lib/*.so"
        )
        lib_files = glob.glob(lib_pattern)
        if lib_files:
            torch.ops.load_library(lib_files[0])
        else:
            raise ImportError(
                "Could not find ascend_kernel library"
            ) from exc
