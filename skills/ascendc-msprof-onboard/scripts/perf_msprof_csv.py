#!/usr/bin/env python3
"""Parse msprof op on-board profiling CSV output and generate a Markdown performance report.

Usage:
    python3 perf_msprof_csv.py <OPPROF_dir> [-o <output_file>]

The script reads all CSV files from an OPPROF_{timestamp}_XXX directory and generates
a unified performance report with bottleneck analysis, core balance assessment,
and optimization recommendations.

Only PipeUtilization.csv is required; other CSV files are optional.
"""

import argparse
import csv
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple

# Thresholds for performance assessment
THRESHOLDS = {
    "core_balance_warn": 10.0,       # % diff for warning
    "core_balance_critical": 30.0,   # % diff for critical
    "vec_bound": 50.0,               # vec_ratio threshold for VEC bound
    "mte2_bound": 50.0,              # mte2_ratio threshold for MTE2 bound
    "scalar_bound": 30.0,            # scalar_ratio threshold for SCALAR bound
    "fixpipe_warn": 5.0,             # fixpipe_ratio warning
    "fixpipe_critical": 15.0,        # fixpipe_ratio critical
    "icache_warn": 5.0,
    "icache_critical": 15.0,
    "bank_cflt_warn": 5.0,
    "bank_cflt_critical": 15.0,
    "l2_hit_good": 80.0,
    "l2_hit_warn": 50.0,
    "bw_usage_good": 60.0,
    "bw_usage_warn": 30.0,
}


def read_csv(path: str) -> List[Dict[str, str]]:
    """Read a CSV file and return list of row dicts. Returns [] if file missing."""
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        return list(reader)


def safe_float(val: Any, default: float = 0.0) -> float:
    """Convert a value to float safely."""
    if val is None or val == "" or val == "N/A":
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def find_field(row: Dict[str, str], patterns: List[str]) -> Optional[float]:
    """Find a field in a row by trying multiple possible column names."""
    for pat in patterns:
        for key in row:
            if pat in key.lower():
                return safe_float(row[key])
    return None


def format_duration(us: float) -> str:
    """Format microseconds to human-readable string."""
    if us >= 1_000_000:
        return f"{us / 1_000_000:.2f}s"
    if us >= 1_000:
        return f"{us / 1_000:.2f}ms"
    return f"{us:.1f}us"


def assess(value: float, good: float, warn: float, higher_is_better: bool = False) -> str:
    """Return status emoji based on thresholds."""
    if higher_is_better:
        if value >= good:
            return "OK"
        elif value >= warn:
            return "WARN"
        else:
            return "BAD"
    else:
        if value <= good:
            return "OK"
        elif value <= warn:
            return "WARN"
        else:
            return "BAD"


# ──────────────────────────── Parsers ────────────────────────────


def parse_op_basic_info(opprof_dir: str) -> Dict:
    """Parse OpBasicInfo.csv."""
    rows = read_csv(os.path.join(opprof_dir, "OpBasicInfo.csv"))
    if not rows:
        return {}
    row = rows[0]
    return {
        "op_name": row.get("Op Name", "unknown"),
        "op_type": row.get("Op Type", "unknown"),
        "task_duration_us": safe_float(row.get("Task Duration(us)")),
        "block_dim": int(safe_float(row.get("Block Dim", "1"))),
        "mix_block_dim": row.get("Mix Block Dim", "N/A"),
        "current_freq": safe_float(row.get("Current Freq")),
        "rated_freq": safe_float(row.get("Rated Freq")),
    }


