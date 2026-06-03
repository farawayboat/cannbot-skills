#!/usr/bin/env python3
"""Kernel-level 性能测试（Driver + Worker 合一）。

Driver 模式（默认）：对每个 case × {reference, ascendc} 都用独立子进程跑 profiler，
避免 NPU context 互相干扰。通过 torch_npu.profiler 解析 kernel_details.csv 拿到设备侧
kernel 总时延，覆盖 PyTorch 内置 aten op (aclnnXxx) 和 AscendC 自定义 kernel，
避免 host wall-time 中的 launch / dispatch 开销。

Worker 模式（--worker）：由 driver 通过子进程调用，完成单个 (case, impl) 的 profiler 测量。

用法:
    # 与 performance.py 保持一致的调用方式
    python lingxi_perf.py --output_dir /path/to/task_dir --warmup 5 --repeats 50 --seed 0
    python lingxi_perf.py --output_dir /path/to/task_dir --output report.json --markdown report.md

    # Worker 模式（内部使用，driver 自动调用）
    python lingxi_perf.py --worker --output_dir /path/to/task_dir --case_idx 0 --impl reference ...
"""
import argparse
import importlib.util
import inspect
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

import torch
import torch.nn as nn


# ============================================================================
# 共享工具函数
# ============================================================================

def _load(path, name):
    """动态加载 Python 模块。"""
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def _find_cls(module, preferred):
    """在模块中查找 nn.Module 子类，优先匹配 preferred 名称。"""
    c = getattr(module, preferred, None)
    if inspect.isclass(c) and issubclass(c, nn.Module):
        return c
    for _, v in vars(module).items():
        if inspect.isclass(v) and issubclass(v, nn.Module) and v is not nn.Module:
            return v
    raise AttributeError(f"no nn.Module subclass found in {module.__file__}")


def _move(v, d):
    """递归将 tensor 移动到指定 device。"""
    if isinstance(v, torch.Tensor):
        return v.to(d)
    if isinstance(v, (list, tuple)):
        return type(v)(_move(x, d) for x in v)
    return v


def _clone(v):
    """递归 clone tensor。"""
    if isinstance(v, torch.Tensor):
        return v.clone()
    if isinstance(v, (list, tuple)):
        return type(v)(_clone(x) for x in v)
    return v


def _find_file(root, name):
    """递归查找文件。"""
    for r, _, files in os.walk(root):
        if name in files:
            return os.path.join(r, name)
    return None


# ============================================================================
# Worker 模式：单 case 性能测量
# ============================================================================

def _parse_kernels(profile_path, repeats):
    """解析 kernel_details.csv，返回 (avg_kernel_ms, breakdown_dict)。"""
    csv_path = _find_file(profile_path, "kernel_details.csv")
    if not csv_path:
        return None, "no_csv"
    try:
        import pandas as pd
        df = pd.read_csv(csv_path)
    except Exception as e:
        return None, f"read_err:{e}"
    if df.empty or "Duration(us)" not in df.columns:
        return None, "empty_or_bad"

    total_us = df["Duration(us)"].astype(float).sum()
    avg_ms = (total_us / repeats) / 1000.0
    breakdown = {}
    for n, g in df.groupby("Name"):
        breakdown[str(n)] = {
            "calls": int(len(g)),
            "total_us": float(g["Duration(us)"].astype(float).sum()),
            "avg_us": float(g["Duration(us)"].astype(float).mean()),
        }
    return avg_ms, breakdown


