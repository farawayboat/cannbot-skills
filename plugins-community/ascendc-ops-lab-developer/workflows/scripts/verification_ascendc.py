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
import os
import sys
import traceback
from pathlib import Path

import torch

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


SCRIPT_DIR = Path(__file__).resolve().parent
WORKDIR = SCRIPT_DIR.parent

# ---------------------------------------------------------------------------
# 从 ops-lab 规范模块导入共享工具函数
# Canonical source: ops-lab/tilelang-to-ascendc/skills/ascendc-performance-analyzer/script/performance.py
# ---------------------------------------------------------------------------
_OPSLAB_PERF_SCRIPTS = (
    Path(__file__).resolve().parents[3]
    / "ops-lab"
    / "tilelang-to-ascendc"
    / "skills"
    / "ascendc-performance-analyzer"
    / "script"
)
if str(_OPSLAB_PERF_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_OPSLAB_PERF_SCRIPTS))

from performance import (  # noqa: E402
    _load_module,
    _find_model_class,
    _clone_value,
    _move_to_device,
    _get_device,
)

# Import shared precision/comparison functions from ops-lab canonical module.
# Canonical source: ops-lab/tilelang-to-ascendc/skills/ascendc-translator/scripts/verification_ascendc.py
_OPSLAB_ASCENDC_SCRIPTS = (
    Path(__file__).resolve().parents[3]
    / "ops-lab"
    / "tilelang-to-ascendc"
    / "skills"
    / "ascendc-translator"
    / "scripts"
)
if str(_OPSLAB_ASCENDC_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_OPSLAB_ASCENDC_SCRIPTS))

from verification_ascendc import (  # noqa: E402
    PRECISION_THRESHOLDS,
    INT_LSB_TOLERANCE,
    _normalize_output,
    _contains_int8_tensor,
    _get_threshold_for_tensor,
    _find_first_mismatch as _first_mismatch_str,
    _get_input_groups,
    _format_tensor_summary,
)


# ---------------------------------------------------------------------------
# 精度对比标准（参考 精度对比方法.md）
# PRECISION_THRESHOLDS 和 INT_LSB_TOLERANCE 从 ops-lab canonical 模块导入
# ---------------------------------------------------------------------------


def _compute_relative_error(actual: torch.Tensor, golden: torch.Tensor,
                            threshold: float, eps: float,
                            agg_fn) -> float:
    """Compute relative error with the given aggregation function.

    rel_error = agg_fn(|actual - golden| / (|golden| + eps))

    对于绝对误差已经小于阈值的元素，相对误差直接视为 0，
    避免因 golden 值极小导致相对误差被不合理放大。
    """
    diff = (actual - golden).abs()
    rel = diff / (golden.abs() + eps)
    # 绝对误差已在阈值内的元素，不计入相对误差
    rel = torch.where(diff < threshold * 1e-3, 0.0, rel)
    if rel.numel() == 0:
        return 0.0
    return float(agg_fn(rel).item())


def _compute_mere(actual: torch.Tensor, golden: torch.Tensor, threshold: float, eps: float = 1e-7) -> float:
    """计算平均相对误差 (Mean Relative Error)."""
    return _compute_relative_error(actual, golden, threshold, eps, torch.mean)


def _compute_mare(actual: torch.Tensor, golden: torch.Tensor, threshold: float, eps: float = 1e-7) -> float:
    """计算最大相对误差 (Max Relative Error)."""
    return _compute_relative_error(actual, golden, threshold, eps, torch.max)


