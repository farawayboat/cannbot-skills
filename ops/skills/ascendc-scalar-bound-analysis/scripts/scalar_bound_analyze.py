#!/usr/bin/env python3
"""Analyze 'SCALAR BOUND' pipeline reports together with operator source code
to produce actionable scalar optimization strategies.

Usage:
    python3 scalar_bound_analyze.py \
        --report <pipeline_bound_report.md> \
        --code-dir <operator_source_dir> \
        --operator conv2d \
        [--stdout]
"""

import argparse
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

PIPELINE_UNITS = ["MTE2", "MTE1", "CUBE", "SCALAR", "SCALARLDST", "FIXP", "MTE3", "PUSHQ"]

# Field classification constants
CLASS_TILING_CONST = "TilingData 常量"
CLASS_COMPILE_CONST = "编译期常量"
CLASS_QUASI_CONST = "准常量"
CLASS_RUNTIME_VAR = "运行时变量"


# ---------------------------------------------------------------------------
# Report parsing (shared logic with no_bound_analyze.py)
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
# Source file scanner
# ---------------------------------------------------------------------------

def scan_source_files(code_dir: str) -> List[Tuple[str, str]]:
    """Read all .h/.cpp/.cc files under code_dir.

    Returns list of (relative_path, file_content) tuples.
    """
    files = []
    for root, _dirs, fnames in os.walk(code_dir):
        for fname in sorted(fnames):
            if fname.endswith((".h", ".cpp", ".cc")):
                fpath = os.path.join(root, fname)
                rel = os.path.relpath(fpath, code_dir)
                with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                    files.append((rel, f.read()))
    return files


def merge_source_text(file_list: List[Tuple[str, str]]) -> str:
    """Merge all source files into a single string for pattern matching."""
    parts = []
    for rel_path, content in file_list:
        parts.append("// === {} ===\n{}".format(rel_path, content))
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Conv2d scalar pattern analysis
# ---------------------------------------------------------------------------

# Known TilingData field patterns (accessed via convTiling-> or self_->ctx.)
TILING_FIELD_PATTERNS = [
    r"convTiling\s*->\s*(\w+)",
    r"self_\s*->\s*ctx\s*\.\s*convTiling\s*->\s*(\w+)",
    r"self_\s*->\s*ctx\s*\.\s*(kernelW|kernelH|strideW|strideH|dilationW|dilationH)",
]

# Known compile-time constant patterns (all-caps, masks, offsets)
COMPILE_CONST_PATTERN = re.compile(r"\b(MASK_\w+|[A-Z][A-Z0-9_]*_OFFSET|NINTH_BIT_MASK)\b")

# Known runtime variable patterns (depend on loop iterators)
RUNTIME_VAR_PATTERNS = [
    r"\b(posM|posN|posK)\b",
    r"\b(currentML0_|currentNL0_)\b",
    r"\b(mL0Iter|kAL0Iter|nL0Iter|mAL1Iter|kAL1Iter)\b",
]

# Known quasi-constant patterns (depend on outer loop only)
QUASI_CONST_PATTERNS = [
    r"\b(channelSize_)\b",
]

# Instruction parameter packing detection
PARAM_PACKING_PATTERNS = [
    # Pattern: variable = (expr << N) | (expr << N) | ...
    re.compile(
        r"(\w+_?)\s*=\s*"
        r"(?:\(\s*(?:static_cast\s*<[^>]+>\s*\()?\s*[^)]+\)?\s*&\s*\w+\s*\)\s*<<\s*\w+"
        r"(?:\s*\|\s*\(\s*(?:static_cast\s*<[^>]+>\s*\()?\s*[^)]+\)?\s*&\s*\w+\s*\)\s*<<\s*\w+)+"
        r")",
        re.MULTILINE,
    ),
    # Simplified: detect lines with multiple bitshift + OR combinations
    re.compile(
        r"(\w+_?)\s*=\s*\(.*?<<.*?\|.*?<<.*?\)",
        re.DOTALL,
    ),
]

# Address calculation patterns
ADDRESS_CALC_PATTERNS = [
    re.compile(r"\bCalcFixpipeOffset\b"),
    re.compile(r"\w+Iter\s*\*\s*\w+L[01]\s*\+\s*\w+Iter\s*\*\s*\w+L[01]"),
    re.compile(r"\w+Stride\s*\*\s*\w+Iter"),
    re.compile(r"\w+Offset\s*=\s*.*?\*\s*\w+Iter"),
]

