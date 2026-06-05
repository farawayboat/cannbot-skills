#!/usr/bin/python3
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# matmul_bf16 精度验证脚本
#
# 精度标准（来自 spec.yaml numerical_tolerance）：
#   bfloat16: rtol=7.81e-3, atol=7.81e-3, metric=max_relative
#
# 双门校验：
#   1. torch.allclose(rtol=7.81e-3, atol=7.81e-3) — 逐元素比对
#   2. MERE (Max Element-wise Relative Error) < 0.00781 — 最大相对误差
# ----------------------------------------------------------------------------------------------------------

import sys
import numpy as np
import torch

# spec.yaml 精度标准
RTOL = 7.81e-3
ATOL = 7.81e-3
MERE_THRESHOLD = 7.81e-3  # max element-wise relative error

# bf16 数据以 uint16 落盘
DATA_TYPE = np.uint16

# 大 tensor 不全量打印
FULL_TENSOR_PRINT_MAX_ELEMENTS = 1024
CORNER_ROWS = 4
CORNER_COLS = 4


def _print_large_tensor_summary(golden_tensor, npu_output_tensor, m, n):
    g = golden_tensor.float()
    p = npu_output_tensor.float()
    diff = p - g
    abs_err = diff.abs()
    denom = g.abs().clamp_min(1e-8)
    rel_err = abs_err / denom

    numel = m * n
    over_tol = (abs_err > ATOL).sum().item()

    # MERE: max element-wise relative error
    mere = rel_err.max().item()

    print(f"\n[verify] shape=({m}, {n}), elements={numel} - summary")
    print(
        f"  abs_err: max={abs_err.max().item():.6e}, mean={abs_err.mean().item():.6e}, "
        f"rmse={(diff.pow(2).mean().sqrt()).item():.6e}"
    )
    print(f"  rel_err: max={rel_err.max().item():.6e}")
    print(f"  MERE:    {mere:.6e}  (threshold: {MERE_THRESHOLD})")
    print(f"  count(|abs_err| > {ATOL:g}): {over_tol} / {numel}")

    cr = min(CORNER_ROWS, m)
    cc = min(CORNER_COLS, n)
    if cr > 0 and cc > 0:
        print(f"  cpu golden (top-left {cr}x{cc}):\n{golden_tensor[:cr, :cc]}")
        print(f"  npu output (top-left {cr}x{cc}):\n{npu_output_tensor[:cr, :cc]}")


def verify_result(m, n):
    output = np.fromfile("./output/output.bin", dtype=DATA_TYPE)
    golden = np.fromfile("./output/cpu_output.bin", dtype=DATA_TYPE)

    if output.size != golden.size:
        raise ValueError(f"npu output size ({output.size}) != cpu output size ({golden.size})")

    npu_output_tensor = torch.from_numpy(output).view(torch.bfloat16).reshape(m, n)
    golden_tensor = torch.from_numpy(golden).view(torch.bfloat16).reshape(m, n)

    numel = m * n
    if numel <= FULL_TENSOR_PRINT_MAX_ELEMENTS:
        print("\ncpu golden:\n", golden_tensor)
        print("npu output:\n", npu_output_tensor)

    # 门1：torch.allclose 逐元素比对
    allclose_pass = torch.allclose(
        golden_tensor, npu_output_tensor, rtol=RTOL, atol=ATOL, equal_nan=True
    )

    # 门2：MERE（max element-wise relative error）
    g = golden_tensor.float()
    p = npu_output_tensor.float()
    denom = g.abs().clamp_min(1e-8)
    mere = (p - g).abs() / denom
    mere_value = mere.max().item()
    mere_pass = mere_value < MERE_THRESHOLD

    if numel > FULL_TENSOR_PRINT_MAX_ELEMENTS:
        _print_large_tensor_summary(golden_tensor, npu_output_tensor, m, n)

    print(f"\n[verify] allclose: {allclose_pass}")
    print(f"[verify] MERE:     {mere_value:.6e} (threshold: {MERE_THRESHOLD}) → {mere_pass}")

    if not allclose_pass:
        raise ValueError("[ERROR] allclose verification failed")
    if not mere_pass:
        raise ValueError(f"[ERROR] MERE verification failed: {mere_value:.6e} >= {MERE_THRESHOLD}")

    print("[PASS] NPU results are consistent with CPU (allclose + MERE dual-gate)\n")
    return True


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python3 verify_result.py m n")
        sys.exit(1)

    m = int(sys.argv[1])
    n = int(sys.argv[2])
    try:
        verify_result(m, n)
    except Exception as e:
        print(e)
        sys.exit(1)