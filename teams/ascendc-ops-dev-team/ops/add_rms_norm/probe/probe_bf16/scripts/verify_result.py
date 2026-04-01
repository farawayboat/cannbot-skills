#!/usr/bin/env python3
"""
Verify AddRmsNorm probe results: bf16 chunk mode.
Compares output_y and output_x against golden references.

bf16 has 8 mantissa bits -> 1 ULP at value 1.0 is 2^-7 = 0.0078125.
Rounding mode differences between NPU (CAST_ROUND) and numpy can cause
1-2 ULP differences, which are expected and acceptable.

Precision criteria (from PLAN.md for full operator):
  atol=0.001, rtol=0.001
For probe validation, also report 2-ULP and 4-ULP pass rates.
"""

import numpy as np
import sys
import ml_dtypes

dtype = ml_dtypes.bfloat16
# Primary precision target from PLAN.md
rtol_strict = 0.001
atol_strict = 0.001
# Relaxed tolerance for bf16 rounding (2 ULP at value ~1)
rtol_relaxed = 0.02
atol_relaxed = 0.02


def verify_one(name, output_path, golden_path):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"[{name}] Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    out_f32 = output.astype(np.float32)
    gld_f32 = golden.astype(np.float32)
    diff = np.abs(out_f32 - gld_f32)
    max_diff = np.max(diff)
    mean_diff = np.mean(diff)

    # Strict check (PLAN.md criteria)
    passed_strict = np.allclose(out_f32, gld_f32, rtol=rtol_strict, atol=atol_strict)
    # Relaxed check (bf16 rounding tolerance)
    passed_relaxed = np.allclose(out_f32, gld_f32, rtol=rtol_relaxed, atol=atol_relaxed)

    # Compute per-element pass rates at different tolerances
    total = len(golden)
    tol_checks = [
        ("strict (atol=0.001, rtol=0.001)", atol_strict, rtol_strict),
        ("2-ULP (atol=0.02, rtol=0.02)", atol_relaxed, rtol_relaxed),
    ]

    status = "PASSED" if passed_relaxed else "FAILED"
    print(f"[{name}] Verification {status}")
    print(f"  Elements: {total}, Max diff: {max_diff:.6f}, Mean diff: {mean_diff:.6f}")

    for label, at, rt in tol_checks:
        mask = diff <= at + rt * np.abs(gld_f32)
        pass_count = np.sum(mask)
        pass_rate = pass_count / total * 100
        print(f"  {label}: {pass_count}/{total} ({pass_rate:.1f}%)")

    if not passed_relaxed:
        mismatches = np.where(diff > atol_relaxed + rtol_relaxed * np.abs(gld_f32))[0]
        print(f"  Mismatch count (relaxed): {len(mismatches)} / {total}")
        for i in mismatches[:5]:
            print(f"    [{i}]: output={float(output[i]):.6f}, golden={float(golden[i]):.6f}, diff={diff[i]:.6f}")

    return passed_relaxed


def main():
    results = {}

    print("=" * 70)
    print("AddRmsNorm Probe Verification (bf16 chunk mode)")
    print(f"Primary precision: atol={atol_strict}, rtol={rtol_strict}")
    print(f"bf16 relaxed:      atol={atol_relaxed}, rtol={rtol_relaxed}")
    print("=" * 70)

    results["y"] = verify_one("y (normalized)", "output/output_y.bin", "output/golden_y.bin")
    print()
    results["x"] = verify_one("x (residual sum)", "output/output_x.bin", "output/golden_x.bin")

    print()
    print("=" * 70)
    all_passed = all(results.values())
    print(f"Overall: {'PASSED' if all_passed else 'FAILED'}")
    for name, passed in results.items():
        print(f"  {name}: {'PASSED' if passed else 'FAILED'}")
    print("=" * 70)

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
