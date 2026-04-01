#!/usr/bin/env python3
"""
Verify AddRmsNorm probe results: fp32 chunk mode.
Compares output_y and output_x against golden references.
Precision: atol=0.0001, rtol=0.0001 (fp32 standard per PLAN.md)
"""

import numpy as np
import sys

dtype = np.float32
rtol = 0.0001
atol = 0.0001


def verify_one(name, output_path, golden_path):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"[{name}] Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    diff = np.abs(output - golden)
    max_diff = np.max(diff)
    mean_diff = np.mean(diff)

    passed = np.allclose(output, golden, rtol=rtol, atol=atol)
    status = "PASSED" if passed else "FAILED"
    print(f"[{name}] Verification {status}!")
    print(f"  Elements: {output.shape[0]}, Max diff: {max_diff:.8f}, Mean diff: {mean_diff:.8f}")

    if not passed:
        mismatches = np.where(diff > atol + rtol * np.abs(golden))[0]
        print(f"  Mismatch count: {len(mismatches)} / {len(golden)}")
        if len(mismatches) > 0:
            idx = mismatches[0]
            print(f"  First mismatch at [{idx}]: output={output[idx]:.8f}, golden={golden[idx]:.8f}, diff={diff[idx]:.8f}")

    return passed


def main():
    results = {}

    print("=" * 60)
    print("AddRmsNorm Probe Verification (fp32 chunk mode)")
    print(f"Precision: atol={atol}, rtol={rtol}")
    print("=" * 60)

    results["y"] = verify_one("y (normalized)", "output/output_y.bin", "output/golden_y.bin")
    print()
    results["x"] = verify_one("x (residual sum)", "output/output_x.bin", "output/golden_x.bin")

    print()
    print("=" * 60)
    all_passed = all(results.values())
    print(f"Overall: {'PASSED' if all_passed else 'FAILED'}")
    for name, passed in results.items():
        print(f"  {name}: {'PASSED' if passed else 'FAILED'}")
    print("=" * 60)

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
