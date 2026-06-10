---
name: ops-simulator
description: NPU 仿真器技能。提供 CANN Simulator 的使用指导，包括精度仿真、性能仿真、流水线分析。当需要在无 NPU 硬件环境下验证算子功能、分析性能瓶颈、定位精度问题时使用。也用于分析已有的 cannsim 性能报告（summary.json）并给出优化建议 / Also use when analyzing an existing cannsim performance report (summary.json) to identify the bottleneck and recommend optimizations.
---

# NPU 仿真器使用指南

## 概述

CANN Simulator 是一款面向算子开发场景的 SoC 级芯片仿真工具，通过 `cannsim` 命令行工具提供以下能力：

- **精度仿真**：输出 bit 级精度结果，协助算子精度验证
- **性能仿真**：输出指令流水图，协助定位性能瓶颈


### cannsim 主命令

`cannsim` 是性能仿真分析的命令行入口，提供两个子命令：

| 子命令 | 功能 | 说明 |
|--------|------|------|
| `cannsim record` | 执行仿真 | 在仿真环境中运行用户程序，记录仿真数据 |
| `cannsim report` | 生成报告 | 基于仿真结果生成性能分析报告和流水线图 |

**使用方式**：`cannsim <子命令> [选项]`

## 适用场景

| 场景 | 说明 |
|------|------|
| 无 NPU 硬件环境 | 在没有真实 NPU 硬件的情况下进行算子开发 |
| 精度验证 | 需要 bit 级精度验证的场景 |
| 性能调优 | 需要分析指令流水、定位性能瓶颈 |
| 资源受限 | 芯片资源紧缺时的替代验证方案 |

### 使用约束

| 约束项 | 说明 |
|--------|------|
| 芯片限制 | 仅支持 Ascend 950 芯片架构 |
| 单卡场景 | 仅支持单卡，代码中只能设置为 0 卡 |
| 算子类型 | 仅支持 AI Core 计算类算子（不支持 MC2/HCCL） |
| 架构限制 | 支持 X86，ARM |

## 使用步骤

### 1. 执行仿真

```bash
# 精度仿真 + 性能仿真（生成报告）
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report

# 指定输出目录
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report -o ./sim_output

# 传递算子自定义参数
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report -u "--shape 1024,1024 --dtype float16"
```

### 2. 生成性能报告

```bash
# 从仿真结果生成流水线报告（默认当前目录）
cannsim report -e ./cannsim_Ascend950_*

# 指定输出目录
cannsim report -e ./cannsim_Ascend950_* -o ./report_output

# 指定查看的 Core ID
cannsim report -e ./cannsim_Ascend950_* -n 0         # 查看单个 core
cannsim report -e ./cannsim_Ascend950_* -n 0-2       # 查看 core 范围
cannsim report -e ./cannsim_Ascend950_* -n 0-2,5,12-14  # 混合格式
cannsim report -e ./cannsim_Ascend950_* -n all       # 查看所有 core
```

### 3. 查看输出文件

```
cannsim_output/
├── cannsim.log               # 仿真执行日志
└── report/
    ├── trace_core0.json      # 指令流水图文件
    └── ...
```

### 4. 性能瓶颈定位（Trace 空泡分析）

cannsim 生成的 `trace_core*.json` 是 Chrome Trace Format，包含每个 core 各 pipeline（SCALAR/VECTOR/MTE2/CUBE 等）的指令级周期事件。按 `references/pipeline-bubble-analysis.md` 的判定标准自主分析：

> 提示：trace 分析成本高。建议先用 `summary.json` 做快速诊断（见下方 Performance Analysis 章节），仅在需要确认根因时下钻到 trace。

**分析目标**：定位主 pipeline（VECTOR/CUBE）idle 空泡的根因。

**核心方法**：
1. **空泡分类**：按 7 大类 / ~30 子类型标准判定等待原因（DATA_STALL、SCALAR_OVERHEAD、STRUCTURAL 等）
2. **因果归因**：检查"主 pipeline idle 时谁在 busy"，追踪具体阻塞源
3. **周期性模式检测**：判断空泡是系统性（每个 tile 重复）还是偶发
4. **重叠度判定**：验证双缓冲是否生效（MTE2 与 VECTOR/CUBE 时间重叠比例）

## 命令参考

### cannsim record - 执行仿真

在 AscendOps 仿真环境中运行用户程序，记录仿真数据。

**基本语法**：`cannsim record <user_app> -s <SOC_VERSION> [选项]`

