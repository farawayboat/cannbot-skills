#!/usr/bin/python3
# coding=utf-8
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
# [MODIFY N3] bf16 matmul 精度校验：MERE/MARE 双门
#   - MERE (Max Element-wise Relative Error) < 0.00781 (spec.yaml rtol)
#     近零保护：当 |golden| < atol 时改用绝对误差判定，避免相对误差放大
#   - MARE (Max Aggregate Relative Error) < 0.0781  (spec.yaml atol × 10)
#   - 近零容差 atol = 0.00781 (spec.yaml atol)
# ----------------------------------------------------------------------------------------------------------

import sys

import numpy as np
import torch

# spec.yaml numerical_tolerance: bfloat16 {rtol: 7.81e-03, atol: 7.81e-03, metric: max_relative}
MERE_THRESHOLD = 7.81e-3   # 逐元素最大相对误差门限 (rtol)
MARE_THRESHOLD = 7.81e-2   # 聚合最大相对误差门限 (atol × 10)
ATOL_THRESHOLD = 7.81e-3   # 近零绝对容差 (atol)；当 |golden| < atol 时改用绝对误差判定

DATA_TYPE = np.uint16

FULL_TENSOR_PRINT_MAX_ELEMENTS = 1024
CORNER_ROWS = 4
CORNER_COLS = 4


def _compute_mere(g: torch.Tensor, p: torch.Tensor, atol: float, rtol: float) -> float:
    """Compute MERE with near-zero protection.
    For |golden| >= atol: use relative error (|diff|/|golden|)
    For |golden| < atol: use absolute error / atol (normalized), always < 1 if abs_diff < atol
    """
    abs_err = (p - g).abs()
    denom = g.abs().clamp_min(atol)  # near-zero protection: floor denominator at atol
    rel_err = abs_err / denom
    return rel_err.max().item()


def _print_large_tensor_summary(golden_tensor: torch.Tensor, npu_output_tensor: torch.Tensor, m: int, n: int) -> None:
    g = golden_tensor.float()
    p = npu_output_tensor.float()
    diff = p - g
    abs_err = diff.abs()
    denom = g.abs().clamp_min(ATOL_THRESHOLD)
    rel_err = abs_err / denom

    numel = m * n

    # MERE: 逐元素最大相对误差（近零保护）
    mere = _compute_mere(g, p, ATOL_THRESHOLD, MERE_THRESHOLD)
    # MARE: 聚合相对误差
    mare = (abs_err.sum().item() / g.abs().sum().item()) if g.abs().sum().item() > 0 else 0.0

    # Raw stats (no near-zero protection, for reference)
    raw_rel_err = abs_err / g.abs().clamp_min(1e-8)

    print(f"\n[verify] shape=({m}, {n}), elements={numel} - MERE/MARE dual gate (with near-zero protection)")
    print(
        f"  abs_err: max={abs_err.max().item():.6e}, mean={abs_err.mean().item():.6e}, "
        f"rmse={(diff.pow(2).mean().sqrt()).item():.6e}"
    )
    print(f"  raw rel_err (no protection): max={raw_rel_err.max().item():.6e}")
    print(f"  MERE (near-zero protected) = {mere:.6e}  (threshold: {MERE_THRESHOLD:.6e})  → {'PASS' if mere < MERE_THRESHOLD else 'FAIL'}")
    print(f"  MARE = {mare:.6e}  (threshold: {MARE_THRESHOLD:.6e})  → {'PASS' if mare < MARE_THRESHOLD else 'FAIL'}")

    # Near-zero statistics
    near_zero_mask = g.abs() < ATOL_THRESHOLD
    if near_zero_mask.any():
        nz_abs_err = abs_err[near_zero_mask].max().item()
        print(f"  near-zero (|golden| < {ATOL_THRESHOLD:.6e}): count={near_zero_mask.sum().item()}, max_abs_err={nz_abs_err:.6e} → {'PASS' if nz_abs_err < ATOL_THRESHOLD else 'FAIL'}")

    cr = min(CORNER_ROWS, m)
    cc = min(CORNER_COLS, n)
    if cr > 0 and cc > 0:
        print(f"  cpu golden (top-left {cr}x{cc}):\n{golden_tensor[:cr, :cc]}")
        print(f"  npu output (top-left {cr}x{cc}):\n{npu_output_tensor[:cr, :cc]}")


def verify_result(m, n):
    output = np.fromfile("./output/output.bin", dtype=DATA_TYPE)
    golden = np.fromfile("./output/cpu_output.bin", dtype=DATA_TYPE)

    if output.size != golden.size:
        raise ValueError("npu output size != cpu output size")

    npu_output_tensor = torch.from_numpy(output).view(torch.bfloat16).reshape(m, n)
    golden_tensor = torch.from_numpy(golden).view(torch.bfloat16).reshape(m, n)

    numel = m * n
    if numel <= FULL_TENSOR_PRINT_MAX_ELEMENTS:
        print("\ncpu golden:\n", golden_tensor)
        print("npu output:\n", npu_output_tensor)

    g = golden_tensor.float()
    p = npu_output_tensor.float()
    abs_err = (p - g).abs()

    # MERE: 逐元素最大相对误差（近零保护：|golden| < atol 时用 atol 做分母）
    mere = _compute_mere(g, p, ATOL_THRESHOLD, MERE_THRESHOLD)
    # MARE: 聚合相对误差
    mare = (abs_err.sum().item() / g.abs().sum().item()) if g.abs().sum().item() > 0 else 0.0

    if numel > FULL_TENSOR_PRINT_MAX_ELEMENTS:
        _print_large_tensor_summary(golden_tensor, npu_output_tensor, m, n)
    else:
        raw_rel_err = abs_err / g.abs().clamp_min(1e-8)
        print(f"  raw MERE (no protection) = {raw_rel_err.max().item():.6e}")
        print(f"  MERE (near-zero protected) = {mere:.6e}  (threshold: {MERE_THRESHOLD:.6e})")
        print(f"  MARE = {mare:.6e}  (threshold: {MARE_THRESHOLD:.6e})")

    mere_pass = mere < MERE_THRESHOLD
    mare_pass = mare < MARE_THRESHOLD

    # 近零绝对误差检查（辅助指标）
    near_zero_mask = g.abs() < ATOL_THRESHOLD
    near_zero_pass = True
    if near_zero_mask.any():
        near_zero_abs_err = abs_err[near_zero_mask].max().item()
        near_zero_pass = near_zero_abs_err < ATOL_THRESHOLD
        print(f"  near-zero elements: {near_zero_mask.sum().item()}, max_abs_err={near_zero_abs_err:.6e} → {'PASS' if near_zero_pass else 'FAIL'}")

    all_pass = mere_pass and mare_pass and near_zero_pass

    if all_pass:
        print(f"\n[PASS] MERE/MARE dual gate passed (near-zero protection enabled).")
    else:
        if not mere_pass:
            print(f"\n[FAIL] MERE={mere:.6e} >= {MERE_THRESHOLD:.6e}")
        if not mare_pass:
            print(f"\n[FAIL] MARE={mare:.6e} >= {MARE_THRESHOLD:.6e}")
        if not near_zero_pass:
            print(f"\n[FAIL] near-zero absolute error exceeded")

    return all_pass


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python3 verify_result.py m n")
        sys.exit(1)

    m = int(sys.argv[1])
    n = int(sys.argv[2])
    try:
        res = verify_result(m, n)
        if not res:
            raise ValueError("[ERROR] NPU results differ from CPU (MERE/MARE dual gate failed).\n")

    except Exception as e:
        print(e)
        sys.exit(1)