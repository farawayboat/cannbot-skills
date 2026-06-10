#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run a single FA case on NPU N times, optionally collect msprof
PipeUtilization, and emit a metrics.json for compare_runs.py.

Use:

    python3 run_benchmark.py --tag baseline                # CPU-side timing only
    python3 run_benchmark.py --tag baseline --msprof       # also collect PipeUtilization

Output:

    metrics_<tag>.json  in --output-dir (default: ./runs)

Requires torch_npu and a working NPU device. Does NOT modify any C++ source
or rebuild — that is the operator-side change you apply between baseline and
tuned runs.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional


CASE = dict(
    name="gqa_prefill_long_skv",
    batch_size=2,
    q_head_num=8,
    kv_head_num=4,
    q_seq=32,
    kv_seq=16384,
    head_dim=128,
    dtype="float16",
    in_layout="BNSD",
    block_size=128,
    cache_layout="BBH",
)


def _build_inputs(case: dict, device: str = "npu"):
    import torch
    import torch_npu  # noqa: F401  (import side effect: register npu backend)

    dtype = dict(float16=torch.float16, bfloat16=torch.bfloat16)[case["dtype"]]
    B = case["batch_size"]
    Nq = case["q_head_num"]
    Nkv = case["kv_head_num"]
    Sq = case["q_seq"]
    Skv = case["kv_seq"]
    D = case["head_dim"]
    bsz = case["block_size"]

    # actual sequence lengths
    act_seq_q = [Sq] * B
    g = torch.Generator().manual_seed(20260422)
    act_seq_kv = torch.randint(low=Skv, high=Skv + 1, size=(B,), dtype=torch.int32,
                               generator=g)

    # max blocks needed across batches; pad block_table to common length per batch
    max_kv_per_batch = int(act_seq_kv.max().item())
    blocks_per_batch = (max_kv_per_batch + bsz - 1) // bsz
    total_blocks = blocks_per_batch * B + 4  # small slack
    block_table = torch.arange(total_blocks, dtype=torch.int32).reshape(-1)
    bt = torch.full((B, blocks_per_batch), -1, dtype=torch.int32)
    cursor = 0
    for b in range(B):
        n_blk = (int(act_seq_kv[b].item()) + bsz - 1) // bsz
        bt[b, :n_blk] = block_table[cursor:cursor + n_blk]
        cursor += n_blk
    block_table = bt.npu()

    if case["in_layout"] == "BNSD":
        query = torch.randn(B, Nq, Sq, D, dtype=dtype).npu()
    else:
        query = torch.randn(B, Sq, Nq, D, dtype=dtype).npu()

    # cache_layout BBH = (total_blocks, block_size, Nkv * D)
    k_cache = torch.randn(total_blocks, bsz, Nkv * D, dtype=dtype).npu()
    v_cache = torch.randn(total_blocks, bsz, Nkv * D, dtype=dtype).npu()
    return query, k_cache, v_cache, block_table, act_seq_q, act_seq_kv


def _call_fia(case, query, k_cache, v_cache, block_table, act_seq_q, act_seq_kv):
    import torch_npu
    scale = 1.0 / (case["head_dim"] ** 0.5)
    out, _ = torch_npu.npu_fused_infer_attention_score(
        query, k_cache, v_cache,
        actual_seq_lengths=act_seq_q,
        actual_seq_lengths_kv=act_seq_kv,
        num_heads=case["q_head_num"],
        num_key_value_heads=case["kv_head_num"],
        input_layout=case["in_layout"],
        scale=scale,
        pre_tokens=65535,
        next_tokens=65535,
        block_table=block_table,
        block_size=case["block_size"],
    )
    return out