def _profile(model, inputs, warmup, repeats, tag):
    """运行 torch_npu.profiler 并解析 kernel 时延。"""
    import torch_npu

    profile_path = f"/tmp/perfk_{tag}_{int(time.time() * 1000)}_{os.getpid()}"
    if os.path.exists(profile_path):
        shutil.rmtree(profile_path, ignore_errors=True)

    exp = torch_npu.profiler._ExperimentalConfig(
        aic_metrics=None,
        profiler_level=torch_npu.profiler.ProfilerLevel.Level1,
        l2_cache=False,
        data_simplification=False,
    )
    skip_first = 1
    total = skip_first + warmup + repeats

    with torch_npu.profiler.profile(
        activities=[torch_npu.profiler.ProfilerActivity.NPU,
                    torch_npu.profiler.ProfilerActivity.CPU],
        schedule=torch_npu.profiler.schedule(
            wait=0, warmup=warmup, active=repeats, repeat=1, skip_first=skip_first
        ),
        on_trace_ready=torch_npu.profiler.tensorboard_trace_handler(profile_path),
        record_shapes=False,
        experimental_config=exp,
    ) as prof:
        for _ in range(total):
            with torch.no_grad():
                _ = model(*inputs)
            prof.step()
            torch.npu.synchronize()

    avg_ms, breakdown = None, "init"
    for i in range(30):
        time.sleep(0.2)                     # 200ms 轮询，比 1s 盲等更紧凑
        avg_ms, breakdown = _parse_kernels(profile_path, repeats)
        if avg_ms is not None:
            break
    shutil.rmtree(profile_path, ignore_errors=True)
    return avg_ms, breakdown


def _profile_single_impl(out_dir, case_idx, impl, warmup, repeats, seed, device,
                         init_args=None, input_groups=None):
    """测量单个 impl（reference 或 ascendc）的 kernel 时延。

    init_args / input_groups 可由调用方预加载传入（both 模式共用），避免重复 import。
    """
    if impl == "reference":
        mod = _load(out_dir / "model.py", "ref_mod")
        cls = _find_cls(mod, "Model")
    else:
        mod = _load(out_dir / "model_new_ascendc.py", "asc_mod")
        cls = _find_cls(mod, "ModelNew")

    torch.manual_seed(seed)
    if hasattr(torch, "npu"):
        torch.npu.manual_seed(seed)

    if init_args is None:
        init_args = getattr(_load(out_dir / "model.py", "ref_for_init"),
                            "get_init_inputs", lambda: [])()
    if input_groups is None:
        input_groups = _load(out_dir / "model.py", "ref_for_inputs").get_input_groups()

    model = cls(*_clone(init_args)).to(device).eval()
    inputs = _move(_clone(input_groups[case_idx]), device)

    avg_ms, breakdown = _profile(model, inputs, warmup, repeats,
                                 f"{impl}_c{case_idx}")
    return {
        "avg_kernel_ms": avg_ms,
        "breakdown": breakdown if isinstance(breakdown, dict) else None,
        "error": None if avg_ms is not None else str(breakdown),
    }


def worker_main():
    """Worker 入口：测量单个 (case_idx, impl) 的 kernel 时延。"""
    ap = argparse.ArgumentParser()
    ap.add_argument("--output_dir", required=True)
    ap.add_argument("--case_idx", type=int, required=True)
    ap.add_argument("--impl", choices=["reference", "ascendc", "both"], required=True)
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--repeats", type=int, default=50)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--device", type=int, default=None,
                    help="NPU 设备 id；默认跟随 ASCEND_RT_VISIBLE_DEVICES，否则使用 npu:0")
    args = ap.parse_args()

    # 若显式传入 --device，覆写环境变量；driver 已通过 env 传入时会命中
    if args.device is not None:
        os.environ["ASCEND_RT_VISIBLE_DEVICES"] = str(args.device)

    out_dir = Path(args.output_dir).resolve()
    sys.path.insert(0, str(out_dir / "kernel" / "build"))
    sys.path.insert(0, str(out_dir))

    if args.impl == "both":
        # ref 和 asc 在同一个子进程内先后测量，避免两次子进程冷启动
        # 预加载 init_args / input_groups，ref 和 asc 共用，省去重复 import model.py
        ref_mod = _load(out_dir / "model.py", "ref_for_both")
        init_args = getattr(ref_mod, "get_init_inputs", lambda: [])()
        input_groups = getattr(ref_mod, "get_input_groups",
                               getattr(ref_mod, "get_inputs", lambda: [[]]))()
        device = torch.device("npu")
        ref_res = _profile_single_impl(out_dir, args.case_idx, "reference",
                                       args.warmup, args.repeats, args.seed, device,
                                       init_args=init_args, input_groups=input_groups)
        asc_res = _profile_single_impl(out_dir, args.case_idx, "ascendc",
                                       args.warmup, args.repeats, args.seed, device,
                                       init_args=init_args, input_groups=input_groups)
        result = {
            "case_idx": args.case_idx,
            "impl": "both",
            "ref": ref_res,
            "asc": asc_res,
        }
    else:
        device = torch.device("npu")
        res = _profile_single_impl(out_dir, args.case_idx, args.impl,
                                   args.warmup, args.repeats, args.seed, device)
        result = {
            "case_idx": args.case_idx,
            "impl": args.impl,
            "avg_kernel_ms": res["avg_kernel_ms"],
            "breakdown": res["breakdown"],
            "error": res["error"],
        }
    print("__RESULT_JSON__" + json.dumps(result))


