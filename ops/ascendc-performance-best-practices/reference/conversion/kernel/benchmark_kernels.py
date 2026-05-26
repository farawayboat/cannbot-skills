#!/usr/bin/env python3
"""
Benchmark conversion batch-merge kernels with proper warmup and device-side timing.
Uses torch.npu.Event for accurate NPU-side measurement.
"""

import sys
import statistics
import torch
import torch_npu

sys.path.insert(0, "/home/w30031530/cannbot-skills/.claude/worktrees/conversion-datacopy/ops/ascendc-performance-best-practices/reference/conversion/kernel/build")
import _conversion_ext as ext


def measure_kernel(fn, x_npu, batch_size, name, n_warmup=20, n_runs=100):
    """Measure kernel execution time using torch.npu.Event."""
    # Warmup
    for _ in range(n_warmup):
        _ = fn(x_npu, batch_size)
    torch.npu.synchronize()

    # Timed runs
    times_ms = []
    for _ in range(n_runs):
        start = torch.npu.Event(enable_timing=True)
        end = torch.npu.Event(enable_timing=True)
        start.record()
        _ = fn(x_npu, batch_size)
        end.record()
        end.synchronize()
        times_ms.append(start.elapsed_time(end))

    mean_ms = statistics.mean(times_ms)
    median_ms = statistics.median(times_ms)
    min_ms = min(times_ms)
    max_ms = max(times_ms)
    std_ms = statistics.stdev(times_ms) if len(times_ms) > 1 else 0.0

    return {
        "name": name,
        "mean_ms": mean_ms,
        "median_ms": median_ms,
        "min_ms": min_ms,
        "max_ms": max_ms,
        "std_ms": std_ms,
        "n_runs": n_runs,
    }


def run_benchmark(rows, cols, batch_size, n_runs=100):
    """Run A/B benchmark for a given shape and batch size."""
    print(f"\n{'='*70}")
    print(f"Shape: rows={rows}, cols={cols}, batch={batch_size} | Runs: {n_runs}")
    print(f"{'='*70}")

    torch.manual_seed(42)
    x = torch.randn(rows, cols, dtype=torch.float32).npu()

    # Correctness check first
    y_opt = ext.run_conversion_opt(x, batch_size)
    y_naive = ext.run_conversion_naive(x, batch_size)
    ref = x + 1.0
    max_err_opt = (y_opt.cpu() - ref.cpu()).abs().max().item()
    max_err_naive = (y_naive.cpu() - ref.cpu()).abs().max().item()
    print(f"  Correctness: opt_err={max_err_opt:.2e}, naive_err={max_err_naive:.2e}")

    # 注：实际 batch_size 可能被 pybind11 限制（UB 容量）

    variants = [
        ("conversion_opt", ext.run_conversion_opt),
        ("conversion_naive", ext.run_conversion_naive),
    ]

    results = {}
    for name, fn in variants:
        try:
            r = measure_kernel(fn, x, batch_size, name, n_warmup=20, n_runs=n_runs)
            results[name] = r
            print(f"  {name:18s}: median={r['median_ms']:.4f} ms, "
                  f"mean={r['mean_ms']:.4f} ms, std={r['std_ms']:.4f} ms")
        except Exception as e:
            print(f"  {name:18s}: FAILED - {e}")
            results[name] = None

    # Compute speedups
    print(f"\n  {'Speedup Analysis:'}")
    if results.get("conversion_opt") and results.get("conversion_naive"):
        speedup = results["conversion_naive"]["median_ms"] / results["conversion_opt"]["median_ms"]
        print(f"    naive / opt = {speedup:.3f}x")

    return results


def main():
    print("Conversion Batch-Merge A/B Benchmark")
    print(f"Device: {torch.npu.get_device_name(0)}")

    configs = [
        # (rows, cols, batch_size)
        (256, 4096, 4),
        (256, 4096, 8),
        (512, 4096, 4),
        (512, 4096, 8),
        (1024, 4096, 4),
        (1024, 4096, 8),
        (1024, 8192, 4),
        (1024, 8192, 8),
    ]

    all_results = {}
    for rows, cols, batch_size in configs:
        try:
            key = f"{rows}x{cols}_b{batch_size}"
            all_results[key] = run_benchmark(rows, cols, batch_size, n_runs=100)
        except Exception as e:
            print(f"Config {rows}x{cols}_b{batch_size} failed: {e}")

    # Final summary table
    print(f"\n{'='*70}")
    print("FINAL SUMMARY (median ms)")
    print(f"{'='*70}")
    print(f"{'Config':>18s} {'opt':>10s} {'naive':>12s} {'speedup':>8s}")
    print("-" * 70)

    for config, results in all_results.items():
        opt = results.get("conversion_opt")
        naive = results.get("conversion_naive")

        speedup_str = ""
        if opt and naive:
            speedup_str = f"{naive['median_ms'] / opt['median_ms']:.3f}x"

        o = f"{opt['median_ms']:.3f}" if opt else "N/A"
        n = f"{naive['median_ms']:.3f}" if naive else "N/A"

        print(f"{config:>18s} {o:>10s} {n:>12s} {speedup_str:>8s}")


if __name__ == "__main__":
    main()