def time_iters(case: dict, iters: int = 20, warmup: int = 5) -> dict:
    import torch
    inputs = _build_inputs(case)

    # warmup
    for _ in range(warmup):
        _call_fia(case, *inputs)
    torch.npu.synchronize()

    # timed runs (use NPU events for accuracy)
    starts = [torch.npu.Event(enable_timing=True) for _ in range(iters)]
    ends = [torch.npu.Event(enable_timing=True) for _ in range(iters)]
    for i in range(iters):
        starts[i].record()
        _call_fia(case, *inputs)
        ends[i].record()
    torch.npu.synchronize()

    times_ms = [s.elapsed_time(e) for s, e in zip(starts, ends)]
    times_ms_sorted = sorted(times_ms)
    median = times_ms_sorted[len(times_ms_sorted) // 2]
    mean = sum(times_ms) / len(times_ms)
    p10 = times_ms_sorted[max(0, int(len(times_ms_sorted) * 0.1) - 1)]
    p90 = times_ms_sorted[min(len(times_ms_sorted) - 1, int(len(times_ms_sorted) * 0.9))]
    variance = sum((t - mean) ** 2 for t in times_ms) / max(1, len(times_ms) - 1)
    stdev = variance ** 0.5
    return dict(
        iters=iters, warmup=warmup,
        ms_mean=mean, ms_median=median, ms_min=min(times_ms),
        ms_max=max(times_ms), ms_p10=p10, ms_p90=p90,
        ms_stdev=stdev,
        ms_all=times_ms,
    )


def _msprof_outdir(tag: str, base: Path) -> Path:
    d = base / f"msprof_{tag}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def collect_msprof(case: dict, tag: str, output_dir: Path,
                   iters: int = 5, warmup: int = 2) -> dict:
    """Re-launch this same script in --msprof-child mode under msprof.

    Uses real-NPU profiling (`msprof --application` mode) rather than the
    simulator path (`msprof op simulator`, which runs on cannsim and would
    invalidate the wall-clock measurement).
    """
    msprof = os.environ.get("MSPROF", "msprof")
    out_dir = _msprof_outdir(tag, output_dir)
    case_json = out_dir / "case.json"
    case_json.write_text(json.dumps(dict(case=case, iters=iters, warmup=warmup)))
    child = [
        sys.executable, os.path.abspath(__file__),
        "--msprof-child", str(case_json),
    ]
    # Real-NPU profiling: --ai-core=on enables AIC/AIV counters;
    # --aic-metrics selects the counter set.
    cmd = [
        msprof,
        "--output=" + str(out_dir),
        "--ai-core=on",
        "--aic-metrics=PipeUtilization",
        "--task-time=on",
        "--application=" + " ".join(child),
    ]
    try:
        proc = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=600)
    except FileNotFoundError:
        return {"error": f"msprof binary not found: {msprof}"}
    except subprocess.TimeoutExpired:
        return {"error": "msprof timed out"}

    # Export the raw trace to CSV. msprof writes numbered PROF_* subdirs per
    # run; we hand each one to `msprof --export=on` to generate summary CSVs.
    prof_dirs = sorted([d for d in out_dir.iterdir()
                        if d.is_dir() and d.name.startswith("PROF_")])
    export_stderr: list = []
    for pd in prof_dirs:
        ex_cmd = [msprof, "--export=on", "--output=" + str(pd)]
        try:
            ex = subprocess.run(ex_cmd, check=False, capture_output=True,
                                text=True, timeout=300)
            if ex.returncode != 0:
                export_stderr.append(
                    f"export {pd.name} rc={ex.returncode}: "
                    + (ex.stderr or "").splitlines()[-1:][0] if ex.stderr else "")
        except Exception as e:
            export_stderr.append(f"export {pd.name} failed: {e}")

    metrics = parse_msprof_output(out_dir)
    metrics["msprof_returncode"] = proc.returncode
    if export_stderr:
        metrics["export_stderr"] = export_stderr
    if proc.returncode != 0:
        metrics["msprof_stderr_tail"] = (proc.stderr or "").splitlines()[-20:]
        metrics["msprof_stdout_tail"] = (proc.stdout or "").splitlines()[-10:]
    return metrics