# ============================================================================
# Driver 模式：编排与汇总
# ============================================================================

def pick_idle_npu(default=0):
    """解析 `npu-smi info` 选空闲的 NPU（按 AICore% + HBM/显存占用排序）。失败回退 default。"""
    try:
        p = subprocess.run(["npu-smi", "info"], capture_output=True, text=True, timeout=10)
        if p.returncode != 0:
            return default
    except Exception:
        return default

    devices = {}
    cur = None
    head_re = re.compile(r"^\|\s+(\d+)\s+\S+\s+\|\s+\w+\s+\|")
    bus_re = re.compile(
        r"^\|\s+\d+\s+\|\s+[0-9A-Fa-f:.]+\s+\|\s+(\d+)\s+(\d+)\s*/\s*(\d+)(?:\s+(\d+)\s*/\s*(\d+))?"
    )
    for line in p.stdout.splitlines():
        m2 = bus_re.match(line)
        if m2 and cur is not None:
            aicore = int(m2.group(1))
            mem_used = int(m2.group(2))
            mem_total = max(int(m2.group(3)), 1)
            hbm_used = int(m2.group(4)) if m2.group(4) else 0
            hbm_total = max(int(m2.group(5)), 1) if m2.group(5) else 1
            mem_ratio = max(mem_used / mem_total, hbm_used / hbm_total)
            devices[cur] = (aicore, mem_ratio)
            cur = None
            continue
        m1 = head_re.match(line)
        if m1:
            cur = int(m1.group(1))

    if not devices:
        return default
    best_id, _ = min(devices.items(), key=lambda kv: (kv[1][0], kv[1][1]))
    return best_id


def _run_single(out_dir, idx, impl, warmup, repeats, seed, device_id):
    """启动子进程测量单个 (case, impl)，返回解析后的结果 dict。"""
    cmd = [
        sys.executable, os.path.abspath(__file__), "--worker",
        "--output_dir", str(out_dir),
        "--case_idx", str(idx),
        "--impl", impl,
        "--warmup", str(warmup),
        "--repeats", str(repeats),
        "--seed", str(seed),
    ]
    env = os.environ.copy()
    env["ASCEND_RT_VISIBLE_DEVICES"] = str(device_id)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, env=env)
    for line in proc.stdout.splitlines():
        if line.startswith("__RESULT_JSON__"):
            return json.loads(line[len("__RESULT_JSON__"):])
    return {
        "case_idx": idx,
        "impl": impl,
        "avg_kernel_ms": None,
        "error": f"no_result; stderr_tail={proc.stderr[-300:]}",
    }