def parse_pipe_utilization(opprof_dir: str) -> List[Dict]:
    """Parse PipeUtilization.csv. Returns per-core rows."""
    rows = read_csv(os.path.join(opprof_dir, "PipeUtilization.csv"))
    result = []
    for row in rows:
        entry = {
            "block_id": row.get("block_id", ""),
            "sub_block_id": row.get("sub_block_id", ""),
            "aic_time": safe_float(row.get("aic_time(us)")),
            "aic_total_cycles": safe_float(row.get("aic_total_cycles")),
            "aiv_time": safe_float(row.get("aiv_time(us)")),
            "aiv_total_cycles": safe_float(row.get("aiv_total_cycles")),
            "vec_ratio": find_field(row, ["aiv_vec_ratio", "aic_vec_ratio"]) or 0.0,
            "vec_time": find_field(row, ["aiv_vec_time", "aic_vec_time"]) or 0.0,
            "cube_ratio": safe_float(row.get("aic_cube_ratio")),
            "cube_time": safe_float(row.get("aic_cube_time(us)")),
            "scalar_ratio": find_field(row, ["scalar_ratio"]) or 0.0,
            "scalar_time": find_field(row, ["scalar_time"]) or 0.0,
            "fixpipe_ratio": safe_float(row.get("aic_fixpipe_ratio")),
            "fixpipe_time": safe_float(row.get("aic_fixpipe_time(us)")),
            "mte1_ratio": find_field(row, ["mte1_ratio"]) or 0.0,
            "mte2_ratio": find_field(row, ["mte2_ratio"]) or 0.0,
            "mte2_time": find_field(row, ["mte2_time"]) or 0.0,
            "mte3_ratio": find_field(row, ["mte3_ratio"]) or 0.0,
            "mte3_time": find_field(row, ["mte3_time"]) or 0.0,
            "icache_miss_rate": find_field(row, ["icache_miss"]) or 0.0,
        }
        result.append(entry)
    return result


def parse_resource_conflict(opprof_dir: str) -> List[Dict]:
    """Parse ResourceConflictRatio.csv."""
    rows = read_csv(os.path.join(opprof_dir, "ResourceConflictRatio.csv"))
    result = []
    for row in rows:
        entry = {
            "vec_total_cflt": find_field(row, ["vec_total_cflt_ratio"]) or 0.0,
            "vec_bankgroup_cflt": find_field(row, ["vec_bankgroup_cflt_ratio"]) or 0.0,
            "vec_bank_cflt": find_field(row, ["vec_bank_cflt_ratio"]) or 0.0,
            "vec_resc_cflt": find_field(row, ["vec_resc_cflt_ratio"]) or 0.0,
            "vec_mte_cflt": find_field(row, ["vec_mte_cflt_ratio"]) or 0.0,
            "cube_wait": find_field(row, ["cube_wait_ratio"]) or 0.0,
            "vec_wait": find_field(row, ["vec_wait_ratio"]) or 0.0,
            "mte2_wait": find_field(row, ["mte2_wait_ratio"]) or 0.0,
            "mte3_wait": find_field(row, ["mte3_wait_ratio"]) or 0.0,
        }
        result.append(entry)
    return result


def parse_memory(opprof_dir: str) -> List[Dict]:
    """Parse Memory.csv."""
    rows = read_csv(os.path.join(opprof_dir, "Memory.csv"))
    result = []
    for row in rows:
        entry = {
            "gm_to_ub_bw": find_field(row, ["gm_to_ub_bw"]) or 0.0,
            "ub_to_gm_bw": find_field(row, ["ub_to_gm_bw"]) or 0.0,
            "gm_to_ub_data_kb": safe_float(row.get("GM_to_UB_datas(KB)")),
            "ub_to_gm_data_kb": safe_float(row.get("UB_to_GM_datas(KB)")),
            "gm_to_l1_data_kb": safe_float(row.get("GM_to_L1_datas(KB)")),
            "read_main_mem_kb": safe_float(row.get("read_main_memory_datas(KB)")),
            "write_main_mem_kb": safe_float(row.get("write_main_memory_datas(KB)")),
            "gm_to_ub_bw_usage": safe_float(row.get("GM_to_UB_bw_usage_rate(%)")),
            "ub_to_gm_bw_usage": safe_float(row.get("UB_to_GM_bw_usage_rate(%)")),
            "mte2_instructions": find_field(row, ["mte2_instructions"]) or 0.0,
            "mte3_instructions": find_field(row, ["mte3_instructions"]) or 0.0,
        }
        result.append(entry)
    return result


def parse_l2_cache(opprof_dir: str) -> List[Dict]:
    """Parse L2Cache.csv."""
    rows = read_csv(os.path.join(opprof_dir, "L2Cache.csv"))
    result = []
    for row in rows:
        total_hit = find_field(row, ["total_hit_rate"])
        read_hit = find_field(row, ["read_hit_rate"])
        write_hit = find_field(row, ["write_hit_rate"])
        entry = {
            "total_hit_rate": total_hit if total_hit is not None else 0.0,
            "read_hit_rate": read_hit if read_hit is not None else 0.0,
            "write_hit_rate": write_hit if write_hit is not None else 0.0,
        }
        result.append(entry)
    return result


