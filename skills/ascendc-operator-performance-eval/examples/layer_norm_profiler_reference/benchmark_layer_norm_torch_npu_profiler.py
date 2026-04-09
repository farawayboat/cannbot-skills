#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Licensed under the CANN Open Software License Agreement Version 2.0.
"""Layer Norm 性能对比：工程 torch.ops.npu.layer_norm（ascend_kernel） vs
同设备上 torch.nn.functional.layer_norm（原生 dispatch）。

采集必须使用 torch_npu.profiler；warmup/active 固定为 5/5（技能 ascendc-operator-performance-eval）。
仅输出 Markdown 报告，不写 *_profiler_results.json。
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timezone
from typing import List, Optional

import torch
import torch_npu

from layer_norm_profiler_common import (
    PROFILER_SCHEDULE_ACTIVE,
    PROFILER_SCHEDULE_WARMUP,
    default_case_file,
    default_trace_root,
    load_cases,
    render_layer_norm_comparison_report_md,
    run_layer_norm_profiler_cases,
)

_LOG = logging.getLogger(__name__)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Layer Norm：工程 layer_norm vs F.layer_norm（torch_npu.profiler，warmup/active=5）"
        )
    )
    parser.add_argument("--case-file", default=None, help="用例 JSONL（仅 .jsonl）")
    parser.add_argument(
        "--trace-root",
        default=None,
        help="tensorboard_trace_handler 根目录（默认: 本 test/profiler_trace）",
    )
    parser.add_argument("--device", default="npu:0")
    parser.add_argument("--wait", type=int, default=0)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument(
        "--divisor-mode",
        choices=("active_steps", "active_only"),
        default="active_steps",
        help="sum(Total Time) 的除数：active_steps=active×repeat；active_only=仅 active",
    )
    parser.add_argument("--only-case", type=int, default=None)
    parser.add_argument("--report-md", default=None)
    return parser.parse_args()


def _require_npu() -> None:
    if not torch.npu.is_available():
        _LOG.error("NPU 不可用")
        sys.exit(2)


def _resolve_case_indices(
    all_cases: list, only_case: Optional[int]
) -> Optional[List[int]]:
    if only_case is None:
        return None
    if only_case < 0 or only_case >= len(all_cases):
        _LOG.error("--only-case out of range")
        sys.exit(2)
    return [only_case]


def _run_benchmark(args: argparse.Namespace) -> str:
    case_file = args.case_file or default_case_file()
    if not os.path.isfile(case_file):
        _LOG.error("case file not found: %s", case_file)
        sys.exit(2)

    all_cases = load_cases(case_file)
    if not all_cases:
        _LOG.error("no cases loaded")
        sys.exit(2)

    idxs = _resolve_case_indices(all_cases, args.only_case)
    trace_root = args.trace_root or default_trace_root()
    device = torch.device(args.device)
    div = (
        PROFILER_SCHEDULE_ACTIVE * args.repeat
        if args.divisor_mode == "active_steps"
        else PROFILER_SCHEDULE_ACTIVE
    )
    n = len(idxs) if idxs is not None else len(all_cases)
    _LOG.info("cases=%s case_file=%s", n, case_file)
    _LOG.info(
        "schedule wait=%s warmup=%s active=%s repeat=%s divisor_mode=%s -> /%s",
        args.wait,
        PROFILER_SCHEDULE_WARMUP,
        PROFILER_SCHEDULE_ACTIVE,
        args.repeat,
        args.divisor_mode,
        div,
    )

    results = run_layer_norm_profiler_cases(
        all_cases=all_cases,
        case_indices=idxs,
        device=device,
        trace_root=trace_root,
        trace_subdir="layer_norm_torch_npu",
        modes=["custom", "native"],
        load_ascend_kernel=True,
        wait=args.wait,
        warmup=PROFILER_SCHEDULE_WARMUP,
        active=PROFILER_SCHEDULE_ACTIVE,
        repeat=args.repeat,
        divisor_mode=args.divisor_mode,
    )

    here = os.path.dirname(os.path.abspath(__file__))
    md_path = args.report_md or os.path.join(here, "layer_norm_torch_npu_profiler_report.md")
    base_out = os.path.join(trace_root, "layer_norm_torch_npu")
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    md_body = render_layer_norm_comparison_report_md(
        title="Layer Norm torch_npu.profiler 性能对比",
        generated_at=generated_at,
        case_file=os.path.abspath(case_file),
        trace_root=os.path.abspath(base_out),
        div=float(div),
        divisor_mode=args.divisor_mode,
        results=results,
    )
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_body)

    _LOG.info("wrote %s", md_path)
    return md_path


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = _parse_args()
    _require_npu()
    _run_benchmark(args)


if __name__ == "__main__":
    main()
