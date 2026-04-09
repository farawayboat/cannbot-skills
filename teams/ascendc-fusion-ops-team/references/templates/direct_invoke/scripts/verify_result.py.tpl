#!/usr/bin/env python3
"""Verify {{OpName}} kernel output against golden reference."""

import numpy as np
import sys

# Precision thresholds (from spec.json)
# TODO: tester fills per-dtype thresholds
CHECKS = [
    # ("output_name", "output/output_xxx.bin", "output/golden_xxx.bin", dtype, atol, rtol),
]

def verify_one(name, output_path, golden_path, dtype, atol, rtol):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"[{name}] Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    out_f32 = output.astype(np.float32)
    gld_f32 = golden.astype(np.float32)
    diff = np.abs(out_f32 - gld_f32)

    passed = np.allclose(out_f32, gld_f32, rtol=rtol, atol=atol)
    status = "PASSED" if passed else "FAILED"
    print(f"[{name}] Verification {status}")
    print(f"  Elements: {len(golden)}, Max diff: {np.max(diff):.6f}, Mean diff: {np.mean(diff):.6f}")
    print(f"  strict (atol={atol}, rtol={rtol}): "
          f"{np.sum(diff <= atol + rtol * np.abs(gld_f32))}/{len(golden)} "
          f"({np.sum(diff <= atol + rtol * np.abs(gld_f32)) / len(golden) * 100:.1f}%)")

    if not passed:
        mismatches = np.where(diff > atol + rtol * np.abs(gld_f32))[0]
        for i in mismatches[:5]:
            print(f"    [{i}]: output={float(output[i]):.6f}, golden={float(golden[i]):.6f}, diff={diff[i]:.6f}")

    return passed

def main():
    print("=" * 70)
    print("{{OpName}} Kernel Direct Invoke Verification")
    print("=" * 70)

    results = {}
    for name, out_path, gld_path, dtype, atol, rtol in CHECKS:
        results[name] = verify_one(name, out_path, gld_path, dtype, atol, rtol)
        print()

    all_passed = all(results.values())
    print("=" * 70)
    print(f"Overall: {'PASSED' if all_passed else 'FAILED'}")
    for name, passed in results.items():
        print(f"  {name}: {'PASSED' if passed else 'FAILED'}")
    print("=" * 70)
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