def _check_precision_mere_mare(actual: torch.Tensor, golden: torch.Tensor) -> tuple:
    """根据《精度对比方法.md》判定数值精度是否通过.

    通过标准:
        MERE < Threshold 且 MARE < 10 * Threshold

    Returns:
        (passed: bool, mere: float, mare: float, threshold: float, mare_threshold: float)
    """
    threshold = _get_threshold_for_tensor(golden)
    mare_threshold = 10 * threshold

    # NaN 处理：两者都为 NaN 的位置视为匹配并过滤；仅一方为 NaN 直接判定失败
    actual_nan = torch.isnan(actual)
    golden_nan = torch.isnan(golden)
    if (actual_nan ^ golden_nan).any():
        return False, float('inf'), float('inf'), threshold, mare_threshold

    # Inf 处理：两者都为 Inf 且同号的位置视为匹配并过滤；仅一方为 Inf 或符号不同直接判定失败
    actual_inf = torch.isinf(actual)
    golden_inf = torch.isinf(golden)
    if (actual_inf ^ golden_inf).any():
        return False, float('inf'), float('inf'), threshold, mare_threshold
    if actual_inf.any():
        actual_sign = torch.sign(actual[actual_inf])
        golden_sign = torch.sign(golden[actual_inf])
        if not torch.equal(actual_sign, golden_sign):
            return False, float('inf'), float('inf'), threshold, mare_threshold

    valid_mask = ~(actual_nan | actual_inf)
    if valid_mask.any():
        actual_valid = actual[valid_mask]
        golden_valid = golden[valid_mask]
    else:
        # 所有元素均为双 NaN 或双 Inf
        return True, 0.0, 0.0, threshold, mare_threshold

    mere = _compute_mere(actual_valid, golden_valid, threshold)
    mare = _compute_mare(actual_valid, golden_valid, threshold)

    passed = mere < threshold and mare < mare_threshold
    return passed, mere, mare, threshold, mare_threshold


def _complex_tensor_diff_summary(lhs: torch.Tensor, rhs: torch.Tensor):
    """Compute diff summary for complex tensors."""
    passed_r, mere_r, mare_r, thr_r, mthr_r = _check_precision_mere_mare(rhs.real, lhs.real)
    passed_i, mere_i, mare_i, thr_i, mthr_i = _check_precision_mere_mare(rhs.imag, lhs.imag)
    lhs_fp = torch.view_as_real(lhs).to(torch.float32)
    rhs_fp = torch.view_as_real(rhs).to(torch.float32)
    diff = (lhs_fp - rhs_fp).abs()
    max_abs = diff.max().item() if diff.numel() else 0.0
    mean_abs = diff.mean().item() if diff.numel() else 0.0
    return (
        f"dtype(ref={lhs.dtype}, cand={rhs.dtype}), "
        f"max_abs_diff={max_abs:.6g}, mean_abs_diff={mean_abs:.6g}, "
        f"MERE(real={mere_r:.6g}, imag={mere_i:.6g}), "
        f"MARE(real={mare_r:.6g}, imag={mare_i:.6g}), "
        f"threshold={thr_r:.6g}, mare_threshold={mthr_r:.6g}, "
        f"passed_real={passed_r}, passed_imag={passed_i}"
    )


def _float_tensor_diff_summary(lhs: torch.Tensor, rhs: torch.Tensor):
    """Compute diff summary for floating-point tensors."""
    lhs_fp = torch.nan_to_num(lhs.to(torch.float32))
    rhs_fp = torch.nan_to_num(rhs.to(torch.float32))
    diff = (lhs_fp - rhs_fp).abs()
    both_inf_mask = torch.isinf(lhs_fp) & torch.isinf(rhs_fp) & (torch.sign(lhs_fp) == torch.sign(rhs_fp))
    diff[both_inf_mask] = 0.0
    max_abs = diff.max().item() if diff.numel() else 0.0
    mean_abs = diff.mean().item() if diff.numel() else 0.0
    passed, mere, mare, threshold, mare_threshold = _check_precision_mere_mare(rhs, lhs)
    return (
        f"dtype(ref={lhs.dtype}, cand={rhs.dtype}), "
        f"max_abs_diff={max_abs:.6g}, mean_abs_diff={mean_abs:.6g}, "
        f"MERE={mere:.6g}, MARE={mare:.6g}, "
        f"threshold={threshold:.6g}, mare_threshold={mare_threshold:.6g}, "
        f"passed={passed}"
    )