# ──────────────────────────── Analysis ────────────────────────────


def analyze_bottleneck(pipe_rows: List[Dict]) -> Dict:
    """Determine primary bottleneck from PipeUtilization data."""
    if not pipe_rows:
        return {"primary": "unknown", "details": "No PipeUtilization data"}

    # Average across all cores
    n = len(pipe_rows)
    avg = {
        "vec_ratio": sum(r["vec_ratio"] for r in pipe_rows) / n,
        "cube_ratio": sum(r["cube_ratio"] for r in pipe_rows) / n,
        "scalar_ratio": sum(r["scalar_ratio"] for r in pipe_rows) / n,
        "mte2_ratio": sum(r["mte2_ratio"] for r in pipe_rows) / n,
        "mte3_ratio": sum(r["mte3_ratio"] for r in pipe_rows) / n,
        "fixpipe_ratio": sum(r["fixpipe_ratio"] for r in pipe_rows) / n,
    }

    # Sort by ratio descending
    sorted_units = sorted(avg.items(), key=lambda x: x[1], reverse=True)
    primary_name, primary_ratio = sorted_units[0]
    secondary_name, secondary_ratio = sorted_units[1] if len(sorted_units) > 1 else ("none", 0)

    # Determine bottleneck type
    unit_map = {
        "vec_ratio": "VEC",
        "cube_ratio": "CUBE",
        "scalar_ratio": "SCALAR",
        "mte2_ratio": "MTE2",
        "mte3_ratio": "MTE3",
        "fixpipe_ratio": "FIXPIPE",
    }

    primary_unit = unit_map.get(primary_name, primary_name)
    secondary_unit = unit_map.get(secondary_name, secondary_name)

    # Check for pipeline bubble pattern
    active = [r for _, r in sorted_units if r > 5.0]
    is_bubble = len(active) >= 3 and primary_ratio < 40.0

    return {
        "primary": primary_unit,
        "primary_ratio": primary_ratio,
        "secondary": secondary_unit,
        "secondary_ratio": secondary_ratio,
        "is_bubble": is_bubble,
        "all_ratios": {unit_map.get(k, k): v for k, v in avg.items()},
    }


def analyze_core_balance(pipe_rows: List[Dict]) -> Dict:
    """Analyze load balance across cores."""
    if len(pipe_rows) <= 1:
        return {"status": "single_core", "imbalance_pct": 0}

    # Use the dominant time (aiv for vector ops, aic for cube ops)
    times = []
    for r in pipe_rows:
        t = max(r["aiv_time"], r["aic_time"])
        if t > 0:
            times.append(t)

    if not times:
        return {"status": "no_data", "imbalance_pct": 0}

    max_t = max(times)
    min_t = min(times)
    mean_t = statistics.mean(times)
    imbalance = (max_t - min_t) / max_t * 100 if max_t > 0 else 0

    if imbalance < THRESHOLDS["core_balance_warn"]:
        status = "OK"
    elif imbalance < THRESHOLDS["core_balance_critical"]:
        status = "WARN"
    else:
        status = "BAD"

    return {
        "status": status,
        "imbalance_pct": imbalance,
        "min_time": min_t,
        "max_time": max_t,
        "mean_time": mean_t,
        "stddev": statistics.stdev(times) if len(times) > 1 else 0,
        "num_cores": len(times),
    }