| 参数 | 简写 | 必填 | 说明 |
|------|------|------|------|
| `user_app` | - | 是 | 用户编译后的可执行程序路径 |
| `--soc-version` | `-s` | 是 | 目标芯片版本（如 Ascend950） |
| `--gen-report` | `-g` | 否 | 仿真结束后生成性能报告 |
| `--output` | `-o` | 否 | 仿真结果输出目录 |
| `--user-option` | `-u` | 否 | 传递给用户程序的自定义参数 |

**示例**：
```bash
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report -o ./sim_output
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report -u "--shape 1024,1024"
```

### cannsim report - 生成性能报告

基于仿真结果生成可视化的性能分析报告和指令流水线图。

**基本语法**：`cannsim report -e <EXPORT_FOLDER> [选项]`

| 参数 | 简写 | 必填 | 说明 |
|------|------|------|------|
| `--export` | `-e` | 是 | 仿真结果文件夹路径（cannsim record 的输出） |
| `--output` | `-o` | 否 | 流水线图输出目录 |
| `--core-id` | `-n` | 否 | 指定 Core ID（支持 0、0-2、0-2,5、all 等格式） |

**示例**：
```bash
cannsim report -e ./cannsim_Ascend950_*
cannsim report -e ./cannsim_Ascend950_* -n 0-2
cannsim report -e ./cannsim_Ascend950_* -n all -o ./report_output
```

> 详细命令参数、输出目录结构、返回值说明见 [references/simulator-advanced.md](references/simulator-advanced.md)

## 常见问题

| 问题 | 解决方法 |
|------|---------|
| 仿真失败 | 确保代码中只设置 0 卡，仅使用 AI Core 计算算子 |
| 性能报告未生成 | 确保使用 `--gen-report` 参数 |
| 找不到仿真结果 | 使用 `-o` 指定输出目录，或检查当前目录下的 `cannsim_*` 文件夹 |

## 参考资料

| 文件 | 内容 | 何时查阅 |
|------|------|---------|
| `references/simulator-advanced.md` | 仿真进阶命令参考 | 需要高级参数或批量仿真时 |
| `references/troubleshooting.md` | 问题排查指南 | 仿真失败或报告未生成时 |
| `references/pipeline-bubble-analysis.md` | 指令流水空泡分类、因果归因、周期性模式检测 | 生成 trace 后，定位性能瓶颈根因时 |
| `scripts/trace_bubble_analyzer.py` | 自动化空泡分析脚本（兼容 msprof/cannsim 双格式） | 批量分析多核 trace 或获取预分析报告时 |
| `references/performance-metrics-reference.md` | summary.json 字段、阈值、Analysis Priority | 分析 summary.json 时 |
| `references/performance-issues-general.md` | 多核负载不均衡 | 分析 summary.json 时 |
| `references/performance-issues-aic.md` | AIC: CUBE/MTE2/MTE1/FIXPIPE/SCALAR + L0C→UB | 分析 summary.json 时 |
| `references/performance-issues-aiv.md` | AIV: VECTOR/MTE2/MTE3/SCALAR + SIMT | 分析 summary.json 时 |
| `references/performance-issues-template.md` | 新增 issue 条目的规范 | 维护 |

---

## Performance Analysis

分析已有 `summary.json`（无需重跑），定位瓶颈并给出优化方向。

> **summary.json vs trace — which to use**: start here. `summary.json` is cheap (a few KB of aggregated metrics) and the Quick Diagnosis below resolves most cases. Drop down to trace-level bubble analysis (§4 above, `references/pipeline-bubble-analysis.md`) only when the summary names a bound type but not its cause — e.g. overlap is low yet double buffering is already enabled in the source, or you need to see *which* instruction stalls the pipe and when. Summary first, trace to confirm causality.

### Analysis Workflow

1. **Generate Report** — run `cannsim record --gen-report` or `cannsim report`
2. **Read `summary.json`** — located at `sim_output/cannsim_*/report/summary.json`
3. **Check `top_level_diagnosis`** — read `dominant_pipeline` and `imbalance_ratio` for immediate orientation
4. **Identify Bound type** — follow the quick diagnosis table below, then consult the relevant reference
5. **Recommend Fixes** — apply concrete actions from the issue reference
6. **Iterate & Verify** — re-run simulation, compare metric changes

### summary.json Structure

`summary.json` has 8 sections; six are always present and two (`cache`, `bandwidth`) may be absent. Full field definitions, thresholds, and the canonical "Analysis Priority" ordering are in [performance-metrics-reference.md](references/performance-metrics-reference.md) — single source of truth.

### Quick Diagnosis

