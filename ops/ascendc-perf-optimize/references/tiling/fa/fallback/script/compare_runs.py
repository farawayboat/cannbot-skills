#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diff two metrics_*.json from run_benchmark.py and emit a delta report.

Use:

    python3 compare_runs.py runs/metrics_baseline.json runs/metrics_tuned.json
    python3 compare_runs.py baseline tuned        # shorthand: runs/metrics_<tag>.json
    python3 compare_runs.py baseline tuned --json-out
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path


def _welch_t(xs: list, ys: list) -> tuple:
    """Welch's t-statistic for two independent samples. Returns (t, approx_p).
    approx_p is a rough two-sided p-value via a normal approximation when
    df >= 10 (good enough for the iters range we care about).
    """
    nx, ny = len(xs), len(ys)
    if nx < 2 or ny < 2:
        return (float("nan"), float("nan"))
    mx = sum(xs) / nx
    my = sum(ys) / ny
    vx = sum((x - mx) ** 2 for x in xs) / (nx - 1)
    vy = sum((y - my) ** 2 for y in ys) / (ny - 1)
    se = (vx / nx + vy / ny) ** 0.5
    if se == 0:
        return (0.0, 1.0)
    t = (mx - my) / se
    # two-sided p-value via normal approximation
    z = abs(t)
    p = math.erfc(z / math.sqrt(2))
    return (t, p)


def _load(arg: str) -> dict:
    p = Path(arg)
    if not p.exists():
        # try shorthand: tag → ./runs/metrics_<tag>.json
        candidate = Path("runs") / f"metrics_{arg}.json"
        if candidate.exists():
            p = candidate
    if not p.exists():
        raise FileNotFoundError(f"cannot find {arg} (also tried runs/metrics_{arg}.json)")
    return json.loads(p.read_text())