def analyze_cross_correlation(
    pipe_rows: List[Dict],
    conflict_rows: List[Dict],
    memory_rows: List[Dict],
    l2_rows: List[Dict],
    op_info: Dict,
) -> List[str]:
    """Cross-correlate multiple CSV data sources to find root causes."""
    findings = []

    if not pipe_rows:
        return findings

    n = len(pipe_rows)
    avg_vec_ratio = sum(r["vec_ratio"] for r in pipe_rows) / n
    avg_mte2_time = sum(r["mte2_time"] for r in pipe_rows) / n
    avg_mte3_time = sum(r["mte3_time"] for r in pipe_rows) / n
    avg_fixpipe = sum(r["fixpipe_ratio"] for r in pipe_rows) / n

    # Pattern 1: High VEC + high bank conflict
    if conflict_rows and avg_vec_ratio > 40:
        avg_bank_cflt = sum(r["vec_total_cflt"] for r in conflict_rows) / len(conflict_rows)
        if avg_bank_cflt > THRESHOLDS["bank_cflt_warn"]:
            findings.append(
                f"VEC ratio ({avg_vec_ratio:.1f}%) + bank conflict ({avg_bank_cflt:.1f}%): "
                "Bank conflict 放大了 VEC 耗时。优先解决 bank conflict → 调整 UB 地址/padding"
            )

    # Pattern 2: High MTE2 + low L2 hit
    if l2_rows and avg_mte2_time > 0:
        avg_l2_hit = sum(r["total_hit_rate"] for r in l2_rows) / len(l2_rows)
        avg_mte2_ratio = sum(r["mte2_ratio"] for r in pipe_rows) / n
        if avg_mte2_ratio > 30 and avg_l2_hit < THRESHOLDS["l2_hit_warn"]:
            findings.append(
                f"MTE2 ratio ({avg_mte2_ratio:.1f}%) + L2 命中率 ({avg_l2_hit:.1f}%): "
                "L2 Cache 未命中导致搬运变慢 → 设置 CacheMode 或优化数据局部性"
            )

    # Pattern 3: High fixpipe = address misalignment
    if avg_fixpipe > THRESHOLDS["fixpipe_warn"]:
        findings.append(
            f"fixpipe_ratio ({avg_fixpipe:.1f}%) 偏高: "
            "GM 地址未 512B 对齐 → 调整输出 tensor 的 GM 地址对齐"
        )

    # Pattern 4: High MTE2 + high MTE3 = both directions saturated
    avg_mte2_ratio = sum(r["mte2_ratio"] for r in pipe_rows) / n
    avg_mte3_ratio = sum(r["mte3_ratio"] for r in pipe_rows) / n
    if avg_mte2_ratio > 20 and avg_mte3_ratio > 20:
        findings.append(
            f"MTE2 ({avg_mte2_ratio:.1f}%) + MTE3 ({avg_mte3_ratio:.1f}%) 双向搬运均高: "
            "搬运带宽被双向占满 → 增大 tile 尺寸减少搬运次数"
        )

    # Pattern 5: Low block dim vs available cores
    block_dim = op_info.get("block_dim", 0)
    if 0 < block_dim < 10:
        findings.append(
            f"Block Dim = {block_dim}，可能未充分利用多核 → "
            "考虑增加 Block Dim（910B 最多 40 核）"
        )

    # Pattern 6: DVFS
    current = op_info.get("current_freq", 0)
    rated = op_info.get("rated_freq", 0)
    if current > 0 and rated > 0 and current < rated * 0.95:
        findings.append(
            f"Current Freq ({current:.0f}) < Rated Freq ({rated:.0f}): "
            "芯片未满频运行 → 增加 warm-up 次数或检查散热"
        )

    return findings


# ──────────────────────────── Report ────────────────────────────


