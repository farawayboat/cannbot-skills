# CP4 性能约束 Harness 开发计划

## 1. 背景

当前 `ops-registry-invoke` 工作流中的 CP4 是性能验收后的用户确认点：展示性能验收结果，并询问是否进入上库阶段。

新的目标是将 CP4 改造成一个独立的性能约束 Harness 子 agent，用来基于前序性能结果、需求约束、baseline 和 profile 证据，判断算子是否达到性能约束标准。CP4 不再只是用户确认，而是阶段三到阶段四之间的自动性能门禁。

## 2. 设计目标

1. 将 CP4 明确定义为性能约束门禁，而不是用户确认点。
2. 新增 `ascendc-ops-performance-harness` 子 agent，专门执行性能约束判定。
3. 将 3.1 和 CP4 职责拆开：
   - 3.1 负责性能结果采集与分析。
   - CP4 负责根据约束标准做 PASS/WARN/FAIL 判定。
4. CP4 输出机器可读结果和人工可读报告。
5. 如执行性能验收，只有 CP4 判定通过时，才允许进入阶段四上库。

## 3. 非目标

1. CP4 不负责重新采集性能数据。
2. CP4 不负责修改 Kernel/Tiling 代码。
3. CP4 不自动更新 baseline。
4. CP4 不替代 `ops-profiling`，只消费其结果。
5. CP4 不允许在性能约束失败时自动放行。

## 4. 新流程设计

```text
阶段二：开发完成
    |
    v
迭代三验收通过
    |
    v
CP3：用户确认是否执行性能验收
    |
    +-- 跳过性能验收 --> 阶段四：上库
    |
    +-- 执行性能验收
            |
            v
        3.1 性能结果采集与分析
            |
            v
        CP4 性能约束 Harness
            |
            +-- PASS --> 阶段四：上库
            |
            +-- WARN/FAIL --> 汇报用户决策，禁止自动进入上库
```

## 5. 3.1 职责设计

### 5.1 负责内容

`3.1 性能结果采集与分析` 由 `ascendc-ops-developer` 执行。

主要职责：

- 执行性能采集或读取已有性能结果。
- 整理 case 级性能数据。
- 记录 profile 摘要路径。
- 输出 `performance-report.md`。

### 5.2 输出文件

```text
operators/{operator_name}/docs/performance-report.md
```

### 5.3 报告建议字段

```markdown
**状态**: ✅完成 / ❌失败

**性能摘要**:
| Case | dtype | shape | p50(us) | p90(us) | p95(us) | min(us) | max(us) |
|------|-------|-------|---------|---------|---------|---------|---------|

**性能分析**:
- 理论算力利用率: X%
- 内存带宽利用率: X%
- profile 摘要路径: path/to/summary.txt
```

### 5.4 判定边界

3.1 只判断性能结果是否采集完整，不判断算子是否达标。最终达标判断全部交给 CP4。

## 6. CP4 Harness 子 Agent 设计

### 6.1 Agent 名称

```text
ascendc-ops-performance-harness
```

### 6.2 职责

负责读取前序性能结果和性能约束，执行 case 级性能门禁判定，并输出整体结论。

### 6.3 不负责内容

- 不修改算子实现。
- 不执行性能优化。
- 不更新 baseline。
- 不跳过缺失约束。

### 6.4 输入来源

按优先级读取：

1. `operators/{operator_name}/docs/REQUIREMENTS.md`
2. `operators/{operator_name}/perf/perf_constraints.json`
3. `operators/{operator_name}/perf/perf_baseline.json`
4. `operators/{operator_name}/docs/TEST.md`
5. `operators/{operator_name}/docs/DESIGN.md`
6. `operators/{operator_name}/docs/performance-report.md`
7. profile 证据文件：
   - `summary.txt`
   - `OpBasicInfo.csv`
   - `PipeUtilization.csv`
   - `perf_result.json`
   - `profile_summary.json`

如果缺少 `performance-report.md`，或者无法解析出可执行性能约束，CP4 必须失败。

## 7. CP4 判定规则

### 7.1 硬性约束

延迟约束：