# Hot loop iteration variable patterns
HOT_LOOP_PATTERNS = [
    re.compile(r"for\s*\([^)]*\b(mL0Iter|kAL0Iter|nL0Iter|mAL1Iter|kAL1Iter)\b"),
]

# Scalar division/modulo patterns (non-constant operands)
SCALAR_DIVMOD_PATTERNS = [
    re.compile(r"(?<!=)\s*/\s*(?![\d/=*])([a-z]\w*)"),  # division by variable
    re.compile(r"(?<!=)\s*%\s*(?![\d%=])([a-z]\w*)"),     # modulo by variable
]


def classify_field(field_name: str, context_line: str) -> Tuple[str, str]:
    """Classify a field used in instruction parameter packing.

    Returns (classification, explanation).
    Classification priority: runtime > quasi-constant > compile-time > TilingData.
    More specific patterns are checked first to avoid false positives.
    """
    # Check runtime variables first (highest priority — avoids false TilingData match)
    for pat in RUNTIME_VAR_PATTERNS:
        if re.search(pat, field_name):
            return CLASS_RUNTIME_VAR, "依赖内层迭代变量，每次调用可能不同"

    # Check quasi-constants (depend on outer loop only)
    for pat in QUASI_CONST_PATTERNS:
        if re.search(pat, field_name):
            return CLASS_QUASI_CONST, "依赖外层循环变量，内层循环中固定"

    # Check compile-time constants
    if COMPILE_CONST_PATTERN.match(field_name):
        return CLASS_COMPILE_CONST, "全大写命名，编译期确定"

    # Check TilingData constants by access pattern in context
    for pat in TILING_FIELD_PATTERNS:
        if re.search(pat.replace(r"(\w+)", re.escape(field_name)), context_line):
            return CLASS_TILING_CONST, "来自 TilingData，kernel 执行期间不变"

    # Known TilingData fields by name
    tiling_fields = {
        "strideW", "strideH", "kernelW", "kernelH",
        "dilationW", "dilationH", "padL", "padR", "padU", "padD",
        "fmapC0", "fmapH", "fmapW",
    }
    if field_name in tiling_fields:
        return CLASS_TILING_CONST, "已知 TilingData 字段"

    # Default: unknown, treat as runtime
    return CLASS_RUNTIME_VAR, "无法确定来源，保守归类为运行时变量"


def find_param_packing(file_list: List[Tuple[str, str]]) -> List[Dict]:
    """Find instruction parameter packing code patterns in source files.

    Returns list of findings with location, variable name, and field analysis.
    """
    findings = []
    for rel_path, content in file_list:
        lines = content.split("\n")
        for i, line in enumerate(lines):
            # Detect bitwise packing: variable = (xxx << N) | (xxx << N) ...
            if ("<<" in line and "|" in line) or ("<<" in line and i + 1 < len(lines) and "|" in lines[i + 1]):
                # Gather multi-line expression
                expr_lines = [line]
                j = i + 1
                while j < len(lines) and (lines[j].strip().startswith("|") or lines[j].strip().startswith("((")):
                    expr_lines.append(lines[j])
                    j += 1
                expr = " ".join(l.strip() for l in expr_lines)

                # Must have at least 2 shift-or combinations to be param packing
                shift_count = expr.count("<<")
                if shift_count < 2:
                    continue

                # Extract the target variable name
                var_match = re.match(r"\s*(\w+_?)\s*=", line)
                if not var_match:
                    continue
                var_name = var_match.group(1)

                # Extract field names used in the expression
                # Look for identifiers before & or after cast
                field_names = set()
                # Pattern: (identifier & MASK) or (static_cast<...>(identifier) & MASK)
                for m in re.finditer(r"(?:static_cast\s*<[^>]+>\s*\(\s*)?([a-zA-Z_]\w*(?:->\w+)*(?:\.\w+)*)\s*(?:\)?\s*&)", expr):
                    name = m.group(1)
                    # Extract the leaf field name
                    leaf = name.split("->")[-1].split(".")[-1]
                    if not COMPILE_CONST_PATTERN.match(leaf):
                        field_names.add(leaf)

                # Classify each field
                field_analysis = []
                for fn in sorted(field_names):
                    cls, explanation = classify_field(fn, expr)
                    field_analysis.append({
                        "field": fn,
                        "classification": cls,
                        "explanation": explanation,
                    })

                # Determine precomputability
                all_precomputable = all(
                    fa["classification"] in (CLASS_TILING_CONST, CLASS_COMPILE_CONST)
                    for fa in field_analysis
                ) if field_analysis else False

                has_quasi = any(
                    fa["classification"] == CLASS_QUASI_CONST
                    for fa in field_analysis
                )

                if all_precomputable:
                    precompute_status = "完全可预计算"
                elif has_quasi and not any(fa["classification"] == CLASS_RUNTIME_VAR for fa in field_analysis):
                    precompute_status = "条件可预计算（准常量场景下可枚举）"
                elif any(fa["classification"] in (CLASS_TILING_CONST, CLASS_COMPILE_CONST, CLASS_QUASI_CONST) for fa in field_analysis):
                    precompute_status = "部分可预计算"
                else:
                    precompute_status = "不可预计算"

                findings.append({
                    "file": rel_path,
                    "line": i + 1,
                    "variable": var_name,
                    "shift_count": shift_count,
                    "fields": field_analysis,
                    "precompute_status": precompute_status,
                    "expression_preview": expr[:200] + ("..." if len(expr) > 200 else ""),
                })

    return findings


