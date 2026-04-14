---
name: ascendc-pipeline-bound-analysis
description: 分析 cannsim 流水图 trace_core*.json，统计各流水线指令时间、气泡（SCALAR/SCALARLDST 不统计气泡）、头开销（case 起点到首条 MTE2），并按规则判定 bound。当用户提到"流水图分析"、"bound 分析"、"瓶颈判断"、"pipeline bound"、"气泡分析"、"头开销"时使用。
---

# 流水图 Bound 分析

解析 cannsim 输出的 `trace_core*.json`，提取 8 条关键流水线的指令执行时间与气泡时间，判断 case 的 bound 类型。

## 使用方式

```bash
python3 scripts/pipeline_bound_analyze.py <trace_file> [-o custom_report.md] [--stdout]
```

- `<trace_file>`：cannsim 仿真输出的 Chrome Trace JSON 路径（可为 `trace_core*.json` 或无后缀的 JSON 文件）
- **默认**：在与 trace **同目录** 生成 **`{trace 文件名（去扩展名）}_pipeline_bound_report.md`**
- `-o PATH`：指定报告 Markdown 的保存路径
- `--stdout`：将报告打印到标准输出，不写文件

## 分析的流水线单元

| 单元 | 说明 |
|------|------|
| MTE2 | GM → UB/L1 搬入 |
| MTE1 | L1 → L0A/L0B 搬运 |
| CUBE | 矩阵运算 |
| SCALAR | 标量运算（流程控制、地址计算）；**不统计气泡时间** |
| SCALARLDST | 标量内存访问；**不统计气泡时间** |
| FIXP | 定点流水线 |
| MTE3 | UB → GM 搬出 |
| PUSHQ | 队列管理 |

## 输出内容

1. **每条流水线的统计**：
   - 指令执行总时间（合并重叠区间，不重复计算）
   - 气泡时间（指令间的空闲间隙总和；**SCALAR、SCALARLDST 不统计气泡**，报告中为 —）
   - 占 case 执行总时间的百分比

2. **Case 执行总时间**：所有流水线事件的 max(end) − min(start)

3. **头开销时间**：case 起点（全局最小时间）到 **第一条 MTE2 指令起点** 的时间；若无 MTE2 事件则标注无法计算。

4. **Bound 判断**（优先级从高到低）：

| 优先级 | Bound 类型 | 判断规则 |
|--------|-----------|---------|
| 1 | MTE2 BOUND | MTE2 busy 占 case > 80%，或（MTE2 在 8 条中占比最大且 > 70%） |
| 2 | CUBE BOUND | CUBE busy 占 case > 80%，或（CUBE 在 8 条中占比最大且 > 70%） |
| 3 | VEC BOUND | PUSHQ busy 占 case > 80% |
| 4 | FIXP BOUND | FIXP busy 占 case > 80% |
| 5 | MTE3 BOUND | MTE3 busy 占 case > 80% |
| 6（最低） | SCALAR BOUND | SCALAR busy 占 case > 80%，或 SCALARLDST busy 占 case > 80% |
| — | **无 bound** | 以上条件均不满足 |

## 工作流

1. 用户提供 trace 文件路径
2. 运行分析脚本（默认生成 Markdown 报告文件）：
   ```bash
   python3 scripts/pipeline_bound_analyze.py <trace_file>
   ```
3. 打开同目录下的 `{trace_stem}_pipeline_bound_report.md` 阅读结果
4. 向用户说明 bound 类型和各流水线占比，必要时给出优化建议

## 依赖

Python 3.6+，仅使用标准库（json、collections、argparse），无外部依赖。
