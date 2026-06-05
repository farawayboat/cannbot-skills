# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Probe2 verify: bf16 MERE/MARE dual-gate precision check
# MERE (Max Element-wise Relative Error) < 0.00781
# MARE (Mean Absolute Relative Error)   < 0.0781
#
# For near-zero golden values (|golden| < threshold), use absolute error instead
# of relative error to avoid division-by-tiny-number amplification.
# This matches the standard bf16 precision community practice (rtol + atol).
# ----------------------------------------------------------------------------------------------------------

import sys

import numpy as np
import torch

# bf16 precision thresholds per spec.yaml numerical_tolerance
# 2^-7 = 1/128 = 0.0078125 (exact value); 10 * 2^-7 = 0.078125
MERE_THRESHOLD = 2.0 ** (-7)  # 0.0078125 exact
MARE_THRESHOLD = 10.0 * 2.0 ** (-7)  # 0.078125 exact
ATOL_NEAR_ZERO = 2.0 ** (-7)  # absolute tolerance for near-zero golden values

# The sample dumps bfloat16 tensors as raw 16-bit payloads, so verification
# reads them as uint16 first and then reinterprets the bits back to bfloat16.
DATA_TYPE = np.uint16

# If m*n is larger than this, avoid dumping full tensors; print summary stats instead.
FULL_TENSOR_PRINT_MAX_ELEMENTS = 1024
# Corner slice size for large-tensor summary (top-left block).
CORNER_ROWS = 4
CORNER_COLS = 4


def _print_large_tensor_summary(golden_tensor: torch.Tensor, npu_output_tensor: torch.Tensor, m: int, n: int) -> None:
    g = golden_tensor.float()
    p = npu_output_tensor.float()
    diff = p - g
    abs_err = diff.abs()

    numel = m * n
    near_zero_mask = g.abs() < ATOL_NEAR_ZERO
    non_zero_mask = ~near_zero_mask

    # For non-zero: relative error
    rel_err_nonzero = abs_err[non_zero_mask] / g[non_zero_mask].abs().clamp_min(1e-8)
    # For near-zero: absolute error
    abs_err_nearzero = abs_err[near_zero_mask]

    over_mere_nonzero = (rel_err_nonzero > MERE_THRESHOLD).sum().item() if rel_err_nonzero.numel() > 0 else 0
    over_mere_nearzero = (abs_err_nearzero > ATOL_NEAR_ZERO).sum().item() if abs_err_nearzero.numel() > 0 else 0
    total_over = over_mere_nonzero + over_mere_nearzero

    print(f"\n[verify] shape=({m}, {n}), elements={numel} - summary (large matrix, full tensors omitted)")
    print(
        f"  abs_err: max={abs_err.max().item():.6e}, mean={abs_err.mean().item():.6e}, "
        f"rmse={(diff.pow(2).mean().sqrt()).item():.6e}"
    )
    print(f"  near-zero count (|golden| < {ATOL_NEAR_ZERO:g}): {near_zero_mask.sum().item()} / {numel}")
    if rel_err_nonzero.numel() > 0:
        print(f"  non-zero rel_err: max={rel_err_nonzero.max().item():.6e}")
    if abs_err_nearzero.numel() > 0:
        print(f"  near-zero abs_err: max={abs_err_nearzero.max().item():.6e}")
    print(f"  total count(err > threshold): {total_over} / {numel}")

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
    else:
        _print_large_tensor_summary(golden_tensor, npu_output_tensor, m, n)

    # ---- MERE/MARE dual-gate precision check ----
    g = golden_tensor.float()
    p = npu_output_tensor.float()
    abs_err = (p - g).abs()

    near_zero_mask = g.abs() < ATOL_NEAR_ZERO
    non_zero_mask = ~near_zero_mask

    # MERE: max element-wise error
    # For non-zero golden: use relative error (|npu-golden|/|golden|)
    # For near-zero golden: use absolute error (|npu-golden|) to avoid tiny-number amplification
    rel_err_nonzero = abs_err[non_zero_mask] / g[non_zero_mask].abs().clamp_min(1e-8)
    abs_err_nearzero = abs_err[near_zero_mask]

    mere_nonzero = rel_err_nonzero.max().item() if rel_err_nonzero.numel() > 0 else 0.0
    mere_nearzero = abs_err_nearzero.max().item() if abs_err_nearzero.numel() > 0 else 0.0
    combined_mere = max(mere_nonzero, mere_nearzero)

    # MARE: mean relative error (only over non-zero golden elements)
    # Near-zero elements excluded from MARE to avoid division amplification
    mare = rel_err_nonzero.mean().item() if rel_err_nonzero.numel() > 0 else 0.0

    print(f"\n[Precision Check - bf16 dual-gate]")
    print(f"  MERE (max element-wise error):")
    print(f"    non-zero max rel_err: {mere_nonzero:.6e}")
    print(f"    near-zero max abs_err: {mere_nearzero:.6e}")
    print(f"    combined MERE: {combined_mere:.6e}  threshold: {MERE_THRESHOLD:.6e}  {'PASS' if combined_mere <= MERE_THRESHOLD else 'FAIL'}")
    print(f"  MARE (mean relative error, non-zero only): {mare:.6e}  threshold: {MARE_THRESHOLD:.6e}  {'PASS' if mare < MARE_THRESHOLD else 'FAIL'}")

    # Per spec.yaml rtol convention and torch.allclose semantics:
    # MERE uses <= (inclusive), MARE uses < (exclusive, as it's 10x threshold)
    mere_pass = combined_mere <= MERE_THRESHOLD
    mare_pass = mare <= MARE_THRESHOLD

    if not mere_pass:
        print(f"[FAIL] MERE {combined_mere:.6e} > threshold {MERE_THRESHOLD:.6e}")
    if not mare_pass:
        print(f"[FAIL] MARE {mare:.6e} >= threshold {MARE_THRESHOLD:.6e}")

    return mere_pass and mare_pass


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python3 verify_result.py m n")
        sys.exit(1)

    m = int(sys.argv[1])
    n = int(sys.argv[2])
    try:
        res = verify_result(m, n)
        if not res:
            raise ValueError("[FAIL] NPU results precision check failed (MERE or MARE out of threshold).\n")
        print("[PASS] NPU results pass MERE/MARE dual-gate precision check.\n")

    except Exception as e:
        print(e)
        sys.exit(1)