def find_address_calculations(code_text: str, file_list: List[Tuple[str, str]]) -> List[Dict]:
    """Find address calculation patterns that could be offloaded to host."""
    findings = []
    for rel_path, content in file_list:
        lines = content.split("\n")
        for i, line in enumerate(lines):
            for pat in ADDRESS_CALC_PATTERNS:
                if pat.search(line):
                    # Check if operands are constants
                    has_tiling = bool(re.search(r"convTiling\s*->|self_\s*->\s*ctx\.", line))
                    has_iter = bool(re.search(r"\w+Iter\b", line))
                    findings.append({
                        "file": rel_path,
                        "line": i + 1,
                        "pattern": pat.pattern[:80],
                        "code": line.strip()[:150],
                        "has_tiling_fields": has_tiling,
                        "has_runtime_iter": has_iter,
                        "offloadable": has_tiling and not has_iter,
                    })
                    break  # one match per line is enough
    return findings


def find_conditional_branches(file_list: List[Tuple[str, str]]) -> List[Dict]:
    """Find conditional branches inside hot loops."""
    findings = []
    for rel_path, content in file_list:
        lines = content.split("\n")
        in_hot_loop = False
        loop_depth = 0
        loop_var = ""

        for i, line in enumerate(lines):
            # Detect hot loop entry
            for pat in HOT_LOOP_PATTERNS:
                m = pat.search(line)
                if m:
                    in_hot_loop = True
                    loop_depth = 0
                    loop_var = m.group(1)

            if in_hot_loop:
                loop_depth += line.count("{") - line.count("}")
                if loop_depth < 0:
                    in_hot_loop = False
                    continue

                # Detect if/else inside hot loop
                if re.search(r"\bif\s*\(", line) and not re.search(r"#\s*if", line):
                    findings.append({
                        "file": rel_path,
                        "line": i + 1,
                        "loop_variable": loop_var,
                        "code": line.strip()[:150],
                    })

    return findings


def find_scalar_divmod(file_list: List[Tuple[str, str]]) -> List[Dict]:
    """Find scalar division and modulo operations with variable operands."""
    findings = []
    for rel_path, content in file_list:
        lines = content.split("\n")
        for i, line in enumerate(lines):
            # Skip comments and preprocessor
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("#") or stripped.startswith("*"):
                continue

            for pat in SCALAR_DIVMOD_PATTERNS:
                m = pat.search(line)
                if m:
                    findings.append({
                        "file": rel_path,
                        "line": i + 1,
                        "operand": m.group(1) if m.lastindex else "unknown",
                        "code": stripped[:150],
                    })
                    break
    return findings


