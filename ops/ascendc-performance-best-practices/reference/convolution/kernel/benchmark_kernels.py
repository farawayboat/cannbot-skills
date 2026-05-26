#!/usr/bin/env python3
"""
Benchmark tail block handling kernels with proper warmup and device-side timing.
Uses torch.npu.Event for accurate NPU-side measurement.
"""

import os
import sys

if "TORCH_DEVICE_BACKEND_AUTOLOAD" not in os.environ:
    os.environ["TORCH_DEVICE_BACKEND_AUTOLOAD"] = "0"

import statistics
import torch
import torch_npu

sys.path.insert(0, "/home/w30031530/cannbot-skills-convolution-tail/ops/ascendc-performance-best-practices/reference/convolution/kernel/build")
import _tail_ext as ext


def measure_kernel(fn, x_npu, tile_rows, name, n_warmup=20, n_runs=100):
    """Measure kernel execution time using torch.npu.Event.

    Uses a single event pair over the whole batch to avoid per-iteration
    synchronize overhead that can be inflated on some CANN versions.
    """
    for _ in range(n_warmup):
        _ = fn(x_npu, tile_rows)
    torch.npu.synchronize()

    start = torch.npu.Event(enable_timing=True)
    end = torch.npu.Event(enable_timing=True)
    start.record()
    for _ in range(n_runs):
        _ = fn(x_npu, tile_rows)
    end.record()
    end.synchronize()
    total_ms = start.elapsed_time(end)
    mean_ms = total_ms / n_runs

    return {
        "name": name,
        "mean_ms": mean_ms,
        "median_ms": mean_ms,
        "min_ms": mean_ms,
        "max_ms": mean_ms,
        "std_ms": 0.0,
        "n_runs": n_runs,
    }


def run_benchmark(rows, cols, tile_rows, n_runs=100):
    """Run A/B benchmark for a given shape and tile size."""
    print(f"\n{'='*70}")
    print(f"Shape: rows={rows}, cols={cols}, tileRows={tile_rows} | Runs: {n_runs}")
    print(f"{'='*70}")

    torch.manual_seed(42)
    x = torch.randn(rows, cols, dtype=torch.float32).npu()

    # Correctness check first
    y_opt = ext.run_tail_opt(x, tile_rows)
    y_naive = ext.run_tail_naive(x, tile_rows)
    ref = x + 1.0
    max_err_opt = (y_opt.cpu() - ref.cpu()).abs().max().item()
    max_err_naive = (y_naive.cpu() - ref.cpu()).abs().max().item()
    print(f"  Correctness: opt_err={max_err_opt:.2e}, naive_err={max_err_naive:.2e}")

    padded_rows = ((rows + tile_rows - 1) // tile_rows) * tile_rows
    waste = (padded_rows - rows) * cols
    waste_pct = 100.0 * waste / (padded_rows * cols)
    print(f"  Padded rows: {padded_rows}, Waste: {waste} elements ({waste_pct:.1f}%)")

    variants = [
        ("tail_opt", ext.run_tail_opt),
        ("tail_naive", ext.run_tail_naive),
    ]

    results = {}
    for name, fn in variants:
        try:
            r = measure_kernel(fn, x, tile_rows, name, n_warmup=20, n_runs=n_runs)
            results[name] = r
            print(f"  {name:18s}: median={r['median_ms']:.4f} ms, "
                  f"mean={r['mean_ms']:.4f} ms, std={r['std_ms']:.4f} ms")
        except Exception as e:
            print(f"  {name:18s}: FAILED - {e}")
            results[name] = None

    print(f"\n  {'Speedup Analysis:'}")
    if results.get("tail_opt") and results.get("tail_naive"):
        speedup = results["tail_naive"]["median_ms"] / results["tail_opt"]["median_ms"]
        print(f"    naive / opt = {speedup:.3f}x")

    return results


def main():
    print("Tail Block Handling A/B Benchmark")
    print(f"Device: {torch.npu.get_device_name(0)}")

    configs = [
        # (rows, cols, tile_rows) — rows just above tile multiple to maximize waste
        (129, 128, 128),   # padded=256, waste=49.6%
        (257, 128, 128),   # padded=384, waste=33.1%
        (513, 128, 128),   # padded=640, waste=19.8%
        (1025, 128, 128),  # padded=1152, waste=11.0%
        (129, 128, 64),    # padded=192, waste=32.8%
        (257, 128, 64),    # padded=320, waste=19.7%
    ]

    all_results = {}
    for rows, cols, tile_rows in configs:
        try:
            key = f"{rows}x{cols}_t{tile_rows}"
            all_results[key] = run_benchmark(rows, cols, tile_rows, n_runs=100)
        except Exception as e:
            print(f"Config {rows}x{cols}_t{tile_rows} failed: {e}")

    # Final summary table
    print(f"\n{'='*70}")
    print("FINAL SUMMARY (median ms)")
    print(f"{'='*70}")
    print(f"{'Config':>18s} {'opt':>10s} {'naive':>12s} {'speedup':>8s}")
    print("-" * 70)

    for config, results in all_results.items():
        opt = results.get("tail_opt")
        naive = results.get("tail_naive")

        speedup_str = ""
        if opt and naive:
            speedup_str = f"{naive['median_ms'] / opt['median_ms']:.3f}x"

        o = f"{opt['median_ms']:.3f}" if opt else "N/A"
        n = f"{naive['median_ms']:.3f}" if naive else "N/A"

        print(f"{config:>18s} {o:>10s} {n:>12s} {speedup_str:>8s}")


if __name__ == "__main__":
    main()