def _report_to_markdown(report):
    """将性能报告转为 markdown 格式（与 performance.py 一致）。"""
    lines = []
    lines.append("## Performance Analysis")
    lines.append("")
    lines.append(f"- **Operator**: {report['task']}")
    lines.append(f"- **Device**: npu:{report['device_id']} (source={report['device_select_source']})")
    lines.append(f"- **Warmup**: {report['warmup']}")
    lines.append(f"- **Repeats**: {report['repeats']}")
    lines.append(f"- **Seed**: {report['seed']}")
    lines.append(f"- **Timing method**: {report['timing_method']}")
    lines.append("")

    if report.get("per_case"):
        lines.append("### Per-Case Speedup")
        lines.append("")
        lines.append("| case | shape | dtype | reference (ms) | ascendc (ms) | speedup |")
        lines.append("|------|-------|-------|---------------|-------------|---------|")
        for case in report["per_case"]:
            shape = case.get("shape", "?")
            dtype = case.get("dtype", "?")
            ref = case.get("ref_kernel_ms")
            asc = case.get("asc_kernel_ms")
            sp = case.get("speedup")
            ref_str = f"{ref:.4f}" if ref is not None else "N/A"
            asc_str = f"{asc:.4f}" if asc is not None else "N/A"
            sp_str = f"{sp:.2f}x" if sp is not None else "N/A"
            lines.append(f"| {case['case']} | {shape} | {dtype} | {ref_str} | {asc_str} | {sp_str} |")
        lines.append("")

    if report.get("geomean_speedup") is not None:
        lines.append("### Summary")
        lines.append("")
        lines.append("| Metric | Value |")
        lines.append("|--------|-------|")
        lines.append(f"| Geomean speedup | {report['geomean_speedup']:.2f}x (主指标) |")
        lines.append(f"| Mean speedup | {report['mean_speedup']:.2f}x |")
        lines.append(f"| Median speedup | {report['median_speedup']:.2f}x |")
        lines.append(f"| Min / Max speedup | {report['min_speedup']:.2f}x / {report['max_speedup']:.2f}x |")
        if report.get("mean_ref_ms") is not None:
            lines.append(f"| Ref mean / median | {report['mean_ref_ms']:.4f} / {report['median_ref_ms']:.4f} ms |")
            lines.append(f"| Asc mean / median | {report['mean_asc_ms']:.4f} / {report['median_asc_ms']:.4f} ms |")
            lines.append(f"| Ref / Asc total | {report['total_ref_ms']:.4f} / {report['total_asc_ms']:.4f} ms |")
            lines.append(f"| Total speedup (Σref/Σasc) | {report['total_speedup']:.2f}x |")
        lines.append(f"| Valid cases | {report['n_cases_valid']}/{report['n_cases_total']} |")
        lines.append("")

    return "\n".join(lines)