def analyze_conv2d(file_list: List[Tuple[str, str]], code_text: str) -> Dict:
    """Full conv2d scalar bottleneck analysis."""
    return {
        "param_packing": find_param_packing(file_list),
        "address_calcs": find_address_calculations(code_text, file_list),
        "conditional_branches": find_conditional_branches(file_list),
        "scalar_divmod": find_scalar_divmod(file_list),
    }


# ---------------------------------------------------------------------------
# Strategy determination
# ---------------------------------------------------------------------------

def determine_strategy(report_data: Dict, analysis: Dict) -> List[Tuple[str, int, List[str]]]:
    """Determine optimization strategies based on analysis results.

    Returns list of (strategy_name, priority, [reasons]).
    """
    strategies = []

    # Strategy 1: Instruction parameter pre-computation (priority 1)
    packing = analysis.get("param_packing", [])
    precomputable = [p for p in packing if p["precompute_status"] != "不可预计算"]
    if precomputable:
        reasons = []
        for p in precomputable:
            reasons.append(
                "{}:{} — 变量 `{}` 含 {} 次位移操作，{}".format(
                    p["file"], p["line"], p["variable"],
                    p["shift_count"], p["precompute_status"]
                )
            )
        strategies.append(("指令参数预计算（Host 侧拼接，TilingData 传入）", 1, reasons))

    # Strategy 2: Address calculation offloading (priority 2)
    addr_calcs = analysis.get("address_calcs", [])
    offloadable = [a for a in addr_calcs if a["offloadable"]]
    if offloadable:
        reasons = []
        for a in offloadable:
            reasons.append(
                "{}:{} — `{}` 仅依赖 TilingData 字段，可外移至 Host".format(
                    a["file"], a["line"], a["code"][:80]
                )
            )
        strategies.append(("地址计算外移（Host 侧预计算地址偏移）", 2, reasons))

    # Additional insights: conditional branches
    branches = analysis.get("conditional_branches", [])
    if branches:
        reasons = ["{}:{} — 热循环 `{}` 内的条件分支: `{}`".format(
            b["file"], b["line"], b["loop_variable"], b["code"][:60]
        ) for b in branches[:5]]
        strategies.append(("热循环条件分支优化（循环不变判断外提）", 3, reasons))

    # Additional insights: scalar div/mod
    divmod = analysis.get("scalar_divmod", [])
    if divmod:
        reasons = ["{}:{} — `{}`".format(d["file"], d["line"], d["code"][:80]) for d in divmod[:5]]
        strategies.append(("标量除法/取模优化（替换为位运算或预计算）", 4, reasons))

    return sorted(strategies, key=lambda x: x[1])


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def generate_optimization_report(
    report_path: str, code_dir: str, operator_type: str
) -> str:
    report_data = parse_report(report_path)
    file_list = scan_source_files(code_dir)
    code_text = merge_source_text(file_list)

    if operator_type == "conv2d":
        analysis = analyze_conv2d(file_list, code_text)
    else:
        analysis = {
            "param_packing": [],
            "address_calcs": [],
            "conditional_branches": [],
            "scalar_divmod": [],
        }

    strategies = determine_strategy(report_data, analysis)

    lines: List[str] = []
    lines.append("# Scalar Bound 性能优化分析报告")
    lines.append("")
    lines.append("**算子类型**: `{}`".format(operator_type))
    lines.append("**源码目录**: `{}`".format(code_dir))
    lines.append("**流水分析报告**: `{}`".format(report_path))
    lines.append("**Bound 判定**: {}".format(report_data["bound_type"]))
    lines.append("**Case 总时间**: {}".format(report_data["case_time"]))
    lines.append("")

    # Pipeline percentages summary
    pcts = report_data["percentages"]
    scalar_pct = pcts.get("SCALAR", 0)
    scalarldst_pct = pcts.get("SCALARLDST", 0)
    lines.append("**SCALAR 流水线占比**: {:.1f}%".format(scalar_pct))
    lines.append("**SCALARLDST 流水线占比**: {:.1f}%".format(scalarldst_pct))
    lines.append("")

    # --- Section 1: Scalar bottleneck pattern identification ---
    lines.append("## 第 1 步：Scalar 瓶颈代码模式识别")
    lines.append("")

    _emit_param_packing_section(lines, analysis["param_packing"])
    _emit_address_calc_section(lines, analysis["address_calcs"])
    _emit_branch_section(lines, analysis["conditional_branches"])
    _emit_divmod_section(lines, analysis["scalar_divmod"])

    # Summary stats
    lines.append("### 识别摘要")
    lines.append("")
    lines.append("| 瓶颈类型 | 检测数量 | 可优化数量 |")
    lines.append("|----------|---------|-----------|")
    packing = analysis["param_packing"]
    packing_opt = [p for p in packing if p["precompute_status"] != "不可预计算"]
    lines.append("| 指令参数拼接 | {} | {} |".format(len(packing), len(packing_opt)))
    addr = analysis["address_calcs"]
    addr_opt = [a for a in addr if a["offloadable"]]
    lines.append("| 地址偏移计算 | {} | {} |".format(len(addr), len(addr_opt)))
    lines.append("| 热循环条件分支 | {} | — |".format(len(analysis["conditional_branches"])))
    lines.append("| 标量除法/取模 | {} | — |".format(len(analysis["scalar_divmod"])))
    lines.append("")

    # --- Section 2: Strategy matching ---
    lines.append("## 第 2 步：策略匹配")
    lines.append("")

    if strategies:
        lines.append("共匹配到 **{}** 个优化策略：".format(len(strategies)))
        lines.append("")
        for name, priority, reasons in strategies:
            lines.append("### 策略 {}（优先级 {}）：{}".format(priority, priority, name))
            lines.append("")
            lines.append("**匹配依据**：")
            for r in reasons:
                lines.append("- {}".format(r))
            lines.append("")
    else:
        lines.append("未匹配到适用的优化策略。可能原因：")
        lines.append("- 源码中未检测到已知的 scalar 瓶颈模式")
        lines.append("- 当前算子类型 `{}` 的分析规则尚未完善".format(operator_type))
        lines.append("")

    # --- Section 3: Optimization measures ---
    lines.append("## 第 3 步：优化措施")
    lines.append("")

    for name, priority, reasons in strategies:
        if priority == 1:
            _emit_precompute_strategy(lines, analysis["param_packing"])
        elif priority == 2:
            _emit_address_offload_strategy(lines, analysis["address_calcs"])
        elif priority == 3:
            _emit_branch_optimization(lines, analysis["conditional_branches"])
        elif priority == 4:
            _emit_divmod_optimization(lines, analysis["scalar_divmod"])

    return "\n".join(lines)


