#!/usr/bin/env python3
"""Analyze 'no-bound' pipeline reports together with operator source code
to produce actionable performance optimization strategies.

Usage:
    python3 no_bound_analyze.py \
        --report <pipeline_bound_report.md> \
        --code-dir <operator_source_dir> \
        --operator matmul_mxfp4 \
        [--stdout]
"""

import argparse
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

PIPELINE_UNITS = ["MTE2", "MTE1", "CUBE", "SCALAR", "SCALARLDST", "FIXP", "MTE3", "PUSHQ"]
NO_BOUND_THRESHOLD = 0.60


# ---------------------------------------------------------------------------
# Report parsing
# ---------------------------------------------------------------------------

def parse_report(report_path: str) -> Dict:
    """Extract pipeline percentages and bound result from a pipeline_bound_report.md."""
    with open(report_path, "r", encoding="utf-8") as f:
        text = f.read()

    result: Dict = {"bound_type": "", "percentages": {}, "case_time": "", "head_overhead": ""}

    bound_match = re.search(r"\*\*判定结果:\s*(.+?)\*\*", text)
    if bound_match:
        result["bound_type"] = bound_match.group(1).strip()

    case_match = re.search(r"\*\*Case 执行总时间\*\*:\s*(.+?)(?:\n|$)", text)
    if case_match:
        result["case_time"] = case_match.group(1).strip()

    head_match = re.search(r"\*\*头开销时间\*\*:\s*(.+?)(?:\n|$)", text)
    if head_match:
        result["head_overhead"] = head_match.group(1).strip()

    for unit in PIPELINE_UNITS:
        pct_match = re.search(
            r"\|\s*" + re.escape(unit) + r"\s*\|[^|]*\|\s*([\d.]+)%", text
        )
        if pct_match:
            result["percentages"][unit] = float(pct_match.group(1))

    return result


# ---------------------------------------------------------------------------
# Code analysis (matmul_mxfp4)
# ---------------------------------------------------------------------------

def scan_source_files(code_dir: str) -> str:
    """Read all .h / .cpp files under code_dir into one big string."""
    all_text = []
    for root, _dirs, files in os.walk(code_dir):
        for fname in sorted(files):
            if fname.endswith((".h", ".cpp", ".cc")):
                fpath = os.path.join(root, fname)
                with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                    all_text.append(f"// === {os.path.relpath(fpath, code_dir)} ===\n")
                    all_text.append(f.read())
    return "\n".join(all_text)


def analyze_matmul_mxfp4(code_text: str) -> Dict:
    """Detect pipeline structure, buffer usage, and sync patterns for matmul_mxfp4."""
    info: Dict = {
        "data_moves": [],
        "compute_ops": [],
        "buffers": {},
        "sync_events": [],
        "has_pingpong_l1": False,
        "has_pingpong_l0": False,
        "l1_buffer_num": 1,
        "l0_buffer_num": 1,
        "loop_structure": "",
    }

    if re.search(r"CopyGM2L1|copy_gm_to_cbuf", code_text):
        info["data_moves"].append("GM -> L1 (MTE2): A, B, ScaleA, ScaleB")
    if re.search(r"CopyL12L0|load_cbuf_to_c[ab]", code_text):
        info["data_moves"].append("L1 -> L0A/L0B (MTE1): A, B, ScaleA, ScaleB")
    if re.search(r"CopyL0C2GM|copy_matrix_cc_to_gm", code_text):
        info["data_moves"].append("L0C -> GM (MTE3/FIXP): C result writeback")
    if re.search(r"mad_mx|MmadMx|Te::Mad", code_text):
        info["compute_ops"].append("CUBE: mad_mx (MXFP4 matrix multiply-accumulate)")

    l1_buf_match = re.search(r"L1_BUFFER_NUM\s*=\s*(\d+)", code_text)
    if l1_buf_match:
        info["buffers"]["L1_BUFFER_NUM"] = int(l1_buf_match.group(1))

    base_m = re.search(r"BASE_M\s*=\s*(\d+)", code_text)
    base_n = re.search(r"BASE_N\s*=\s*(\d+)", code_text)
    base_k = re.search(r"BASE_K\s*=\s*(\d+)", code_text)
    if base_m:
        info["buffers"]["BASE_M"] = int(base_m.group(1))
    if base_n:
        info["buffers"]["BASE_N"] = int(base_n.group(1))
    if base_k:
        info["buffers"]["BASE_K"] = int(base_k.group(1))

    kl1_match = re.search(r"kL1\s*=\s*BASE_K\s*\*\s*L1_BUFFER_NUM", code_text)
    if kl1_match:
        info["buffers"]["kL1_formula"] = "BASE_K * L1_BUFFER_NUM"

    sync_pairs = re.findall(
        r"(SetFlag|WaitFlag)<AscendC::HardEvent::(\w+)>\((\d+)\)", code_text
    )
    for action, event, idx in sync_pairs:
        info["sync_events"].append(f"{action}<{event}>({idx})")

    set_wait_pattern = re.findall(
        r"SetFlag<AscendC::HardEvent::MTE2_MTE1>\(\d+\)\s*;\s*"
        r".*?WaitFlag<AscendC::HardEvent::MTE2_MTE1>\(\d+\)",
        code_text, re.DOTALL
    )
    if set_wait_pattern:
        info["sync_events"].append("[SERIAL] MTE2_MTE1 set+wait 紧邻 → MTE2 与 MTE1 串行")

    if re.search(r"for\s*\(.*iter0.*kL1TileNum", code_text):
        info["loop_structure"] += "外层循环: L1 tile (iter0 over kL1TileNum)\n"
    if re.search(r"for\s*\(.*iter1.*kL0TileNum", code_text):
        info["loop_structure"] += "  内层循环: L0 tile (iter1 over kL0TileNum)"

    double_buf_l1 = re.search(r"DOUBLE_BUFFER.*L1|l1.*pingpong|l1Buf\[2\]", code_text, re.IGNORECASE)
    if double_buf_l1:
        info["has_pingpong_l1"] = True
    double_buf_l0 = re.search(r"DOUBLE_BUFFER.*L0|l0.*pingpong|l0Buf\[2\]", code_text, re.IGNORECASE)
    if double_buf_l0:
        info["has_pingpong_l0"] = True

    info["l1_buffer_num"] = 1
    info["l0_buffer_num"] = 1

    return info