```text
actual_latency <= target_latency
```

吞吐约束：

```text
actual_throughput >= target_throughput
```

baseline 约束：

```text
measured_p50_us <= min(max_us, baseline_us * (1 + tolerance))
```

如果没有配置 `max_us`：

```text
measured_p50_us <= baseline_us * (1 + tolerance)
```

### 7.2 理论模型约束

如果存在 `estimated_total_us`：

```text
model_error = measured_p50_us / estimated_total_us
```

建议规则：

| 条件 | 结果 |
|------|------|
| `model_error <= model_error_limit` | PASS |
| 硬性耗时通过，但 `model_error` 超限 | WARN |
| 硬性耗时失败，且 `model_error` 超限 | FAIL |

默认模型误差阈值：

| 模型成熟度 | 默认阈值 |
|------------|----------|
| 初始模型 | 1.50 |
| 已完成 profile 校准 | 1.35 |
| 已完成 microbenchmark 校准 | 1.20 |

### 7.3 Profile 约束

支持显式 profile 限制：

- `resource_conflict_ratio <= resource_conflict_ratio_max`
- `scalar_ratio <= scalar_ratio_max`
- `l2_hit_rate >= l2_hit_rate_min`
- `bw_usage_rate >= bw_usage_rate_min`

没有显式配置时，参考 `ops-profiling` 的通用标准：

| 条件 | 结果 |
|------|------|
| 最长流水实际耗时与理论耗时差距 `<20%` | PASS |
| 差距 `20-50%` | WARN |
| 差距 `>50%` | FAIL |

### 7.4 整体状态聚合

CP4 整体状态按 case 级结果聚合：

| 条件 | 整体状态 | 是否允许进入上库 |
|------|----------|------------------|
| 任一 case 为 FAIL，或无可执行约束 | FAIL | 否 |
| 无 FAIL 且任一 case 为 WARN | WARN | 否 |
| 全部可执行 case 为 PASS | PASS | 是 |

## 8. CP4 输出设计

### 8.1 Markdown 报告

文件：

```text
operators/{operator_name}/docs/performance-constraint-report.md
```

建议格式：

```markdown
**状态**: ✅通过 / ⚠️告警 / ❌失败

**是否允许进入上库**: 是 / 否

**约束摘要**:
| 约束来源 | 指标 | 阈值 | 说明 |
|----------|------|------|------|

**Case 级判定**:
| Case | 状态 | 实际值 | 允许值 | 约束来源 | 结论 |
|------|------|--------|--------|----------|------|

**失败规则**:
- 无 / 逐条列出失败规则

**告警规则**:
- 无 / 逐条列出告警规则

**证据文件**:
- 列出读取的性能报告、baseline、profile 摘要等路径
```

### 8.2 JSON 结果

文件：

```text
operators/{operator_name}/docs/performance-constraint-result.json
```

建议格式：

```json
{
  "status": "PASS",
  "allow_next_phase": true,
  "summary": {
    "total": 0,
    "pass": 0,
    "warn": 0,
    "fail": 0,
    "skip": 0
  },
  "cases": []
}
```

约束：

- `PASS` 时 `allow_next_phase = true`
- `WARN` 时 `allow_next_phase = false`
- `FAIL` 时 `allow_next_phase = false`

## 9. 计划修改文件

### 9.1 新增文件

```text
plugins-official/ops-registry-invoke/agents/ascendc-ops-performance-harness.md
```

内容：

- agent frontmatter
- 输入优先级
- 判定规则
- 输出格式
- 日志摘要要求

### 9.2 修改 `AGENTS.md`

增加新 agent：

```yaml
agents:
  - ascendc-ops-performance-harness
```

目的：

- 让安装脚本自动安装 CP4 Harness 子 agent。

### 9.3 修改 `workflow/SKILL.md`

修改点：

- 总流程图中 CP4 从用户确认点改成自动门禁。
- 3.1 改名为“性能结果采集与分析”。
- 增加 `CP4 性能约束 Harness` 小节。
- 阶段四进入条件增加：如执行性能验收，则 CP4 必须通过。

### 9.4 修改 `workflow/resources/task-prompts.md`