def generate_report(
    opprof_dir: str,
    op_info: Dict,
    pipe_rows: List[Dict],
    conflict_rows: List[Dict],
    memory_rows: List[Dict],
    l2_rows: List[Dict],
) -> str:
    """Generate Markdown performance report."""
    lines = []
    op_name = op_info.get("op_name", os.path.basename(opprof_dir))

    lines.append(f"# 上板性能分析报告: {op_name}")
    lines.append("")

    # ── Section 1: Summary ──
    lines.append("## 概要")
    lines.append("")
    if op_info:
        lines.append(f"- **算子名称**: {op_info.get('op_name', 'N/A')}")
        lines.append(f"- **算子类型**: {op_info.get('op_type', 'N/A')}")
        td = op_info.get("task_duration_us", 0)
        lines.append(f"- **Task Duration**: {format_duration(td)}")
        lines.append(f"- **Block Dim**: {op_info.get('block_dim', 'N/A')}")
        cf = op_info.get("current_freq", 0)
        rf = op_info.get("rated_freq", 0)
        freq_status = "OK" if cf >= rf * 0.95 else "WARN (未满频)"
        lines.append(f"- **频率**: Current={cf:.0f}, Rated={rf:.0f} [{freq_status}]")
    else:
        lines.append("- *(OpBasicInfo.csv 未找到)*")
    lines.append("")

    if not pipe_rows:
        lines.append("**错误**: PipeUtilization.csv 未找到，无法分析。")
        return "\n".join(lines)

    # ── Section 2: Pipeline Utilization ──
    lines.append("## 流水线利用率")
    lines.append("")
    lines.append("| 单元 | 平均占比 | 平均耗时 | 状态 |")
    lines.append("|------|---------|---------|------|")

    n = len(pipe_rows)
    unit_data = [
        ("VEC", sum(r["vec_ratio"] for r in pipe_rows) / n, sum(r["vec_time"] for r in pipe_rows) / n),
        ("CUBE", sum(r["cube_ratio"] for r in pipe_rows) / n, sum(r["cube_time"] for r in pipe_rows) / n),
        ("SCALAR", sum(r["scalar_ratio"] for r in pipe_rows) / n, sum(r["scalar_time"] for r in pipe_rows) / n),
        ("MTE2", sum(r["mte2_ratio"] for r in pipe_rows) / n, sum(r["mte2_time"] for r in pipe_rows) / n),
        ("MTE3", sum(r["mte3_ratio"] for r in pipe_rows) / n, sum(r["mte3_time"] for r in pipe_rows) / n),
        ("FIXPIPE", sum(r["fixpipe_ratio"] for r in pipe_rows) / n, sum(r["fixpipe_time"] for r in pipe_rows) / n),
    ]
    unit_data.sort(key=lambda x: x[1], reverse=True)

    for name, ratio, time_us in unit_data:
        if ratio > 0.1 or name in ("VEC", "CUBE", "MTE2"):
            status = "**主导**" if ratio > 40 else ("注意" if ratio > 20 else "")
            lines.append(f"| {name} | {ratio:.1f}% | {format_duration(time_us)} | {status} |")
    lines.append("")

    # ── Section 3: Bottleneck ──
    bottleneck = analyze_bottleneck(pipe_rows)
    lines.append("## 瓶颈判定")
    lines.append("")
    if bottleneck["is_bubble"]:
        lines.append(
            f"**流水线气泡**: 无明显主导单元（最高 {bottleneck['primary']} = "
            f"{bottleneck['primary_ratio']:.1f}%）。多单元互等导致流水断流。"
        )
    else:
        lines.append(
            f"**主瓶颈**: **{bottleneck['primary']}** — {bottleneck['primary_ratio']:.1f}%"
        )
        if bottleneck["secondary_ratio"] > 10:
            lines.append(
                f"**次瓶颈**: {bottleneck['secondary']} — {bottleneck['secondary_ratio']:.1f}%"
            )
    lines.append("")

    # ── Section 4: Core Balance ──
    balance = analyze_core_balance(pipe_rows)
    lines.append("## 核间负载均衡")
    lines.append("")
    if balance["status"] == "single_core":
        lines.append("单核运行，无需均衡分析。")
    else:
        lines.append(f"- **核数**: {balance['num_cores']}")
        lines.append(f"- **最快核**: {format_duration(balance['min_time'])}")
        lines.append(f"- **最慢核**: {format_duration(balance['max_time'])}")
        lines.append(f"- **平均耗时**: {format_duration(balance['mean_time'])}")
        lines.append(f"- **不均衡度**: {balance['imbalance_pct']:.1f}% [{balance['status']}]")
        if balance["status"] == "WARN":
            lines.append("- 建议: 调整 Tiling 切分策略，使各核工作量更均匀")
        elif balance["status"] == "BAD":
            lines.append("- **严重不均衡**，优先修复 Tiling 切分")
    lines.append("")

    # ── Section 5: Memory ──
    if memory_rows:
        lines.append("## 内存搬运分析")
        lines.append("")
        m = memory_rows[0]
        if m["gm_to_ub_data_kb"] > 0:
            lines.append(f"- GM→UB: {m['gm_to_ub_data_kb']:.1f} KB")
        if m["ub_to_gm_data_kb"] > 0:
            lines.append(f"- UB→GM: {m['ub_to_gm_data_kb']:.1f} KB")
        if m["gm_to_l1_data_kb"] > 0:
            lines.append(f"- GM→L1: {m['gm_to_l1_data_kb']:.1f} KB")
        if m["gm_to_ub_bw_usage"] > 0:
            bw_status = assess(m["gm_to_ub_bw_usage"], THRESHOLDS["bw_usage_good"], THRESHOLDS["bw_usage_warn"], higher_is_better=True)
            lines.append(f"- GM→UB 带宽利用率: {m['gm_to_ub_bw_usage']:.1f}% [{bw_status}]")
        if m["ub_to_gm_bw_usage"] > 0:
            bw_status = assess(m["ub_to_gm_bw_usage"], THRESHOLDS["bw_usage_good"], THRESHOLDS["bw_usage_warn"], higher_is_better=True)
            lines.append(f"- UB→GM 带宽利用率: {m['ub_to_gm_bw_usage']:.1f}% [{bw_status}]")
        if m["mte2_instructions"] > 0:
            avg_transfer = m["gm_to_ub_data_kb"] * 1024 / m["mte2_instructions"] if m["mte2_instructions"] > 0 else 0
            size_status = "OK" if avg_transfer >= 16384 else "WARN (建议>=16KB)"
            lines.append(f"- 平均单次 MTE2 搬运: {avg_transfer / 1024:.1f} KB [{size_status}]")
        lines.append("")

    # ── Section 6: L2 Cache ──
    if l2_rows:
        lines.append("## L2 Cache 命中率")
        lines.append("")
        l2 = l2_rows[0]
        if l2["total_hit_rate"] > 0:
            status = assess(l2["total_hit_rate"], THRESHOLDS["l2_hit_good"], THRESHOLDS["l2_hit_warn"], higher_is_better=True)
            lines.append(f"- 总命中率: {l2['total_hit_rate']:.1f}% [{status}]")
        if l2["read_hit_rate"] > 0:
            lines.append(f"- 读命中率: {l2['read_hit_rate']:.1f}%")
        if l2["write_hit_rate"] > 0:
            lines.append(f"- 写命中率: {l2['write_hit_rate']:.1f}%")
        lines.append("")

    # ── Section 7: Resource Conflicts ──
    if conflict_rows:
        lines.append("## 资源冲突分析")
        lines.append("")
        c = conflict_rows[0]
        total_cflt = c["vec_total_cflt"]
        status = assess(total_cflt, THRESHOLDS["bank_cflt_warn"], THRESHOLDS["bank_cflt_critical"])
        lines.append(f"- Vector 冲突总占比: {total_cflt:.2f}% [{status}]")
        if c["vec_bankgroup_cflt"] > 1:
            lines.append(f"  - bankgroup 冲突: {c['vec_bankgroup_cflt']:.2f}% → 调整 block_stride")
        if c["vec_bank_cflt"] > 1:
            lines.append(f"  - bank 冲突: {c['vec_bank_cflt']:.2f}% → 调整 UB 地址/padding")
        if c["vec_resc_cflt"] > 1:
            lines.append(f"  - 资源冲突: {c['vec_resc_cflt']:.2f}% → 错开计算单元调度")
        if c["vec_mte_cflt"] > 1:
            lines.append(f"  - MTE 冲突: {c['vec_mte_cflt']:.2f}% → 调整搬运/计算时序")
        lines.append("")

    # ── Section 8: Cross-Correlation ──
    findings = analyze_cross_correlation(pipe_rows, conflict_rows, memory_rows, l2_rows, op_info)
    if findings:
        lines.append("## 交叉关联发现")
        lines.append("")
        for i, f in enumerate(findings, 1):
            lines.append(f"{i}. {f}")
        lines.append("")

    # ── Section 9: Recommendations ──
    lines.append("## 优化建议")
    lines.append("")
    recs = _generate_recommendations(bottleneck, balance, conflict_rows, memory_rows, l2_rows, op_info, pipe_rows)
    for i, rec in enumerate(recs, 1):
        lines.append(f"{i}. {rec}")
    if not recs:
        lines.append("性能表现良好，无明显优化点。")
    lines.append("")

    return "\n".join(lines)