def _report_to_text(report):
    """生成与打屏输出一致的文本报告，用于保存 performance.log。"""
    lines = []
    lines.append("=" * 100)
    lines.append(f"Kernel-level Performance: {report['task']}  "
                 f"(warmup={report['warmup']}, repeats={report['repeats']}, seed={report['seed']})")
    lines.append("=" * 100)
    lines.append(f"{'Case':<5} {'Shape':<35} {'dtype':<10} {'Ref(ms)':>12} {'Asc(ms)':>12} {'Speedup':>10}")
    lines.append("-" * 100)

    for case in report.get("per_case", []):
        shape = case.get("shape", "?")
        dtype = case.get("dtype", "?")
        ref_ms = case.get("ref_kernel_ms")
        asc_ms = case.get("asc_kernel_ms")
        sp = case.get("speedup")
        if ref_ms is not None and asc_ms is not None and sp is not None:
            lines.append(f"{case['case']:<5} {shape:<35} {dtype:<10} {ref_ms:>12.6f} {asc_ms:>12.6f} {sp:>9.2f}x")
        else:
            ref_str = f"{ref_ms:.6f}" if ref_ms is not None else "N/A"
            asc_str = f"{asc_ms:.6f}" if asc_ms is not None else "N/A"
            ref_err = case.get("ref_error", "")
            asc_err = case.get("asc_error", "")
            lines.append(f"{case['case']:<5} {shape:<35} {dtype:<10} "
                         f"{ref_str:>12} {asc_str:>12} "
                         f"{'N/A':>10}  (ref_err={ref_err}, asc_err={asc_err})")

    lines.append("-" * 100)
    if report.get("geomean_speedup") is not None:
        lines.append("--- Speedup ---")
        lines.append(f"  Geomean : {report['geomean_speedup']:.2f}x  ← 主指标")
        lines.append(f"  Mean    : {report['mean_speedup']:.2f}x")
        lines.append(f"  Median  : {report['median_speedup']:.2f}x")
        lines.append(f"  Min/Max : {report['min_speedup']:.2f}x / {report['max_speedup']:.2f}x")
        lines.append(f"  Valid   : {report['n_cases_valid']}/{report['n_cases_total']}")
    if report.get("mean_ref_ms") is not None:
        lines.append("--- Kernel Time (ms) ---")
        lines.append(f"  Ref  mean/median/total : {report['mean_ref_ms']:.4f} / {report['median_ref_ms']:.4f} / {report['total_ref_ms']:.4f}")
        lines.append(f"  Asc  mean/median/total : {report['mean_asc_ms']:.4f} / {report['median_asc_ms']:.4f} / {report['total_asc_ms']:.4f}")
        lines.append(f"  Total speedup (Σref/Σasc) : {report['total_speedup']:.2f}x")
    lines.append("=" * 100)

    # kernel breakdown
    for case in report.get("per_case", []):
        ref_bd = case.get("ref_breakdown")
        asc_bd = case.get("asc_breakdown")
        if ref_bd or asc_bd:
            lines.append(f"\n[case {case['case']}] {case.get('shape','?')} {case.get('dtype','?')}")
            if ref_bd:
                lines.append("  REF kernels:")
                for k, v in ref_bd.items():
                    lines.append(f"    {k:<45} calls={v['calls']:<3} total={v['total_us']:>8.2f}us  avg={v['avg_us']:>7.3f}us")
            if asc_bd:
                lines.append("  ASC kernels:")
                for k, v in asc_bd.items():
                    lines.append(f"    {k:<45} calls={v['calls']:<3} total={v['total_us']:>8.2f}us  avg={v['avg_us']:>7.3f}us")

    return "\n".join(lines)