def parse_msprof_output(out_dir: Path) -> dict:
    """Find the PipeUtilization CSV under msprof's nested output directory and
    extract aiv_vec_ratio / aic_cube_ratio / aiv_mte2_time / aiv_time / aic_time
    aggregated across cores (mean).

    On environments where `msprof --export=on` cannot produce summary CSVs
    (typically due to directory permission rejection: 'writable by any other
    users'), this function returns a structured error rather than raising —
    the wall-clock measurement remains valid without msprof counters.
    """
    pipe_csv = None
    for p in out_dir.rglob("PipeUtilization*.csv"):
        pipe_csv = p
        break
    if pipe_csv is None:
        # Probe common alternate names emitted by different CANN versions.
        for pat in ("op_summary*.csv", "aicore_metrics*.csv",
                    "task_time*.csv", "op_statistic*.csv"):
            for p in out_dir.rglob(pat):
                pipe_csv = p
                break
            if pipe_csv:
                break
    if pipe_csv is None:
        # List what IS present to aid debugging.
        found = []
        for p in out_dir.rglob("*"):
            if p.is_file() and p.suffix in (".csv", ".json"):
                found.append(str(p.relative_to(out_dir)))
                if len(found) >= 8:
                    break
        return {
            "error": "PipeUtilization CSV not found (msprof --export may have "
                     "failed; common cause: output dir permissions rejected "
                     "by msprof)",
            "search_root": str(out_dir),
            "files_present_sample": found,
        }

    import csv
    rows = list(csv.DictReader(pipe_csv.open("r", encoding="utf-8", errors="ignore")))
    if not rows:
        return {"error": "PipeUtilization CSV empty", "csv": str(pipe_csv)}

    def _avg(field: str) -> Optional[float]:
        xs = []
        for r in rows:
            v = r.get(field, "").strip()
            if v in ("", "-", "N/A"):
                continue
            try:
                xs.append(float(v))
            except ValueError:
                continue
        return sum(xs) / len(xs) if xs else None

    fields = [
        "aiv_vec_ratio", "aic_cube_ratio", "aic_mte2_ratio", "aic_fixpipe_ratio",
        "aiv_mte2_time(us)", "aiv_mte3_time(us)", "aiv_time(us)", "aic_time(us)",
        "aiv_total_cycles", "aic_total_cycles",
    ]
    metrics = {f: _avg(f) for f in fields}
    times = [r.get("aiv_time(us)", "").strip() for r in rows]
    times_f = [float(x) for x in times if x not in ("", "-", "N/A") and x.replace(".", "", 1).isdigit()]
    if times_f:
        metrics["aiv_time_us_max"] = max(times_f)
        metrics["aiv_time_us_min"] = min(times_f)
        spread = (max(times_f) - min(times_f)) / max(max(times_f), 1e-9)
        metrics["core_imbalance_ratio"] = spread
    metrics["pipe_csv_path"] = str(pipe_csv)
    metrics["row_count"] = len(rows)
    return metrics


def msprof_child_main(case_json_path: str) -> int:
    payload = json.loads(Path(case_json_path).read_text())
    case = payload["case"]
    iters = payload.get("iters", 5)
    warmup = payload.get("warmup", 2)
    inputs = _build_inputs(case)
    for _ in range(warmup):
        _call_fia(case, *inputs)
    import torch
    torch.npu.synchronize()
    for _ in range(iters):
        _call_fia(case, *inputs)
    torch.npu.synchronize()
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tag", required=False, default=None,
                   help="run tag, used as filename suffix (e.g. baseline / tuned)")
    p.add_argument("--iters", type=int, default=20)
    p.add_argument("--warmup", type=int, default=5)
    p.add_argument("--msprof", action="store_true",
                   help="also run msprof simulator and parse PipeUtilization")
    p.add_argument("--msprof-iters", type=int, default=5)
    p.add_argument("--output-dir", default="./runs")
    p.add_argument("--msprof-child", default=None,
                   help=argparse.SUPPRESS)  # internal: child process under msprof
    args = p.parse_args(argv)

    if args.msprof_child:
        return msprof_child_main(args.msprof_child)

    if not args.tag:
        print("--tag is required (e.g. --tag baseline)", file=sys.stderr)
        return 2

    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"[run_benchmark] tag={args.tag}  iters={args.iters}  warmup={args.warmup}  "
          f"msprof={args.msprof}")
    t0 = time.time()
    timing = time_iters(CASE, iters=args.iters, warmup=args.warmup)
    timing_secs = time.time() - t0

    msprof_metrics = None
    if args.msprof:
        print("[run_benchmark] launching msprof child process ...")
        msprof_metrics = collect_msprof(CASE, args.tag, output_dir,
                                        iters=args.msprof_iters,
                                        warmup=max(1, args.warmup // 2))

    result = dict(
        tag=args.tag,
        case=CASE,
        host_wall_seconds=timing_secs,
        timing=timing,
        msprof=msprof_metrics,
    )
    out_path = output_dir / f"metrics_{args.tag}.json"
    out_path.write_text(json.dumps(result, indent=2))
    print(f"[run_benchmark] wrote {out_path}")
    print(f"[run_benchmark] median NPU latency: {timing['ms_median']:.4f} ms  "
          f"(p10={timing['ms_p10']:.4f} p90={timing['ms_p90']:.4f})")
    if msprof_metrics and "error" not in msprof_metrics:
        for k in ("aiv_vec_ratio", "aic_cube_ratio", "aic_mte2_ratio", "core_imbalance_ratio"):
            v = msprof_metrics.get(k)
            if v is not None:
                print(f"[run_benchmark]   {k} = {v:.4f}")
    elif msprof_metrics:
        print(f"[run_benchmark]   msprof error: {msprof_metrics.get('error')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