def _generate_recommendations(
    bottleneck: Dict,
    balance: Dict,
    conflict_rows: List[Dict],
    memory_rows: List[Dict],
    l2_rows: List[Dict],
    op_info: Dict,
    pipe_rows: List[Dict],
) -> List[str]:
    """Generate ranked optimization recommendations."""
    recs = []

    # Core balance first (if severe)
    if balance.get("status") == "BAD":
        recs.append("**[优先]** 核间严重不均衡 → 调整 Tiling 切分策略均匀分配")

    # Primary bottleneck
    primary = bottleneck.get("primary", "")
    ratio = bottleneck.get("primary_ratio", 0)

    if primary == "VEC" and ratio > 50:
        recs.append(f"VEC Bound ({ratio:.1f}%) → 查阅 optimization_quickref.md 第 1 节: UB 融合、减少 Cast、融合指令")
    elif primary == "MTE2" and ratio > 30:
        recs.append(f"MTE2 Bound ({ratio:.1f}%) → 查阅 optimization_quickref.md 第 2 节: 增大搬运粒度、512B 对齐、CacheMode")
    elif primary == "CUBE" and ratio > 30:
        recs.append(f"CUBE Bound ({ratio:.1f}%) → 查阅 optimization_quickref.md 第 3 节: L0C 累加、L1 数据复用")
    elif primary == "SCALAR" and ratio > 20:
        recs.append(f"SCALAR Bound ({ratio:.1f}%) → 查阅 optimization_quickref.md 第 4 节: 缩小 TilingData、减少核数")

    if bottleneck.get("is_bubble"):
        recs.append("流水线气泡 → 查阅 optimization_quickref.md 第 8 节: 增加 workspace 份数、DoubleBuffer、异步迭代")

    # Bank conflict
    if conflict_rows:
        avg_cflt = sum(r["vec_total_cflt"] for r in conflict_rows) / len(conflict_rows)
        if avg_cflt > THRESHOLDS["bank_cflt_warn"]:
            recs.append(f"Bank conflict ({avg_cflt:.1f}%) → 查阅 optimization_quickref.md 第 6 节")

    # Fixpipe (alignment)
    if pipe_rows:
        avg_fixpipe = sum(r["fixpipe_ratio"] for r in pipe_rows) / len(pipe_rows)
        if avg_fixpipe > THRESHOLDS["fixpipe_warn"]:
            recs.append(f"fixpipe_ratio ({avg_fixpipe:.1f}%) 偏高 → GM 地址需 512B 对齐")

    # L2 cache
    if l2_rows:
        avg_l2 = sum(r["total_hit_rate"] for r in l2_rows) / len(l2_rows)
        if 0 < avg_l2 < THRESHOLDS["l2_hit_warn"]:
            recs.append(f"L2 Cache 命中率低 ({avg_l2:.1f}%) → 设置 CacheMode 或优化数据局部性")

    # Block dim
    block_dim = op_info.get("block_dim", 0)
    if 0 < block_dim < 10:
        recs.append(f"Block Dim = {block_dim}，考虑增加核数以充分利用硬件")

    return recs


