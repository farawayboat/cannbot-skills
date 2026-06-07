# CANNBot 动态 Workflow 使用说明

`cannbot-ops-direct-invoke.js` 把 CLAUDE.md / AGENTS.md 里散文式的 **Step 1-7 算子开发编排**，改写成 Claude Code 新出的**动态 Workflow（JS 脚本编排）**：一次调用即可确定性地跑完「环境检查 → 设计 → 串讲 → 开发 → 审查 → 修复循环 → 性能验收 → 汇报」，门禁、循环、回退全部由脚本控制，无需人工逐步驱动。

> 与现有手动 Step 1-7 流程**共存**。需要细粒度人工介入/仲裁时仍可走 CLAUDE.md 的手动流程；想一键自动跑完时用本 Workflow。

---

## 前置条件

| 条件 | 说明 |
|------|------|
| 三个 Subagent 已注册 | `.claude/agents/` 下有 `ascendc-kernel-architect` / `ascendc-kernel-developer` / `ascendc-kernel-reviewer`（init.sh 安装后即有）。脚本通过 `agentType` 直接调用它们。 |
| Skills 已安装 | 各 Subagent 依赖 `ascendc-tiling-design`、`ascendc-direct-invoke-template`、`ops-profiling` 等 skill（随 CANNBot 一并安装）。 |
| NPU + CANN 环境 | 环境检查阶段会实跑 `verify_environment.sh` 与 NPU 检查；不通过则工作流在第 1 阶段即终止。 |
| 工作目录 | 在项目根（含 `operators/`、`asc-devkit` 软链、`ops-direct-invoke/`）发起调用。脚本内相对路径以项目根为基准。 |
| 显式 opt-in | Workflow 工具需用户显式授权多 Agent 编排（详见下方调用方式）。 |

---

## 参数（args）

```jsonc
{
  "operator_name": "abs_custom",          // 必填：算子名（= operators/<name>/ 目录名）
  "requirement":   "支持 float16，shape [1,128]/[4,2048]/[32,4096]", // 建议：算子需求描述
  "workflows_dir": "ops-direct-invoke/workflows", // 可选：覆盖工作流资源目录（脚本/模板/指南）
  "operators_dir": "operators"            // 可选：覆盖算子输出根目录
}
```

- 缺 `operator_name` → 工作流直接报错返回 `{status:'bad_args'}`。
- `requirement` 缺省时，设计阶段会按算子名 + 既有设计/环境推断。
- `workflows_dir` / `operators_dir` 仅在该插件被安装到非默认位置时才需要传。

---

## 调用方式

### 方式 A：按脚本路径调用（推荐，始终可用）

让 CANNBot / 你直接用 Workflow 工具按路径执行：

```
Workflow({
  scriptPath: "ops-direct-invoke/workflows/cannbot-ops-direct-invoke.js",
  args: { operator_name: "abs_custom", requirement: "支持 float16，shape [1,128]/[4,2048]/[32,4096]" }
})
```

自然语言触发示例（CANNBot 会据此发起上面的调用）：

> 用 Workflow 跑一遍 abs_custom 算子开发，支持 float16，shape [1,128]/[4,2048]/[32,4096]

### 方式 B：按名字调用（需先接入发现路径）

Claude Code 从 `.claude/workflows/` 发现「命名工作流」。本工程的 `.claude/workflows` 软链当前指向 `/tmp/cannbot-skills/.../workflows`（**空目录**），所以按名字发现暂不可用。把脚本接入该目录后即可：

```bash
# 二选一：软链（推荐，源在插件内、改动自动同步）
ln -sfn "$(realpath ops-direct-invoke/workflows/cannbot-ops-direct-invoke.js)" \
        .claude/workflows/cannbot-ops-direct-invoke.js
```

接入后即可：`Workflow({ name: "cannbot-ops-direct-invoke", args: {...} })`。

> 本次适配范围为「脚本 + 文档指引」，未自动改动 `.claude/workflows` 发现路径；是否接入由你决定。

---

## 阶段 ↔ Step 1-7 对照

| Workflow phase | 对应 CLAUDE.md | 角色（agentType） | 门禁 / 控制（schema 结构化判据） |
|----------------|----------------|-------------------|----------------------------------|
| 环境检查 | Step 1 | 中立 agent（跑脚本 + 读 environment.json） | `allPassed=false` → 终止；`npuAvailable=false` → 暂停上报 |
| 架构设计 | Step 2 | architect | `designExists && planExists`；否则提醒拆双文件重试（≤2 次） |
| 设计串讲 | Step 2.5 | developer → architect →（分歧时）中立仲裁 | 无阻塞/讨论 → 跳过回应；有遗留分歧 → 仲裁写入 WALKTHROUGH.md。严格 1 轮 |
| 算子开发 | Step 3 | developer | `hasDesignIssue` → 回退重设计（≤2 次）；无代码产出 → 终止 |
| 代码审查 | Step 4 | reviewer | 解析 `verdict` / `totalScore` |
| 修复循环 | Step 5 | developer + reviewer | 仅 `FAIL` 触发；`while FAIL && round<3`；3 轮仍 FAIL → 暂停上报 |
| 性能验收 | Step 6 | developer | 校验 `perfDataArchived` |
| 完成汇报 | Step 7 | （JS 拼装，无额外 agent） | 返回判定 / 总分 / 代码路径 / 性能概要 / 关键问题 |

---

## 设计要点（相对旧草稿的现代化）

- **复用真实 Subagent**：`agent(task, { agentType: 'ascendc-kernel-architect', ... })` 直接调用已注册角色，自带各自 skills；不再把角色定义粘进 prompt（忠实于 CLAUDE.md「禁止改写 prompt/角色」约束）。
- **schema 结构化门禁**：每个 worker「干完活直接返回结构化结果」（如 reviewer 返回 `{verdict,totalScore,...}`），脚本据此判分支；不再起额外 reader agent、不再从自由文本抠 JSON。
- **TASK prompt 取自 `task-prompts.md` 原文**：仅在运行时替换 `{operator_name}` / `{用户需求}` 占位符，并把文内 `workflows/` 路径改写到本工程实际位置；无内容漂移。
- **可重入**：不使用 `Date.now()/Math.random()`，轮次用循环下标，支持 `Workflow({ resumeFromRunId })` 续跑。

## 返回值

工作流结束返回（并打印）一个结构化对象：

```jsonc
{
  "operator": "abs_custom",
  "status": "completed | review_not_passed | env_failed | npu_unavailable | design_failed | dev_failed | ...",
  "verdict": "PASS | PASS WITH NOTES | FAIL",
  "totalScore": 86,
  "codePath": "operators/abs_custom/",
  "walkthrough": { "blockers": 0, "discussions": 1, "suggestions": 2, "resolved": true },
  "perf": { "archived": true, "taskDuration": "...", "dominantPipeline": "...", "meetsTarget": true },
  "keyIssues": []
}
```

中间产物仍落盘在 `operators/<operator_name>/docs/`（`DESIGN.md` / `PLAN.md` / `WALKTHROUGH.md` / `REVIEW.md` / `perf/`），与手动流程一致。