def _int_tensor_diff_summary(lhs: torch.Tensor, rhs: torch.Tensor):
    """Compute diff summary for integer tensors."""
    lhs_i32 = lhs.to(torch.int32)
    rhs_i32 = rhs.to(torch.int32)
    delta = rhs_i32 - lhs_i32
    abs_diff = delta.abs()
    total = lhs.numel()
    max_abs = abs_diff.max().item() if abs_diff.numel() else 0
    mean_abs = abs_diff.float().mean().item() if abs_diff.numel() else 0.0
    mismatch_mask = delta != 0
    mismatch_count = mismatch_mask.sum().item() if delta.numel() else 0
    mismatch_ratio = (mismatch_count / total) if total else 0.0
    cand_gt_ref = ((delta > 0) & mismatch_mask).sum().item() if delta.numel() else 0
    cand_lt_ref = ((delta < 0) & mismatch_mask).sum().item() if delta.numel() else 0
    first_mismatch = _first_mismatch_str(lhs, rhs, mismatch_mask)
    return (
        f"dtype(ref={lhs.dtype}, cand={rhs.dtype}), "
        f"unequal_elements={mismatch_count}, mismatch_ratio={mismatch_ratio:.6%}, "
        f"max_abs_diff={max_abs}, mean_abs_diff={mean_abs:.6g}, "
        f"cand_gt_ref={cand_gt_ref}, cand_lt_ref={cand_lt_ref}"
        f"{first_mismatch}"
    )


def _tensor_diff_summary(lhs: torch.Tensor, rhs: torch.Tensor):
    if lhs.shape != rhs.shape:
        return f"shape mismatch: ref={tuple(lhs.shape)}, cand={tuple(rhs.shape)}"

    if lhs.is_complex() or rhs.is_complex():
        return _complex_tensor_diff_summary(lhs, rhs)

    if torch.is_floating_point(lhs) or torch.is_floating_point(rhs):
        return _float_tensor_diff_summary(lhs, rhs)

    return _int_tensor_diff_summary(lhs, rhs)


def _compare_sequence(lhs, rhs, path: str, seq_type):
    """Compare two sequences (list or tuple) recursively."""
    type_name = "list" if seq_type is list else "tuple"
    if len(lhs) != len(rhs):
        return False, f"{path}: {type_name} length mismatch: ref={len(lhs)}, cand={len(rhs)}"
    for index, (a, b) in enumerate(zip(lhs, rhs)):
        ok, message = _compare_values(a, b, f"{path}[{index}]")
        if not ok:
            return False, message
    return True, f"{path}: matched"


def _compare_tensors(lhs, rhs, path):
    """Compare two tensors using MERE/MARE precision standards."""
    if lhs.shape != rhs.shape:
        return False, f"{path}: shape mismatch: ref={tuple(lhs.shape)}, cand={tuple(rhs.shape)}"

    needs_numeric_check = (
        torch.is_floating_point(lhs)
        or torch.is_floating_point(rhs)
        or lhs.is_complex()
        or rhs.is_complex()
    )
    if not needs_numeric_check:
        tol = INT_LSB_TOLERANCE.get(lhs.dtype) if lhs.dtype == rhs.dtype else None
        if tol is not None:
            diff = (rhs.to(torch.int32) - lhs.to(torch.int32)).abs()
            max_abs = diff.max().item() if diff.numel() else 0
            if max_abs <= tol:
                return True, (
                    f"{path}: matched within ±{tol} LSB "
                    f"(max_abs_diff={max_abs}, dtype={lhs.dtype})"
                )
            return False, f"{path}: {_tensor_diff_summary(lhs, rhs)}"
        if torch.equal(lhs, rhs):
            return True, f"{path}: matched"
        return False, f"{path}: {_tensor_diff_summary(lhs, rhs)}"

    if lhs.is_complex() or rhs.is_complex():
        real_passed, real_mere, real_mare, real_thr, real_mthr = _check_precision_mere_mare(rhs.real, lhs.real)
        imag_passed, imag_mere, imag_mare, imag_thr, imag_mthr = _check_precision_mere_mare(rhs.imag, lhs.imag)
        passed = real_passed and imag_passed
        if passed:
            return True, (
                f"{path}: matched, "
                f"MERE(real={real_mere:.6g}, imag={imag_mere:.6g}), "
                f"MARE(real={real_mare:.6g}, imag={imag_mare:.6g}), "
                f"threshold={real_thr:.6g}, mare_threshold={real_mthr:.6g}"
            )
        return False, f"{path}: {_tensor_diff_summary(lhs, rhs)}"

    passed, mere, mare, threshold, mare_threshold = _check_precision_mere_mare(rhs, lhs)
    if passed:
        return True, (
            f"{path}: matched, "
            f"MERE={mere:.6g}, MARE={mare:.6g}, "
            f"threshold={threshold:.6g}, mare_threshold={mare_threshold:.6g}"
        )
    return False, f"{path}: {_tensor_diff_summary(lhs, rhs)}"


