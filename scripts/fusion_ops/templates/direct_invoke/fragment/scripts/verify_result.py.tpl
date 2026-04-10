#!/usr/bin/env python3
"""Verify {{OpName}} fragment: {{fragment_name}} ({{fragment_type}}).

Verification mode: {{verify_mode}}
  - data_move: bit-exact (atol=0, rtol=0)
  - compute:   precision tolerance per dtype
"""

import numpy as np
import sys

# Fragment verification mode
FRAGMENT_TYPE = "{{fragment_type}}"  # "data_move" or "compute"

# Precision thresholds — data_move uses strict, compute uses dtype-based
DTYPE_THRESHOLDS = {
    "float16": (0.001, 0.001),
    "float32": (0.0001, 0.0001),
    "bfloat16": (0.004, 0.004),
}
DATA_MOVE_THRESHOLD = (0, 0)  # bit-exact

# TODO: implementer fills check list
CHECKS = [
    # ("output_name", "output/output_xxx.bin", "output/golden_xxx.bin", np.float16),
]

def verify_one(name, output_path, golden_path, dtype):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"[{name}] Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    if FRAGMENT_TYPE == "data_move":
        atol, rtol = DATA_MOVE_THRESHOLD
    else:
        dtype_key = str(dtype).replace("numpy.", "")
        atol, rtol = DTYPE_THRESHOLDS.get(dtype_key, (0.001, 0.001))

    out_f32 = output.astype(np.float32)
    gld_f32 = golden.astype(np.float32)
    diff = np.abs(out_f32 - gld_f32)

    passed = np.allclose(out_f32, gld_f32, rtol=rtol, atol=atol)
    status = "PASSED" if passed else "FAILED"
    print(f"[{name}] Fragment Verification {status}")
    print(f"  Type: {FRAGMENT_TYPE}, Elements: {len(golden)}")
    print(f"  Max diff: {np.max(diff):.6f}, Mean diff: {np.mean(diff):.6f}")
    print(f"  Threshold: atol={atol}, rtol={rtol}")

    if not passed:
        mismatches = np.where(diff > atol + rtol * np.abs(gld_f32))[0]
        for i in mismatches[:5]:
            print(f"    [{i}]: output={float(output[i]):.6f}, golden={float(golden[i]):.6f}, diff={diff[i]:.6f}")

    return passed

def main():
    print("=" * 70)
    print("{{OpName}} / {{FragmentName}} Fragment Verification")
    print(f"Fragment type: {FRAGMENT_TYPE}")
    print("=" * 70)

    results = {}
    for name, out_path, gld_path, dtype in CHECKS:
        results[name] = verify_one(name, out_path, gld_path, dtype)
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