def _emit_param_packing_section(lines: List[str], findings: List[Dict]):
    """Emit parameter packing findings."""
    lines.append("### 1. 指令参数拼接代码")
    lines.append("")
    if not findings:
        lines.append("未检测到指令参数拼接代码。")
        lines.append("")
        return

    lines.append("检测到 **{}** 处指令参数拼接：".format(len(findings)))
    lines.append("")

    for f in findings:
        lines.append("#### `{}` ({}:{})".format(f["variable"], f["file"], f["line"]))
        lines.append("")
        lines.append("- 位移操作数：{}".format(f["shift_count"]))
        lines.append("- 预计算判定：**{}**".format(f["precompute_status"]))
        lines.append("")

        if f["fields"]:
            lines.append("| 字段 | 分类 | 说明 |")
            lines.append("|------|------|------|")
            for fa in f["fields"]:
                icon = {"TilingData 常量": "✅", "编译期常量": "✅",
                         "准常量": "⚠️", "运行时变量": "❌"}.get(fa["classification"], "?")
                lines.append("| `{}` | {} {} | {} |".format(
                    fa["field"], icon, fa["classification"], fa["explanation"]
                ))
            lines.append("")

        lines.append("```cpp")
        lines.append(f["expression_preview"])
        lines.append("```")
        lines.append("")


def _emit_address_calc_section(lines: List[str], findings: List[Dict]):
    """Emit address calculation findings."""
    lines.append("### 2. 地址偏移计算")
    lines.append("")
    if not findings:
        lines.append("未检测到复杂地址偏移计算。")
        lines.append("")
        return

    lines.append("检测到 **{}** 处地址计算，其中 **{}** 处可外移至 Host：".format(
        len(findings), sum(1 for f in findings if f["offloadable"])
    ))
    lines.append("")
    lines.append("| 文件 | 行号 | 代码片段 | 含 Tiling 字段 | 含运行时迭代 | 可外移 |")
    lines.append("|------|------|---------|--------------|------------|-------|")
    for f in findings:
        lines.append("| `{}` | {} | `{}` | {} | {} | {} |".format(
            f["file"], f["line"], f["code"][:60],
            "是" if f["has_tiling_fields"] else "否",
            "是" if f["has_runtime_iter"] else "否",
            "✅" if f["offloadable"] else "❌",
        ))
    lines.append("")


