#!/usr/bin/env python3
"""
GQA 精度验证
用法:
    python3 verify_result.py <output.bin> <golden.bin> [--dtype fp16|bf16] [--atol 2e-3]
"""
import argparse
import sys
import numpy as np

try:
    import torch
except ImportError:
    torch = None


def main():
    p = argparse.ArgumentParser()
    p.add_argument('output')
    p.add_argument('golden')
    p.add_argument('--dtype', choices=['fp16', 'bf16'], default='fp16')
    p.add_argument('--atol', type=float, default=2e-3)
    p.add_argument('--rtol', type=float, default=1e-3)
    args = p.parse_args()

    if args.dtype == 'fp16':
        dtype = np.float16
        out = np.fromfile(args.output, dtype=dtype).astype(np.float32)
        gold = np.fromfile(args.golden, dtype=dtype).astype(np.float32)
    else:
        if torch is None:
            raise RuntimeError("bf16 verify requires torch")
        out_u16 = np.fromfile(args.output, dtype=np.uint16)
        gold_u16 = np.fromfile(args.golden, dtype=np.uint16)
        out = torch.from_numpy(out_u16).view(torch.bfloat16).float().numpy()
        gold = torch.from_numpy(gold_u16).view(torch.bfloat16).float().numpy()

    if out.shape != gold.shape:
        print(f"Shape mismatch: output {out.shape} vs golden {gold.shape}")
        sys.exit(1)

    diff = np.abs(out - gold)
    max_diff = diff.max()
    mean_diff = diff.mean()
    # Relative error with epsilon
    nonzero = np.abs(gold) > 1e-6
    rel_diff = np.zeros_like(diff)
    rel_diff[nonzero] = diff[nonzero] / np.abs(gold[nonzero])
    max_rel = rel_diff.max() if nonzero.any() else 0.0

    print(f"=== GQA Verification ({args.dtype}) ===")
    print(f"  shape: {out.shape}, total elements: {out.size}")
    print(f"  max abs diff:  {max_diff:.6e}")
    print(f"  mean abs diff: {mean_diff:.6e}")
    print(f"  max rel diff:  {max_rel:.6e}")
    print(f"  atol={args.atol}, rtol={args.rtol}")

    ok = max_diff <= args.atol
    if ok:
        print("  [PASS]")
        sys.exit(0)
    else:
        fail_idx = np.argmax(diff)
        print(f"  [FAIL] at index {fail_idx}: out={out.flat[fail_idx]}, golden={gold.flat[fail_idx]}")
        # print first 10 failures
        failures = np.where(diff > args.atol)[0][:10]
        for i in failures:
            print(f"    idx {i}: out={out.flat[i]:.6f} golden={gold.flat[i]:.6f} diff={diff.flat[i]:.6e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