修改点：

- 调整 3.1 task prompt，明确不做最终性能达标判定。
- 新增 CP4 Harness task prompt。
- 明确 CP4 输入、输出、报告格式和验收标准。

### 9.5 修改 `workflow/resources/data-flow.md`

修改点：

- 增加 CP4 数据流。
- 增加输出文件：
  - `performance-constraint-report.md`
  - `performance-constraint-result.json`
- 可选增加目录：
  - `perf/perf_constraints.json`
  - `perf/perf_baseline.json`

### 9.6 修改 `workflow/resources/error-handling.md`

修改点：

- 增加 CP4 常见失败类型：
  - 性能约束缺失
  - baseline 回归超阈值
  - 理论模型误差过大
  - 强制 profile 约束失败
- 明确失败后回退策略：
  - 补充约束后重跑 CP4
  - 优化实现后重跑 3.1 和 CP4

### 9.7 修改 `workflow/resources/development-log-template.md`

修改点：

- 第三阶段拆成：
  - `3.1 性能结果采集与分析`
  - `CP4 性能约束 Harness`

### 9.8 修改 `quickstart.md`

修改点：

- 更新 agent 列表。
- 更新核心工作流说明。
- 标注 CP4 是性能约束 Harness 门禁。

## 10. 兼容性设计

### 10.1 不执行性能验收

如果用户在 CP3 选择跳过性能验收：

- 不执行 3.1。
- 不执行 CP4。
- 可以进入阶段四。

### 10.2 执行性能验收

如果用户在 CP3 选择执行性能验收：

- 必须执行 3.1。
- 必须执行 CP4。
- CP4 通过后才能进入阶段四。

### 10.3 没有 baseline

如果没有 `perf_baseline.json`：

- 优先使用需求或 TEST 中的硬性指标。
- 如果仍无可执行阈值，CP4 失败。

### 10.4 没有 profile

如果 profile 不是强制要求：

- 可以只基于耗时/吞吐/baseline 判定。
- 报告中记录 profile 证据缺口。

如果 profile 是强制要求：

- profile 缺失时 CP4 失败。

## 11. 实施步骤

1. 新增 `ascendc-ops-performance-harness.md`。
2. 在 `AGENTS.md` 注册新 agent。
3. 修改 `workflow/SKILL.md` 的流程图和阶段三说明。
4. 修改 `task-prompts.md`，拆分 3.1 与 CP4。
5. 修改 `data-flow.md`，补充 CP4 输入输出。
6. 修改 `error-handling.md`，补充 CP4 失败处理。
7. 修改 `development-log-template.md`，补充 CP4 进度项。
8. 修改 `quickstart.md`，更新用户可见说明。
9. 执行一致性检查。

## 12. 验收标准

1. 文档中不再把 CP4 描述为“用户确认是否进入上库”。
2. CP4 被明确描述为性能约束 Harness 自动门禁。
3. `AGENTS.md` 中包含 `ascendc-ops-performance-harness`。
4. `task-prompts.md` 中有 CP4 Harness 的完整调用参数。
5. `workflow/SKILL.md` 明确 CP4 通过后才允许进入阶段四。
6. CP4 输出文件路径在 `data-flow.md` 中有记录。
7. `WARN` 和 `FAIL` 都不会自动进入上库。
8. `bash -n init.sh` 通过。
9. 搜索旧语义无残留：

```bash
rg "CP4.*用户确认进入上库|性能验收后确认进入上库|性能达标验收" \
  plugins-official/ops-registry-invoke \
  --glob '!CP4_PERFORMANCE_HARNESS_PLAN.md'
```

## 13. 待确认问题

1. `WARN` 是否允许用户手动确认后进入上库，还是必须视为阻断。
2. `perf_constraints.json` 和 `perf_baseline.json` 是否作为标准目录结构强制要求。
3. CP4 是否需要支持 baseline 更新建议，但不执行更新。
4. CP4 对小 shape 的 launch 固定开销是否需要默认更宽 tolerance。
5. 是否要把 RegBase/arch35 的性能模型字段作为首版内置要求，还是只预留扩展。
