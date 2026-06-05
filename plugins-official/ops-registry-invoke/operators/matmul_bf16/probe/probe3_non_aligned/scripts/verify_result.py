#!/usr/bin/python3
# coding=utf-8
# ----------------------------------------------------------------------------------------------------------
# Probe3: Non-aligned tail block verification
# Dual-threshold: MERE < 0.00781 (per-element) + MARE < 0.0781 (aggregate)
# Matches spec.yaml numerical_tolerance for bfloat16
# ----------------------------------------------------------------------------------------------------------

import sys

import numpy as np
import torch

# bf16 dual-threshold per spec.yaml and DESIGN.md
MERE_THRESHOLD = 7.81e-3   # 2^-7 ≈ 0.00781, per-element max relative error
MARE_THRESHOLD = 7.81e-2   # 10× MERE = 0.0781, aggregate mean absolute relative error
ATOL = 7.81e-3             # absolute tolerance for near-zero values

DATA_TYPE = np.uint16

FULL_TENSOR_PRINT_MAX_ELEMENTS = 1024
CORNER_ROWS = 4
CORNER_COLS = 4


def compute_metrics(golden_tensor: torch.Tensor, npu_output_tensor: torch.Tensor):
    """Compute MERE and MARE metrics for bf16 precision verification."""
    g = golden_tensor.float()
    p = npu_output_tensor.float()
    diff = p - g
    abs_err = diff.abs()

    # MERE: Max Element-wise Relative Error
    # Use absolute golden as denominator with clamping for near-zero values
    denom = g.abs().clamp_min(ATOL)
    rel_err = abs_err / denom
    mere = rel_err.max().item()

    # MARE: Mean Absolute Relative Error (aggregate)
    # Use the same denominator approach
    mare = rel_err.mean().item()

    # Also compute MAE (mean absolute error) for reference
    mae = abs_err.mean().item()

    return mere, mare, mae, abs_err, rel_err


def print_summary(golden_tensor: torch.Tensor, npu_output_tensor: torch.Tensor, m: int, n: int):
    mere, mare, mae, abs_err, rel_err = compute_metrics(golden_tensor, npu_output_tensor)

    numel = m * n
    print(f"\n[verify] shape=({m}, {n}), elements={numel} - non-aligned tail block verification")
    print(f"  MERE (max relative error):  {mere:.6e}  (threshold: {MERE_THRESHOLD:.6e})")
    print(f"  MARE (mean relative error): {mare:.6e}  (threshold: {MARE_THRESHOLD:.6e})")
    print(f"  MAE  (mean absolute error): {mae:.6e}")
    print(f"  abs_err: max={abs_err.max().item():.6e}")
    print(f"  rel_err: max={rel_err.max().item():.6e}")

    mere_pass = mere < MERE_THRESHOLD
    mare_pass = mare < MARE_THRESHOLD

    print(f"  MERE PASS: {mere_pass}  ({mere:.6e} < {MERE_THRESHOLD:.6e})")
    print(f"  MARE PASS: {mare_pass}  ({mare:.6e} < {MARE_THRESHOLD:.6e})")

    cr = min(CORNER_ROWS, m)
    cc = min(CORNER_COLS, n)
    if cr > 0 and cc > 0:
        print(f"  cpu golden (top-left {cr}x{cc}):")
        print(f"  {golden_tensor[:cr, :cc]}")
        print(f"  npu output (top-left {cr}x{cc}):")
        print(f"  {npu_output_tensor[:cr, :cc]}")

    return mere_pass and mare_pass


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

    return print_summary(golden_tensor, npu_output_tensor, m, n)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python3 verify_result.py m n")
        sys.exit(1)

    m = int(sys.argv[1])
    n = int(sys.argv[2])
    try:
        res = verify_result(m, n)
        if not res:
            raise ValueError("[FAIL] NPU results exceed precision thresholds (MERE or MARE).\n")
        print("[PASS] NPU results meet MERE < 0.00781 and MARE < 0.0781 thresholds.\n")

    except Exception as e:
        print(e)
        sys.exit(1)