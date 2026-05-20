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

import logging
import math
import os
import sys
import traceback
from pathlib import Path

import torch
import torch.nn as nn

from verification_ascendc import (
    _clone_value,
    _contains_int8_tensor,
    _find_model_class,
    _format_tensor_summary,
    _get_device,
    _load_module,
    _move_to_device,
    _normalize_output,
    _resolve_task_dir,
    _summarize_value,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


SCRIPT_DIR = Path(__file__).resolve().parent
WORKDIR = SCRIPT_DIR.parent

# Import shared utility functions from the canonical ops-lab tilelang verification module.
# Canonical source: ops-lab/tilelang-to-ascendc/skills/ascendc-tilelang-designer/scripts/verification_tilelang.py
_OPSLAB_TILELANG_SCRIPTS = (
    Path(__file__).resolve().parents[3]
    / "ops-lab"
    / "tilelang-to-ascendc"
    / "skills"
    / "ascendc-tilelang-designer"
    / "scripts"
)
if str(_OPSLAB_TILELANG_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_OPSLAB_TILELANG_SCRIPTS))

from verification_tilelang import (  # noqa: E402
    _tensor_diff_summary,
    _compare_values,
    _get_input_groups,
    _make_report,
    _run_comparisons,
)


def _run_verification(op: str):
    """Run verification for a TileLang operator.

    NOTE: This function follows the same structure as the canonical version in
    ops-lab/tilelang-to-ascendc/skills/ascendc-tilelang-designer/scripts/verification_tilelang.py,
    but uses WORKDIR-specific paths (model_new_tilelang.py discovery,
    sys.path management). The shared helper functions (_make_report,
    _get_input_groups, _run_comparisons, etc.) are imported from the ops-lab
    canonical module above.
    """
    report = _make_report(op)

    task_dir = _resolve_task_dir(op)
    ref_path = task_dir / "model.py"
    cand_path = task_dir / "model_new_tilelang.py"
    report["task_dir"] = str(task_dir)
    report["reference"] = str(ref_path)
    report["candidate"] = str(cand_path)

    if not ref_path.is_file():
        report["error"] = f"missing reference model: {ref_path}"
        return report
    if not cand_path.is_file():
        report["error"] = f"missing candidate model: {cand_path}"
        return report

    sys.path.insert(0, str(WORKDIR))
    try:
        ref_module = _load_module(ref_path, f"{op}_ref_model")
        cand_module = _load_module(cand_path, f"{op}_tilelang_model")

        ref_cls = _find_model_class(ref_module, "Model")
        cand_cls = _find_model_class(cand_module, "ModelNew")

        torch.manual_seed(0)
        init_inputs = getattr(ref_module, "get_init_inputs", lambda: [])()
        input_groups = _get_input_groups(ref_module)
        device = _get_device()

        ref_model = ref_cls(*_clone_value(init_inputs)).to(device).eval()
        cand_model = cand_cls(*_clone_value(init_inputs)).to(device).eval()

        all_ok, comparisons, input_summaries = _run_comparisons(
            ref_model, cand_model, input_groups, device, report)

        report["inputs"] = input_summaries
        report["comparisons"] = comparisons
        report["comparison"] = "\n".join(comparisons)
        report["ok"] = all_ok
        return report
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        if os.environ.get("VERIFICATION_TILELANG_DEBUG") == "1":
            raise
        report["traceback"] = traceback.format_exc()
        return report
    finally:
        if str(WORKDIR) in sys.path:
            sys.path.remove(str(WORKDIR))


def verify(op: str) -> bool:
    return _run_verification(op)["ok"]


def _print_report(report):
    status = "PASS" if report["ok"] else "FAIL"
    lines = []
    lines.append("=" * 72)
    lines.append("TileLang Verification Report")
    lines.append("=" * 72)
    lines.append(f"Status    : {status}")
    lines.append(f"Operator  : {report['op']}")
    lines.append(f"Device    : {report['device']}")
    lines.append(f"Task Dir  : {report['task_dir']}")
    lines.append(f"Reference : {report['reference']}")
    lines.append(f"Candidate : {report['candidate']}")
    if report["atol"] == 1.5:
        lines.append(f"Tolerance : atol={report['atol']}")
    else:
        lines.append(f"Tolerance : atol={report['atol']}, rtol={report['rtol']}")

    if report["inputs"]:
        lines.append("-" * 72)
        lines.append("Inputs")
        lines.append("-" * 72)
        for line in report["inputs"]:
            lines.append(line)

    lines.append("-" * 72)
    lines.append("Comparison")
    lines.append("-" * 72)
    if report["comparison"]:
        lines.append(report["comparison"])
    elif report["error"]:
        lines.append(report["error"])
    else:
        lines.append("No comparison information available")

    if report["error"] and os.environ.get("VERIFICATION_TILELANG_DEBUG") == "1":
        lines.append("-" * 72)
        lines.append("Traceback")
        lines.append("-" * 72)
        lines.append(report.get("traceback", ""))

    lines.append("-" * 72)
    lines.append(f"Result: {'pass' if report['ok'] else 'fail'}")

    logger.info("\n".join(lines))


def main():
    if len(sys.argv) != 2:
        logger.error("Usage: python utils/verification_tilelang.py <op>")
        logger.error("Result: fail")
        raise SystemExit(1)

    report = _run_verification(sys.argv[1])
    _print_report(report)
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