def _delta(label: str, base, new, fmt="{:.4f}", unit=""):
    if base is None or new is None:
        return f"  {label:<28} baseline={base!s:<14}  tuned={new!s:<14}  Δ=N/A"
    diff = new - base
    pct = (diff / abs(base) * 100) if base else float("nan")
    sign = "+" if diff >= 0 else ""
    return (f"  {label:<28} baseline={fmt.format(base)}{unit:<5}  "
            f"tuned={fmt.format(new)}{unit:<5}  "
            f"Δ={sign}{fmt.format(diff)}{unit}  ({sign}{pct:.2f}%)")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", help="metrics_baseline.json path or 'baseline' tag")
    p.add_argument("tuned", help="metrics_tuned.json path or 'tuned' tag")
    p.add_argument("--json-out", action="store_true")
    args = p.parse_args(argv)

    base = _load(args.baseline)
    tuned = _load(args.tuned)

    # sanity check: same case
    if base["case"] != tuned["case"]:
        print("WARNING: cases differ between baseline and tuned!", file=sys.stderr)
        print(f"  baseline.case = {base['case']}", file=sys.stderr)
        print(f"  tuned.case    = {tuned['case']}", file=sys.stderr)

    bt = base["timing"]
    tt = tuned["timing"]

    if args.json_out:
        out = dict(
            case=base["case"],
            timing_delta=dict(
                ms_median=tt["ms_median"] - bt["ms_median"],
                speedup=bt["ms_median"] / tt["ms_median"] if tt["ms_median"] else None,
            ),
            baseline=base,
            tuned=tuned,
        )
        if base.get("msprof") and tuned.get("msprof"):
            bm = base["msprof"]
            tm = tuned["msprof"]
            out["msprof_delta"] = {
                k: (tm[k] - bm[k]) if (bm.get(k) is not None and tm.get(k) is not None) else None
                for k in ("aiv_vec_ratio", "aic_cube_ratio", "aic_mte2_ratio",
                          "aiv_time(us)", "aic_time(us)", "core_imbalance_ratio")
            }
        print(json.dumps(out, indent=2, default=str))
        return 0

    print("=" * 80)
    print(f"FA wall-clock comparison: {args.baseline}  vs  {args.tuned}")
    print(f"Case: {base['case']['name']}  "
          f"B={base['case']['batch_size']} N_q={base['case']['q_head_num']} "
          f"N_kv={base['case']['kv_head_num']} S_q={base['case']['q_seq']} "
          f"S_kv={base['case']['kv_seq']} D={base['case']['head_dim']}")
    print("=" * 80)
    print()
    print("NPU latency (per call):")
    print(_delta("ms_median", bt["ms_median"], tt["ms_median"], unit=" ms"))
    print(_delta("ms_mean",   bt["ms_mean"],   tt["ms_mean"],   unit=" ms"))
    print(_delta("ms_min",    bt["ms_min"],    tt["ms_min"],    unit=" ms"))
    print(_delta("ms_p10",    bt["ms_p10"],    tt["ms_p10"],    unit=" ms"))
    print(_delta("ms_p90",    bt["ms_p90"],    tt["ms_p90"],    unit=" ms"))
    print()
    if tt["ms_median"]:
        speedup = bt["ms_median"] / tt["ms_median"]
        print(f"Speedup (median): {speedup:.4f}x")

    # Statistical significance (Welch's t on per-iter samples)
    t_stat, p_val = _welch_t(bt.get("ms_all", []), tt.get("ms_all", []))
    if not math.isnan(t_stat):
        print(f"Welch's t-test:   t={t_stat:+.3f}  p≈{p_val:.4f}  "
              f"(baseline σ={bt.get('ms_stdev', 0):.4f}ms, "
              f"tuned σ={tt.get('ms_stdev', 0):.4f}ms)")
    print()

    bm = base.get("msprof")
    tm = tuned.get("msprof")
    if bm and tm and "error" not in bm and "error" not in tm:
        print("msprof PipeUtilization:")
        for k in ("aiv_vec_ratio", "aic_cube_ratio", "aic_mte2_ratio",
                  "aic_fixpipe_ratio", "core_imbalance_ratio"):
            print(_delta(k, bm.get(k), tm.get(k)))
        for k in ("aiv_mte2_time(us)", "aiv_mte3_time(us)",
                  "aiv_time(us)", "aic_time(us)"):
            print(_delta(k, bm.get(k), tm.get(k), unit=" us"))
        print()
        print("Diagnosis:")
        for tag, m, lbl in (("baseline", bm, "before"), ("tuned", tm, "after")):
            vec = m.get("aiv_vec_ratio") or 0
            cube = m.get("aic_cube_ratio") or 0
            mte2 = m.get("aic_mte2_ratio") or 0
            imb = m.get("core_imbalance_ratio") or 0
            tags = []
            if vec > 0.5:  tags.append(f"VEC bound({vec:.2f})")
            if cube > 0.5: tags.append(f"CUBE bound({cube:.2f})")
            if mte2 > 0.4: tags.append(f"MTE2 high({mte2:.2f})")
            if imb > 0.1:  tags.append(f"core imbalance({imb:.2f})")
            print(f"  {lbl:<6}: {', '.join(tags) if tags else 'no obvious bottleneck'}")
    elif bm or tm:
        print("msprof: skipped or failed on one side")
        if bm and "error" in bm: print(f"  baseline error: {bm['error']}")
        if tm and "error" in tm: print(f"  tuned error:    {tm['error']}")
    else:
        print("msprof: neither run captured msprof data (rerun with --msprof if needed)")
    print()
    print("-" * 80)
    delta_pct = (tt["ms_median"] - bt["ms_median"]) / bt["ms_median"] * 100
    # Decision thresholds:
    #   |Δ| < 3%      → noise regardless of p
    #   3% ≤ |Δ| < 5% → inconclusive, ask for more iters
    #   |Δ| ≥ 5%      → significant iff p < 0.01
    p_sig = (not math.isnan(p_val)) and p_val < 0.01
    abs_delta = abs(delta_pct)
    if abs_delta < 3.0:
        print(f"VERDICT: change is within noise ({delta_pct:+.2f}%, "
              f"p={p_val:.3f}). Baseline run-to-run variance is typically 3-4% "
              "on shared NPUs.")
    elif abs_delta < 5.0:
        print(f"VERDICT: Δ={delta_pct:+.2f}% (p={p_val:.3f}) — INCONCLUSIVE. "
              "Re-run with larger --iters (≥50) and/or a quieter NPU to disambiguate.")
    elif delta_pct < 0 and p_sig:
        print(f"VERDICT: tuned is FASTER by {-delta_pct:.2f}% (p={p_val:.3f}). ✓")
    elif delta_pct > 0 and p_sig:
        print(f"VERDICT: tuned REGRESSED by {delta_pct:.2f}% (p={p_val:.3f}) "
              "— investigate before merging the patch.")
    else:
        print(f"VERDICT: Δ={delta_pct:+.2f}% but p={p_val:.3f} is not "
              "strong enough (need p<0.01 beyond 5% delta).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