def _emit_branch_section(lines: List[str], findings: List[Dict]):
    """Emit conditional branch findings."""
    lines.append("### 3. 热循环条件分支")
    lines.append("")
    if not findings:
        lines.append("未检测到热循环内条件分支。")
        lines.append("")
        return

    lines.append("检测到 **{}** 处热循环内条件分支：".format(len(findings)))
    lines.append("")
    for f in findings[:10]:  # limit output
        lines.append("- `{}:{}` — 循环变量 `{}`：`{}`".format(
            f["file"], f["line"], f["loop_variable"], f["code"][:80]
        ))
    lines.append("")


def _emit_divmod_section(lines: List[str], findings: List[Dict]):
    """Emit scalar division/modulo findings."""
    lines.append("### 4. 标量除法/取模运算")
    lines.append("")
    if not findings:
        lines.append("未检测到标量除法/取模运算。")
        lines.append("")
        return

    lines.append("检测到 **{}** 处标量除法/取模：".format(len(findings)))
    lines.append("")
    for f in findings[:10]:
        lines.append("- `{}:{}` — `{}`".format(f["file"], f["line"], f["code"][:80]))
    lines.append("")


def _emit_precompute_strategy(lines: List[str], findings: List[Dict]):
    """Emit detailed instruction parameter pre-computation strategy."""
    lines.append("### 策略 1：指令参数预计算")
    lines.append("")
    lines.append("**核心思路**：将 kernel 运行时的指令参数拼接（位运算）移到 Host 侧 Tiling 阶段完成，"
                 "预计算结果存入 TilingData 字段，kernel 直接读取。")
    lines.append("")

    precomputable = [f for f in findings if f["precompute_status"] != "不可预计算"]

    for f in precomputable:
        lines.append("#### `{}` 优化方案".format(f["variable"]))
        lines.append("")

        if f["precompute_status"] == "完全可预计算":
            lines.append("**方式：完全预计算**")
            lines.append("")
            lines.append("所有字段均为 TilingData 常量或编译期常量，整个表达式可在 Host 侧预计算。")
            lines.append("")
            lines.append("**具体做法**：")
            lines.append("1. 在 TilingData 结构体中新增字段（如 `{}Precomputed`），类型为 `uint64_t`".format(f["variable"].rstrip("_")))
            lines.append("2. Host 侧 Tiling 阶段用相同位运算逻辑拼接，写入新字段")
            lines.append("3. Kernel 中直接读取 `convTiling->{}Precomputed`，替换原位运算代码".format(f["variable"].rstrip("_")))
            lines.append("")
        elif "条件" in f["precompute_status"]:
            lines.append("**方式：条件预计算（枚举准常量取值）**")
            lines.append("")
            lines.append("含准常量字段，在 normal/tail 场景下取值可枚举。")
            lines.append("")
            lines.append("**具体做法**：")
            lines.append("1. 在 TilingData 中新增 `{}Normal` 和 `{}Tail` 两个字段".format(
                f["variable"].rstrip("_"), f["variable"].rstrip("_")))
            lines.append("2. Host 侧分别预计算 normal 和 tail 场景的值")
            lines.append("3. Kernel 中根据迭代位置选择对应的预计算值")
            lines.append("")
        else:
            lines.append("**方式：部分预计算**")
            lines.append("")
            lines.append("混合常量和运行时变量字段。将常量部分预计算为\"基础值\"，"
                         "kernel 中仅与运行时部分做一次按位或。")
            lines.append("")
            lines.append("**具体做法**：")
            lines.append("1. 在 TilingData 中新增 `{}Base` 字段，存储常量部分的预计算值".format(f["variable"].rstrip("_")))
            lines.append("2. Kernel 中：`{var} = convTiling->{base} | (runtime_part << offset)`".format(
                var=f["variable"], base=f["variable"].rstrip("_") + "Base"))
            lines.append("")

    lines.append("**预期收益**：")
    lines.append("")
    total_shifts = sum(f["shift_count"] for f in precomputable)
    lines.append("- 每次调用减少 ~{} 条标量位运算指令".format(total_shifts))
    lines.append("- 在多层嵌套循环中，累计减少量 = {} × 循环次数".format(total_shifts))
    lines.append("- SCALAR 流水线 busy 时间预期下降 **10%–30%**")
    lines.append("")