def _compare_values(lhs, rhs, path: str = "output"):
    """递归比较两个值，对 Tensor 使用 MERE/MARE 精度标准。"""
    if type(lhs) is not type(rhs):
        return False, f"{path}: type mismatch: ref={type(lhs).__name__}, cand={type(rhs).__name__}"

    if isinstance(lhs, torch.Tensor):
        return _compare_tensors(lhs, rhs, path)

    if isinstance(lhs, (list, tuple)):
        return _compare_sequence(lhs, rhs, path, type(lhs))

    if isinstance(lhs, dict):
        if lhs.keys() != rhs.keys():
            return False, f"{path}: dict keys mismatch: ref={sorted(lhs.keys())}, cand={sorted(rhs.keys())}"
        for key in lhs:
            ok, message = _compare_values(lhs[key], rhs[key], f"{path}.{key}")
            if not ok:
                return False, message
        return True, f"{path}: matched"

    if lhs == rhs:
        return True, f"{path}: matched"
    return False, f"{path}: value mismatch: ref={lhs}, cand={rhs}"


def _resolve_task_dir(op: str) -> Path:
    # NOTE: Uses local WORKDIR (workflows/), differs from
    # ops-lab/performance.py's WORKDIR. Cannot be shared via import because
    # WORKDIR is module-specific.
    op_path = Path(op)
    if op_path.is_dir():
        return op_path.resolve()

    direct = WORKDIR / op
    if direct.is_dir():
        return direct

    raise FileNotFoundError(f"Cannot find task directory for op '{op}'")


def _summarize_sequence(value, name: str, seq_type):
    """Summarize a list or tuple value recursively."""
    type_name = "list" if seq_type is list else "tuple"
    lines = [f"{name}: {type_name}[{len(value)}]"]
    for index, item in enumerate(value):
        lines.extend(_summarize_value(item, f"{name}[{index}]"))
    return lines


def _summarize_value(value, name: str):
    if isinstance(value, torch.Tensor):
        return [f"{name}: {_format_tensor_summary(value)}"]
    if isinstance(value, (list, tuple)):
        return _summarize_sequence(value, name, type(value))
    if isinstance(value, dict):
        lines = [f"{name}: dict[{len(value)}]"]
        for key, item in value.items():
            lines.extend(_summarize_value(item, f"{name}.{key}"))
        return lines
    return [f"{name}: {type(value).__name__}({value})"]


def _setup_paths(kernel_build_dir):
    """Set up sys.path for model imports and return paths that were inserted."""
    inserted_paths = []
    paths_to_add = [str(WORKDIR)]
    if kernel_build_dir.is_dir():
        paths_to_add.append(str(kernel_build_dir))
    else:
        import warnings
        warnings.warn(
            f"{kernel_build_dir} not found; assuming model_new_ascendc.py handles its own import path.",
            UserWarning,
            stacklevel=2,
        )
    for p in paths_to_add:
        if p not in sys.path:
            sys.path.insert(0, p)
            inserted_paths.append(p)
    return inserted_paths