**Step 0 — Core count**: check `kernel_info.ai_core_active`. If `== 1` on a multi-core chip, the kernel is single-core — launching all cores is the primary fix and outranks every bound-type rule below. `imbalance_ratio` will read `1.0` (only one core traced) and **must not** be taken as "balanced"; all overlaps near zero here are a single-core artifact, not a double-buffer problem. Go to [general §1.1](references/performance-issues-general.md) and do not proceed to the bound-type table until the kernel is multi-core.

**Step 1 — Multi-core balance**: check `top_level_diagnosis.imbalance_ratio`
- `> 1.3` → load-balancing tiling needed
- `> 2.0` → severe imbalance, treat as primary bottleneck before anything else

**Step 1.5 — Kernel utilization sanity check**: if `dominant_pipeline_util < 0.50` **AND** all `pipeline_overlap.*` near zero **AND** the compute pipe is idle — for a **Cube** kernel `AIC_CUBE.mean < 0.10`, for a **pure-vector** kernel `AIVx_SIMD.mean` **and** `AIVx_SIMT.mean` both `< 0.05` — the kernel isn't doing enough work to analyse (likely `blockDim` too large for shape, or shape too small). `imbalance_ratio` is **not** required (a balanced too-small shape still qualifies). Go to [general §2 Kernel Underutilization](references/performance-issues-general.md); do not proceed to Step 2 — bound-type rules will misfire.

**Step 2 — Identify Bound type** from `top_level_diagnosis.dominant_pipeline` (table derived from [performance-metrics-reference.md](references/performance-metrics-reference.md) §2 Utilization interpretation / §3 — that file is the single source of truth for thresholds):

| Dominant Pipeline | Bound Type | Key Metric to Check Next | Primary Action |
|-------------------|------------|--------------------------|----------------|
| `AIC_CUBE` (mean > 0.80) | CUBE Bound | `pipeline_overlap.AIC_MTE2_vs_AIC_CUBE`, `AIC_MTE1_vs_AIC_CUBE` | Stagger Cube/Vector inter-core; double buffer L0A/L0B and L1 |
| `AIVx_SIMD` (mean > 0.50) | VECTOR Bound | `aiv_vector_instructions.ub_traffic_ratio` | Use VF RegAPI if `ub_traffic_ratio ≥ 1.0` |
| `AIVx_SIMT` (highest) | SIMT Bound | `SIMT_ExecIPC`, `SIMT_BranchIPC` | Already SIMT; if branch-divergent (low `SIMT_BranchIPC`) reduce divergence. See [aiv §5](references/performance-issues-aiv.md) |
| `AIC_MTE2` / `AIVx_MTE2` | MTE2 Bound | `bandwidth.*.avg_transaction_gbps` | Double buffer; UB batching if DMA granularity is small |
| `AIC_MTE1` | MTE1 Bound | `pipeline_overlap.AIC_MTE1_vs_AIC_CUBE` | Double buffer on L0A/L0B |
| `AIC_FIXP` | FIXPIPE Bound | `pipeline_overlap.AIC_FIXP_vs_AIC_CUBE` | If < 0.30: CUBE stalls draining L0C → increase N-axis tile size |
| `AIC_SCALAR` / `AIVx_SCALAR` | SCALAR Bound | `scalar_instructions.*.load_store_ratio`, `pipeline_overlap.AIC_SCALAR_vs_AIC_CUBE` | Spill if ratio ≥ 0.30; backpressure if SCALAR_vs_CUBE overlap high |

**Step 3 — Bandwidth / transport cross-check** (independent of `dominant_pipeline`):
- If `bandwidth` is present: scan for *redundant* transports — most commonly `AIC_FIXPIPE_L0C_TO_OUT` + `AIVx_MTE2_OUT_TO_UB` carrying the same payload. That signature means the matmul tile is being round-tripped through GM and can be eliminated with an L0C→UB direct Fixpipe.
- If `bandwidth` is absent: use the fallback signals — `pipe_utilization.AIVx_MTE2.mean > 0` in a kernel that should not need any AIV-side GM input, plus `pipeline_overlap.AIC_CUBE_vs_AIVx_VEC = 0`. Same root cause, same fix.

See [performance-issues-aic.md §5](references/performance-issues-aic.md).

Detailed diagnosis trees and fix methods:
- [performance-issues-general.md](references/performance-issues-general.md) — multi-core load imbalance
- [performance-issues-aic.md](references/performance-issues-aic.md) — CUBE / MTE2 / MTE1 / FIXPIPE Bound (AIC), Cube→Vector L0C→UB direct, SCALAR Bound (AIC)
- [performance-issues-aiv.md](references/performance-issues-aiv.md) — VECTOR Bound, MTE2/MTE3 Bound (AIV), pipeline overlap