def _emit_address_offload_strategy(lines: List[str], findings: List[Dict]):
    """Emit address calculation offloading strategy."""
    lines.append("### 策略 2：地址计算外移")
    lines.append("")
    lines.append("**核心思路**：将仅依赖 TilingData 的地址偏移计算移到 Host 侧，"
                 "减少 kernel 中的乘法和除法运算。")
    lines.append("")

    offloadable = [f for f in findings if f["offloadable"]]
    if offloadable:
        lines.append("**可外移的地址计算**：")
        lines.append("")
        for f in offloadable:
            lines.append("- `{}:{}` — `{}`".format(f["file"], f["line"], f["code"][:80]))
        lines.append("")

    lines.append("**具体做法**：")
    lines.append("1. 将固定地址偏移（batch stride、channel stride 等）预计算到 TilingData 中")
    lines.append("2. Kernel 中直接读取预计算偏移，替换乘法运算")
    lines.append("")
    lines.append("**预期收益**：SCALAR busy 时间预期下降 **5%–15%**")
    lines.append("")


def _emit_branch_optimization(lines: List[str], findings: List[Dict]):
    """Emit branch optimization strategy."""
    lines.append("### 策略 3：热循环条件分支优化")
    lines.append("")
    lines.append("**核心思路**：将循环不变的条件判断提到循环外，减少分支预测开销。")
    lines.append("")
    lines.append("**具体做法**：")
    lines.append("1. 分析 `if` 条件中的变量是否在循环内变化")
    lines.append("2. 不变条件外提，将循环体拆分为两个特化版本")
    lines.append("3. 如条件依赖 Tiling 参数，可在 Host 侧预判并通过 flag 传入")
    lines.append("")
    lines.append("**预期收益**：减少分支预测失败的流水线冲刷开销")
    lines.append("")


def _emit_divmod_optimization(lines: List[str], findings: List[Dict]):
    """Emit division/modulo optimization strategy."""
    lines.append("### 策略 4：标量除法/取模优化")
    lines.append("")
    lines.append("**核心思路**：标量除法和取模指令延迟高，尽量替换为位运算或预计算。")
    lines.append("")
    lines.append("**具体做法**：")
    lines.append("1. 除数为 2 的幂：替换为右移（`/ 2^n` → `>> n`）和按位与（`% 2^n` → `& (2^n - 1)`）")
    lines.append("2. 除数为 Tiling 常量：在 Host 侧预计算商和余数，通过 TilingData 传入")
    lines.append("3. 循环内的除法：尝试用递增代替（`i / stride` → 每 stride 步递增一次）")
    lines.append("")
    lines.append("**预期收益**：减少标量除法/取模指令的延迟开销")
    lines.append("")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def default_output_path(report_path: str) -> str:
    base = os.path.splitext(os.path.abspath(report_path))[0]
    return base + "_scalar_optimization.md"


def main():
    parser = argparse.ArgumentParser(
        description="Analyze 'SCALAR BOUND' pipeline report and produce scalar optimization strategies."
    )
    parser.add_argument("--report", required=True, help="Path to pipeline_bound_report.md")
    parser.add_argument("--code-dir", required=True, help="Operator source code directory")
    parser.add_argument("--operator", default="conv2d",
                        help="Operator type (default: conv2d)")
    parser.add_argument("-o", "--output", metavar="PATH",
                        help="Output Markdown path (default: <report_stem>_scalar_optimization.md)")
    parser.add_argument("--stdout", action="store_true",
                        help="Print report to stdout instead of writing a file")
    args = parser.parse_args()

    if args.operator not in ("conv2d",):
        print("Error: operator '{}' is not yet supported. Supported: conv2d".format(args.operator),
              file=sys.stderr)
        sys.exit(1)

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
    print("Report written to: {}".format(out_path))


if __name__ == "__main__":
    main()