# ---------------------------------------------------------------------------
# Strategy determination
# ---------------------------------------------------------------------------

def determine_strategy(report_data: Dict, code_info: Dict) -> Tuple[str, List[str]]:
    """Return (strategy_name, [detail_reasons])."""
    pcts = report_data["percentages"]
    check_units = ["MTE2", "MTE1", "CUBE", "FIXP", "MTE3", "PUSHQ"]
    all_below = all(pcts.get(u, 0.0) <= NO_BOUND_THRESHOLD * 100 for u in check_units)

    if all_below:
        reasons = []
        for u in check_units:
            v = pcts.get(u, 0.0)
            reasons.append(f"{u}: {v:.1f}% ≤ 60%")
        return "未开启 pingpong", reasons

    reasons = []
    for u in check_units:
        v = pcts.get(u, 0.0)
        if v > NO_BOUND_THRESHOLD * 100:
            reasons.append(f"{u}: {v:.1f}% > 60%")
    return "其它（待扩展）", reasons


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def generate_optimization_report(
    report_path: str, code_dir: str, operator_type: str
) -> str:
    report_data = parse_report(report_path)
    code_text = scan_source_files(code_dir)

    if operator_type == "matmul_mxfp4":
        code_info = analyze_matmul_mxfp4(code_text)
    else:
        code_info = {"data_moves": [], "compute_ops": [], "buffers": {},
                     "sync_events": [], "loop_structure": "unknown"}

    strategy, reasons = determine_strategy(report_data, code_info)

    lines: List[str] = []
    lines.append("# 无 Bound 性能优化分析报告")
    lines.append("")
    lines.append(f"**算子类型**: `{operator_type}`")
    lines.append(f"**源码目录**: `{code_dir}`")
    lines.append(f"**流水分析报告**: `{report_path}`")
    lines.append(f"**Bound 判定**: {report_data['bound_type']}")
    lines.append(f"**Case 总时间**: {report_data['case_time']}")
    lines.append("")

    # --- Section 1: pipeline diagram ---
    lines.append("## 第 1 步：计算流水图分析")
    lines.append("")
    lines.append("### 数据搬运层级")
    lines.append("")
    lines.append("```")
    lines.append("GM ──MTE2──> L1 ──MTE1──> L0A/L0B ──CUBE──> L0C ──MTE3/FIXP──> GM")
    lines.append("              │                                        │")
    lines.append("          (A,B,ScaleA,ScaleB)                    (C result)")
    lines.append("```")
    lines.append("")

    if code_info["data_moves"]:
        lines.append("**检测到的搬运操作**：")
        for dm in code_info["data_moves"]:
            lines.append(f"- {dm}")
        lines.append("")

    if code_info["compute_ops"]:
        lines.append("**检测到的计算操作**：")
        for co in code_info["compute_ops"]:
            lines.append(f"- {co}")
        lines.append("")

    lines.append("### Buffer 配置")
    lines.append("")
    if code_info["buffers"]:
        lines.append("| 参数 | 值 |")
        lines.append("|------|----|")
        for k, v in code_info["buffers"].items():
            lines.append(f"| {k} | {v} |")
        lines.append("")

    lines.append(f"- L1 pingpong 双缓冲: **{'已开启' if code_info.get('has_pingpong_l1') else '未开启'}**")
    lines.append(f"- L0 pingpong 双缓冲: **{'已开启' if code_info.get('has_pingpong_l0') else '未开启'}**")
    lines.append("")

    if code_info.get("loop_structure"):
        lines.append("### 循环结构")
        lines.append("")
        lines.append("```")
        lines.append(code_info["loop_structure"])
        lines.append("```")
        lines.append("")

    lines.append("### 同步事件")
    lines.append("")
    if code_info["sync_events"]:
        for se in code_info["sync_events"]:
            lines.append(f"- `{se}`")
    else:
        lines.append("- 未检测到同步事件")
    lines.append("")

    # --- Section 2: strategy determination ---
    lines.append("## 第 2 步：策略判定")
    lines.append("")
    lines.append(f"**判定结果: {strategy}**")
    lines.append("")
    lines.append("判定依据（各流水线 busy 占比）：")
    for r in reasons:
        lines.append(f"- {r}")
    lines.append("")

    # --- Section 3: optimization strategy ---
    lines.append("## 第 3 步：优化策略")
    lines.append("")

    if strategy == "未开启 pingpong":
        _emit_pingpong_strategy(lines, code_info, report_data)
    else:
        lines.append("当前策略类型尚未实现详细优化建议，请根据流水图手动分析瓶颈。")
        lines.append("")

    return "\n".join(lines)


