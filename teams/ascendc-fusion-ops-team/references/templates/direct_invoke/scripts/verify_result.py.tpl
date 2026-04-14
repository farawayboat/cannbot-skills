#!/usr/bin/env python3
"""Verify {{OpName}} kernel output against golden reference."""

from pathlib import Path

import numpy as np
import sys

# Precision thresholds (from spec.json)
# TODO: tester fills per-dtype thresholds
CHECKS = [
    # ("output_name", "output/output_xxx.bin", "output/golden_xxx.bin", dtype, atol, rtol),
]

def verify_one(name, output_path, golden_path, dtype, atol, rtol):
    output_file = Path(output_path)
    golden_file = Path(golden_path)

    if not output_file.exists():
        print(f"[{name}] Verification FAILED")
        print(f"  Missing output file: {output_file}")
        return False

    if not golden_file.exists():
        print(f"[{name}] Verification FAILED")
        print(f"  Missing golden file: {golden_file}")
        return False

    if output_file.stat().st_mtime <= golden_file.stat().st_mtime:
        print(f"[{name}] Verification FAILED")
        print(f"  Stale output file: {output_file} is older than {golden_file}")
        return False

    output = np.fromfile(output_file, dtype=dtype)
    golden = np.fromfile(golden_file, dtype=dtype)

    if output.shape != golden.shape:
        print(f"[{name}] Verification FAILED")
        print(f"  Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    out_f32 = output.astype(np.float32)
    gld_f32 = golden.astype(np.float32)
    diff = np.abs(out_f32 - gld_f32)

    passed = np.allclose(out_f32, gld_f32, rtol=rtol, atol=atol)
    status = "PASSED" if passed else "FAILED"
    strict_mask = diff <= atol + rtol * np.abs(gld_f32)
    pass_count = int(np.sum(strict_mask))
    total = len(golden)
    print(f"[{name}] Verification {status}")
    print(f"  Elements: {total}, Max diff: {np.max(diff):.6f}, Mean diff: {np.mean(diff):.6f}")
    print(f"  strict (atol={atol}, rtol={rtol}): "
          f"{pass_count}/{total} "
          f"({pass_count / total * 100:.1f}%)")

    if not passed:
        mismatches = np.where(~strict_mask)[0]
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