def _load_and_compare_models(ref_path, cand_path, op, device):
    """Load reference and candidate models and compare outputs."""
    ref_module = _load_module(ref_path, f"{op}_ref_model")
    cand_module = _load_module(cand_path, f"{op}_ascendc_model")

    ref_cls = _find_model_class(ref_module, "Model")
    cand_cls = _find_model_class(cand_module, "ModelNew")

    torch.manual_seed(0)
    if hasattr(cand_module, "get_init_inputs"):
        init_inputs = cand_module.get_init_inputs()
    else:
        init_inputs = getattr(ref_module, "get_init_inputs", lambda: [])()
    input_groups = _get_input_groups(ref_module)

    ref_model = ref_cls(*_clone_value(init_inputs)).to(device).eval()
    cand_model = cand_cls(*_clone_value(init_inputs)).to(device).eval()
    all_ok = True
    comparisons = []
    input_summaries = []
    for index, inputs in enumerate(input_groups):
        ref_inputs = _move_to_device(_clone_value(inputs), device)
        cand_inputs = _move_to_device(_clone_value(inputs), device)
        input_summaries.extend(_summarize_value(ref_inputs, f"inputs[{index}]"))

        with torch.no_grad():
            ref_out = ref_model(*ref_inputs)
            cand_out = cand_model(*cand_inputs)

        if hasattr(ref_model, "postprocess_output"):
            ref_out = ref_model.postprocess_output(ref_out, inputs)
            cand_out = ref_model.postprocess_output(cand_out, inputs)

        ref_out = _normalize_output(ref_out)
        cand_out = _normalize_output(cand_out)

        ok, comparison = _compare_values(
            ref_out,
            cand_out,
            path=f"output[{index}]",
        )
        comparisons.append(f"case[{index}]: {comparison}")
        all_ok = all_ok and ok

    return all_ok, comparisons, input_summaries


def _run_verification(op: str):
    report = {
        "op": op,
        "ok": False,
        "device": str(_get_device()),
        "task_dir": "",
        "reference": "",
        "candidate": "",
        "kernel_build_dir": "",
        "inputs": [],
        "comparisons": [],
        "comparison": "",
        "error": "",
    }

    task_dir = _resolve_task_dir(op)
    ref_path = task_dir / "model.py"
    cand_path = task_dir / "model_new_ascendc.py"
    kernel_build_dir = task_dir / "kernel" / "build"
    report["task_dir"] = str(task_dir)
    report["reference"] = str(ref_path)
    report["candidate"] = str(cand_path)
    report["kernel_build_dir"] = str(kernel_build_dir)

    if not ref_path.is_file():
        report["error"] = f"missing reference model: {ref_path}"
        return report
    if not cand_path.is_file():
        report["error"] = f"missing candidate model: {cand_path}"
        return report

    inserted_paths = _setup_paths(kernel_build_dir)

    try:
        all_ok, comparisons, input_summaries = _load_and_compare_models(
            ref_path, cand_path, op, _get_device())
        report["inputs"] = input_summaries
        report["comparisons"] = comparisons
        report["comparison"] = "\n".join(comparisons)
        report["ok"] = all_ok
        return report
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        if os.environ.get("VERIFICATION_ASCENDC_DEBUG") == "1":
            raise
        report["traceback"] = traceback.format_exc()
        return report
    finally:
        for p in inserted_paths:
            if p in sys.path:
                sys.path.remove(p)


def verify(op: str) -> bool:
    return _run_verification(op)["ok"]


def _print_report(report):
    status = "PASS" if report["ok"] else "FAIL"
    lines = []
    lines.append("=" * 72)
    lines.append("AscendC Verification Report")
    lines.append("=" * 72)
    lines.append(f"Status    : {status}")
    lines.append(f"Operator  : {report['op']}")
    lines.append(f"Device    : {report['device']}")
    lines.append(f"Task Dir  : {report['task_dir']}")
    lines.append(f"Reference : {report['reference']}")
    lines.append(f"Candidate : {report['candidate']}")
    lines.append(f"Kernel    : {report['kernel_build_dir']}")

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

    if report["error"] and os.environ.get("VERIFICATION_ASCENDC_DEBUG") == "1":
        lines.append("-" * 72)
        lines.append("Traceback")
        lines.append("-" * 72)
        lines.append(report.get("traceback", ""))

    lines.append("-" * 72)
    lines.append(f"Result: {'pass' if report['ok'] else 'fail'}")

    logger.info("\n".join(lines))


def main():
    if len(sys.argv) != 2:
        logger.error("Usage: python utils/verification_ascendc.py <op>")
        logger.error("Result: fail")
        raise SystemExit(1)

    report = _run_verification(sys.argv[1])
    _print_report(report)
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