# ──────────────────────────── Main ────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description="Analyze msprof op on-board profiling CSV output."
    )
    parser.add_argument(
        "opprof_dir",
        help="Path to OPPROF_{timestamp}_XXX directory containing CSV files",
    )
    parser.add_argument(
        "-o", "--output",
        help="Output report file path (default: <opprof_dir>/msprof_report.md)",
    )
    args = parser.parse_args()

    opprof_dir = os.path.abspath(args.opprof_dir)
    if not os.path.isdir(opprof_dir):
        print(f"Error: '{opprof_dir}' is not a directory.", file=sys.stderr)
        sys.exit(1)

    # Check for required file
    pipe_path = os.path.join(opprof_dir, "PipeUtilization.csv")
    if not os.path.exists(pipe_path):
        print(f"Error: PipeUtilization.csv not found in {opprof_dir}", file=sys.stderr)
        sys.exit(1)

    # Parse all CSV files
    op_info = parse_op_basic_info(opprof_dir)
    pipe_rows = parse_pipe_utilization(opprof_dir)
    conflict_rows = parse_resource_conflict(opprof_dir)
    memory_rows = parse_memory(opprof_dir)
    l2_rows = parse_l2_cache(opprof_dir)

    # Generate report
    report = generate_report(opprof_dir, op_info, pipe_rows, conflict_rows, memory_rows, l2_rows)

    # Write output
    output_path = args.output or os.path.join(opprof_dir, "msprof_report.md")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"Performance report written to: {output_path}")

    # Brief summary to stdout
    if op_info:
        td = op_info.get("task_duration_us", 0)
        print(f"Op: {op_info.get('op_name', '?')}, Duration: {format_duration(td)}, Block Dim: {op_info.get('block_dim', '?')}")

    bottleneck = analyze_bottleneck(pipe_rows)
    if bottleneck["primary"] != "unknown":
        print(f"Primary bottleneck: {bottleneck['primary']} ({bottleneck['primary_ratio']:.1f}%)")

    balance = analyze_core_balance(pipe_rows)
    if balance["status"] not in ("single_core", "no_data"):
        print(f"Core balance: {balance['status']} (imbalance: {balance['imbalance_pct']:.1f}%)")


if __name__ == "__main__":
    main()