def _emit_pingpong_strategy(lines: List[str], code_info: Dict, report_data: Dict):
    """Emit detailed pingpong optimization strategy for matmul_mxfp4."""
    lines.append("### 问题诊断")
    lines.append("")
    lines.append("当前代码中 MTE2（GM→L1）、MTE1（L1→L0）、CUBE（矩阵计算）三级流水**串行执行**：")
    lines.append("")
    lines.append("```")
    lines.append("时间轴 ──────────────────────────────────────────────>")
    lines.append("")
    lines.append("MTE2: [===搬A,B,Scale到L1===]                        [===搬A,B,Scale到L1===]")
    lines.append("MTE1:                         [==搬到L0==]                                   [==搬到L0==]")
    lines.append("CUBE:                                      [==计算==]                                     [==计算==]")
    lines.append("                              ↑            ↑")
    lines.append("                        WaitFlag      WaitFlag")
    lines.append("                       MTE2_MTE1     MTE1_M")
    lines.append("```")
    lines.append("")
    lines.append("**关键瓶颈**：`SetFlag<MTE2_MTE1>` 紧接 `WaitFlag<MTE2_MTE1>`，导致 MTE2 搬运完成后 MTE1 才能开始，")
    lines.append("MTE1 搬运完成后 CUBE 才能开始。三级流水完全串行，硬件利用率低。")
    lines.append("")

    pcts = report_data["percentages"]
    mte2_pct = pcts.get("MTE2", 0)
    mte1_pct = pcts.get("MTE1", 0)
    cube_pct = pcts.get("CUBE", 0)
    lines.append(f"从报告看：MTE2 占 {mte2_pct:.1f}%、MTE1 占 {mte1_pct:.1f}%、CUBE 占 {cube_pct:.1f}%，")
    lines.append(f"三者加起来约 {mte2_pct + mte1_pct + cube_pct:.1f}%，但由于串行执行，case 总时间远大于理论最优。")
    lines.append("")

    lines.append("### 优化方案：开启 L1 + L0 双缓冲 pingpong")
    lines.append("")
    lines.append("#### 方案 1：L1 层级 pingpong（MTE2 与 MTE1+CUBE 重叠）")
    lines.append("")
    lines.append("将 L1 buffer 拆分为 **2 份**（L1_buf[0] 和 L1_buf[1]），交替使用：")
    lines.append("")
    lines.append("```")
    lines.append("时间轴 ──────────────────────────────────────────────>")
    lines.append("")
    lines.append("MTE2: [==搬到L1[0]==][==搬到L1[1]==][==搬到L1[0]==][==搬到L1[1]==]")
    lines.append("MTE1:                [=L1[0]→L0=]  [=L1[1]→L0=]  [=L1[0]→L0=]")
    lines.append("CUBE:                [===计算===]   [===计算===]   [===计算===]")
    lines.append("```")
    lines.append("")
    lines.append("**代码修改要点**：")
    lines.append("")
    lines.append("1. L1 地址计算引入 `bufIdx = iter0 % 2`，每轮使用不同的 L1 偏移")
    lines.append("2. `SetFlag<MTE2_MTE1>` 和 `WaitFlag<MTE2_MTE1>` 分离到不同迭代：")
    lines.append("   - 第 N 轮 MTE2 搬运完成后 Set 事件")
    lines.append("   - 第 N+1 轮 MTE1 开始前 Wait 事件（而非当前的同轮立即 Wait）")
    lines.append("3. L1 buffer 空间翻倍（或将 `kL1` 减半以保持总空间不变）")
    lines.append("")

    lines.append("#### 方案 2：L0 层级 pingpong（MTE1 与 CUBE 重叠）")
    lines.append("")
    lines.append("将 L0A/L0B buffer 拆分为 **2 份**，交替使用：")
    lines.append("")
    lines.append("```")
    lines.append("时间轴 ──────────────────────────────────────────────>")
    lines.append("")
    lines.append("MTE1: [=搬到L0[0]=][=搬到L0[1]=][=搬到L0[0]=][=搬到L0[1]=]")
    lines.append("CUBE:              [==L0[0]计算==][==L0[1]计算==][==L0[0]计算==]")
    lines.append("```")
    lines.append("")
    lines.append("**代码修改要点**：")
    lines.append("")
    lines.append("1. L0 地址计算引入 `l0BufIdx = iter1 % 2`")
    lines.append("2. `SetFlag<MTE1_M>` 和 `WaitFlag<MTE1_M>` 分离到不同迭代")
    lines.append("3. `SetFlag<M_MTE1>` 和 `WaitFlag<M_MTE1>` 同样分离")
    lines.append("")

    lines.append("#### 方案 3（推荐）：L1 + L0 双层 pingpong")
    lines.append("")
    lines.append("同时开启 L1 和 L0 两层 pingpong，实现三级流水全并行：")
    lines.append("")
    lines.append("```")
    lines.append("时间轴 ──────────────────────────────────────────────>")
    lines.append("")
    lines.append("MTE2: [==L1[0]==][==L1[1]==][==L1[0]==][==L1[1]==][==L1[0]==]")
    lines.append("MTE1:           [=L0[0]=]  [=L0[1]=]  [=L0[0]=]  [=L0[1]=]")
    lines.append("CUBE:                      [==计算==]  [==计算==]  [==计算==]")
    lines.append("```")
    lines.append("")
    lines.append("### 预期收益")
    lines.append("")

    max_pct = max(mte2_pct, mte1_pct, cube_pct)
    if max_pct > 0:
        total_serial = mte2_pct + mte1_pct + cube_pct
        speedup_low = total_serial / max_pct * 0.8
        speedup_high = total_serial / max_pct
        lines.append(f"- 串行总占比 ≈ {total_serial:.1f}%，并行后理论瓶颈为最大单级 {max_pct:.1f}%")
        lines.append(f"- 预期加速比：**{speedup_low:.1f}x ~ {speedup_high:.1f}x**（考虑同步开销后取保守值）")
    else:
        lines.append("- 无法估算（流水线占比数据不足）")
    lines.append("")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def default_output_path(report_path: str) -> str:
    base = os.path.splitext(os.path.abspath(report_path))[0]
    return base + "_optimization.md"


def main():
    parser = argparse.ArgumentParser(
        description="Analyze 'no-bound' pipeline report and produce optimization strategies."
    )
    parser.add_argument("--report", required=True, help="Path to pipeline_bound_report.md")
    parser.add_argument("--code-dir", required=True, help="Operator source code directory")
    parser.add_argument("--operator", default="matmul_mxfp4",
                        help="Operator type (default: matmul_mxfp4)")
    parser.add_argument("-o", "--output", metavar="PATH",
                        help="Output Markdown path (default: <report_stem>_optimization.md)")
    parser.add_argument("--stdout", action="store_true",
                        help="Print report to stdout instead of writing a file")
    args = parser.parse_args()

    report = generate_optimization_report(args.report, args.code_dir, args.operator)

    if args.stdout:
        print(report)
        return

    out_path = args.output or default_output_path(args.report)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(report)
        if not report.endswith("\n"):
            f.write("\n")
    print(f"Report written to: {out_path}")


if __name__ == "__main__":
    main()