def driver_main():
    """Driver 入口：遍历 cases，汇总性能报告。"""
    ap = argparse.ArgumentParser(
        description="Kernel-level Performance Test (Driver + Worker)"
    )
    # 同时支持位置参数和 --output_dir 两种调用方式
    ap.add_argument("output_dir_pos", nargs="?", default=None,
                    help=argparse.SUPPRESS)
    ap.add_argument("--output_dir", default=None,
                    help="算子输出目录（包含 model.py, model_new_ascendc.py, .json）")
    ap.add_argument("--warmup", type=int, default=5,
                    help="warmup 次数（默认 5）")
    ap.add_argument("--repeats", type=int, default=50,
                    help="正式测试次数（默认 50）")
    ap.add_argument("--seed", type=int, default=0,
                    help="随机种子（默认 0）")
    ap.add_argument("--retry", type=int, default=2,
                    help="单 case 解析失败重试次数（默认 2）")
    ap.add_argument("--output", help="输出 JSON 报告文件路径")
    ap.add_argument("--markdown", help="输出 Markdown 报告文件路径（用于 trace.md）")
    ap.add_argument("--device", type=int, default=None,
                    help="NPU 设备 id；未指定时自动选择空闲卡（按 AICore%% 最低）")
    args = ap.parse_args()

    # 解析 output_dir：位置参数 或 --output_dir，二者至少提供一个
    out_dir_str = args.output_dir_pos or args.output_dir
    if not out_dir_str:
        ap.error("必须指定 output_dir（位置参数或 --output_dir）")
    out_dir = Path(out_dir_str).resolve()

    # 设备选择：显式 --device > 环境变量 ASCEND_RT_VISIBLE_DEVICES > 自动挑空闲卡
    if args.device is not None:
        device_id = args.device
        device_src = "cli"
    elif os.environ.get("ASCEND_RT_VISIBLE_DEVICES"):
        device_id = int(os.environ["ASCEND_RT_VISIBLE_DEVICES"].split(",")[0])
        device_src = "env"
    else:
        device_id = pick_idle_npu(default=0)
        device_src = "auto"
    print(f"[INFO] Using NPU device {device_id} (source={device_src})")

    # 读取 cases
    json_files = sorted(out_dir.glob("*.json"))
    json_path = next((f for f in json_files if not f.name.endswith(".bak")), None)
    cases = []
    if json_path:
        with open(json_path) as f:
            cases = [json.loads(line) for line in f if line.strip()]
    n_cases = len(cases)

    print("=" * 100)
    print(f"Kernel-level Performance: {out_dir.name}  "
          f"(warmup={args.warmup}, repeats={args.repeats}, seed={args.seed})")
    print("=" * 100)
    print(f"{'Case':<5} {'Shape':<35} {'dtype':<10} {'Ref(ms)':>12} {'Asc(ms)':>12} {'Speedup':>10}")
    print("-" * 100)

    rows = []
    speedups = []
    ref_times = []   # 有效 case 的 ref 平均时延 (ms)
    asc_times = []   # 有效 case 的 asc 平均时延 (ms)
    for idx in range(n_cases):
        # ref + asc 在同一子进程内测量，子进程数减半
        both_res = None
        for _ in range(1 + args.retry):
            both_res = _run_single(out_dir, idx, "both",
                                   args.warmup, args.repeats, args.seed, device_id)
            if isinstance(both_res, dict) and "ref" in both_res:
                ref_res = both_res["ref"]
                asc_res = both_res["asc"]
                if (ref_res.get("avg_kernel_ms") is not None and
                        asc_res.get("avg_kernel_ms") is not None):
                    break
            else:
                # 子进程整体失败，将顶层 error 注入 ref/asc 供后续展示
                err = both_res.get("error", "no_result") if isinstance(both_res, dict) else "no_result"
                ref_res = {"avg_kernel_ms": None, "error": err}
                asc_res = {"avg_kernel_ms": None, "error": err}

        shape = str(cases[idx]["inputs"][0]["shape"]) if idx < len(cases) else "?"
        dtype = cases[idx]["inputs"][0]["dtype"] if idx < len(cases) else "?"
        ref_ms = ref_res.get("avg_kernel_ms")
        asc_ms = asc_res.get("avg_kernel_ms")

        if ref_ms is not None and asc_ms is not None and asc_ms > 0:
            sp = ref_ms / asc_ms
            speedups.append(sp)
            ref_times.append(ref_ms)
            asc_times.append(asc_ms)
            print(f"{idx:<5} {shape:<35} {dtype:<10} {ref_ms:>12.6f} {asc_ms:>12.6f} {sp:>9.2f}x")
        else:
            print(f"{idx:<5} {shape:<35} {dtype:<10} "
                  f"{'N/A' if ref_ms is None else f'{ref_ms:.6f}':>12} "
                  f"{'N/A' if asc_ms is None else f'{asc_ms:.6f}':>12} "
                  f"{'N/A':>10}  (ref_err={ref_res.get('error')}, asc_err={asc_res.get('error')})")

        rows.append({
            "case": idx, "shape": shape, "dtype": dtype,
            "ref_kernel_ms": ref_ms, "asc_kernel_ms": asc_ms,
            "speedup": (ref_ms / asc_ms) if (ref_ms and asc_ms and asc_ms > 0) else None,
            "ref_breakdown": ref_res.get("breakdown") if isinstance(ref_res.get("breakdown"), dict) else None,
            "asc_breakdown": asc_res.get("breakdown") if isinstance(asc_res.get("breakdown"), dict) else None,
            "ref_error": ref_res.get("error"),
            "asc_error": asc_res.get("error"),
        })

    summary = {
        "task": out_dir.name,
        "task_dir": str(out_dir),
        "n_cases_total": n_cases,
        "n_cases_valid": len(speedups),
        # 加速比统计
        "geomean_speedup": statistics.geometric_mean(speedups) if speedups else None,
        "mean_speedup": statistics.mean(speedups) if speedups else None,
        "median_speedup": statistics.median(speedups) if speedups else None,
        "min_speedup": min(speedups) if speedups else None,
        "max_speedup": max(speedups) if speedups else None,
        # 平均时延统计（ms）
        "mean_ref_ms": statistics.mean(ref_times) if ref_times else None,
        "median_ref_ms": statistics.median(ref_times) if ref_times else None,
        "total_ref_ms": sum(ref_times) if ref_times else None,
        "mean_asc_ms": statistics.mean(asc_times) if asc_times else None,
        "median_asc_ms": statistics.median(asc_times) if asc_times else None,
        "total_asc_ms": sum(asc_times) if asc_times else None,
        "total_speedup": (sum(ref_times) / sum(asc_times))
        if (ref_times and asc_times and sum(asc_times) > 0) else None,
        "warmup": args.warmup,
        "repeats": args.repeats,
        "seed": args.seed,
        "device_id": device_id,
        "device_select_source": device_src,
        "timing_method": "torch_npu.profiler.kernel_details",
        "per_case": rows,
    }

    print("-" * 100)
    if speedups:
        print("--- Speedup ---")
        print(f"  Geomean : {summary['geomean_speedup']:.2f}x  ← 主指标")
        print(f"  Mean    : {summary['mean_speedup']:.2f}x")
        print(f"  Median  : {summary['median_speedup']:.2f}x")
        print(f"  Min/Max : {summary['min_speedup']:.2f}x / {summary['max_speedup']:.2f}x")
        print(f"  Valid   : {len(speedups)}/{n_cases}")
    if ref_times:
        print("--- Kernel Time (ms) ---")
        print(f"  Ref  mean/median/total : {summary['mean_ref_ms']:.4f} / {summary['median_ref_ms']:.4f} / {summary['total_ref_ms']:.4f}")
        print(f"  Asc  mean/median/total : {summary['mean_asc_ms']:.4f} / {summary['median_asc_ms']:.4f} / {summary['total_asc_ms']:.4f}")
        print(f"  Total speedup (Σref/Σasc) : {summary['total_speedup']:.2f}x")
    print("=" * 100)
    print("\nKernel breakdown:")
    for r in rows:
        if r["ref_breakdown"] or r["asc_breakdown"]:
            print(f"\n[case {r['case']}] {r['shape']} {r['dtype']}")
            if r["ref_breakdown"]:
                print("  REF kernels:")
                for k, v in r["ref_breakdown"].items():
                    print(f"    {k:<45} calls={v['calls']:<3} total={v['total_us']:>8.2f}us  avg={v['avg_us']:>7.3f}us")
            if r["asc_breakdown"]:
                print("  ASC kernels:")
                for k, v in r["asc_breakdown"].items():
                    print(f"    {k:<45} calls={v['calls']:<3} total={v['total_us']:>8.2f}us  avg={v['avg_us']:>7.3f}us")

    # --output：若为目录则自动拼接文件名（与 performance.py 行为一致）
    if args.output:
        if os.path.isdir(args.output):
            save_path = os.path.join(args.output, "performance.json")
        else:
            save_path = args.output
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        print(f"\n[INFO] JSON report saved to: {save_path}")

    # 始终在 output_dir 下保存一份打屏日志
    log_path = out_dir / "performance.log"
    with open(log_path, "w", encoding="utf-8") as f:
        f.write(_report_to_text(summary))
    print(f"\n[INFO] Console report saved to: {log_path}")

    # --output：若为目录则自动拼接文件名（与 performance.py 行为一致）
    if args.output:
        if os.path.isdir(args.output):
            save_path = os.path.join(args.output, "performance.json")
        else:
            save_path = args.output
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        print(f"[INFO] JSON report saved to: {save_path}")

    # --markdown：输出 markdown 报告（与 performance.py 行为一致）
    if args.markdown:
        md = _report_to_markdown(summary)
        with open(args.markdown, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"[INFO] Markdown report saved to: {args.markdown}")


# ============================================================================
# 入口分发
# ============================================================================

if __name__ == "__main__":
    if "--worker" in sys.argv:
        sys.argv.remove("--worker")
        worker_main()
    else:
        driver_main()
