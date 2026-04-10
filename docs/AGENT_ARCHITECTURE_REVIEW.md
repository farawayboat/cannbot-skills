# Agent 编排模式分析 — PR #38 与业界实践对比

## 1. PR #38 架构概述

PR #38 引入了 12 个新 Skills，并通过 `ascendc-operator-dev` 实现**Skill 编排 Skill**的七阶段流水线：

```
project-init → design → testcase-gen → code-gen → compile-debug → doc-gen → precision-eval → performance-eval
```

**模式归类**：Composite Tool（复合工具）模式，即一个 Skill 内部按固定顺序调用多个子 Skill。

---

## 2. 业界最佳实践对比

### 2.1 主流 Agent 框架架构

| 模式 | 代表框架 | 编排方式 | 核心逻辑 |
|------|---------|---------|---------|
| **Agent Orchestrator** | CrewAI, AutoGen | Agent 调度 Agent | Orchestrator 决定做什么，Worker Agents 执行，Skills 提供原子能力 |
| **Graph Workflow** | LangGraph, StateGraph | 显式状态图 | 节点=Agent/Tool，边=转移条件，支持循环/分支/人工介入 |
| **Handoff / Delegation** | OpenAI Swarm, Google ADK | 控制权传递 | Agent 之间通过 handoff 移交上下文，而非内部调用 |
| **Composite Tool** | 部分 Plugin 系统 | Tool 内部编排 | 一个 Tool 按固定顺序调用多个子 Tool（即 PR #38 的做法） |

### 2.2 业界共识

| 原则 | 说明 |
|------|------|
| **关注点分离** | Skills 定义 *How*（怎么做），Agents 定义 *What & When*（做什么/何时做），Teams 定义 *Who*（谁负责） |
| **原子化 Skills** | Skill 应专注单一能力，不硬编码流程逻辑 |
| **Agent 负责编排** | 决策、分支、错误恢复、人工介入应由 Agent/Team 层处理 |
| **状态显式管理** | 跨阶段上下文应通过 Agent 状态或 Team 工作流传递，而非隐式依赖文件系统 |

---

## 3. Skills 编排 vs Agent/Team 编排

### 3.1 Skills 编排（PR #38 当前做法）

**优点**：
- 轻量直接，无需定义 Agent 角色和权限
- 链式调用简单，适合线性固定流程
- 降低使用门槛，用户只需调用一个 Skill

**缺点**：
- 违反 AGENTS.md 定义的架构分层（Skills 是能力层，Teams 才是应用层）
- 缺乏状态管理，跨阶段上下文依赖文件系统
- 分支/并行能力弱，无法做条件判断或人工门禁
- 错误恢复困难，失败后难以重试或回退
- 流程超过 5 阶段后 SKILL.md 臃肿，维护成本上升

### 3.2 Agent/Team 编排（业界推荐做法）

**优点**：
- 符合关注点分离原则，架构清晰
- 支持条件分支、并行执行、人工审批门禁
- 内置错误恢复、重试、上报机制
- 可观测性强，Trace 清晰展示决策过程
- Skills 可被多个 Team 复用

**缺点**：
- 配置相对复杂，需要定义 Agent 角色、权限、工作流
- 学习成本较高

---

## 4. 针对 CANNBot 的改进建议

### 4.1 短期（保留现状，补充说明）

1. 在 `ascendc-operator-dev/SKILL.md` 中明确标注：
   > "此为快捷流水线，适用于标准开发场景。复杂场景（需门禁/分支/人工介入）请使用 Teams 配置。"

2. 在 `docs/STANDARDS.md` 的 Skills 分类表中补充新增 Skills 的归类。

### 4.2 长期（升级为 Team 配置）

将 `ascendc-operator-dev` 的七阶段流水线升级为 `teams/ops-dev-pipeline/` 配置：

```yaml
Team: ops-dev-pipeline
  ├── Agent: Architect (Skills: design, npu-arch)
  ├── Agent: Developer (Skills: code-gen, compile-debug)
  ├── Agent: Reviewer (Skills: code-review, precision-eval)
  └── Workflow:
        ├── 门禁控制（设计评审通过后才进入开发）
        ├── 错误处理（编译失败自动重试，最多 3 次）
        └── 人工介入（精度不达标时暂停，等待用户确认）
```

### 4.3 架构对比图

```
当前 PR #38 架构：
┌─────────────────────────────────────────┐
│  ascendc-operator-dev (Skill)           │  ← 编排层与能力层耦合
│    ├── project-init (Skill)             │
│    ├── design (Skill)                   │
│    ├── code-gen (Skill)                 │
│    └── ...                              │
└─────────────────────────────────────────┘

业界推荐架构：
┌─────────────────────────────────────────┐
│  Team: ops-dev-pipeline                 │  ← 应用层（编排）
│    ├── Agent: Architect                 │  ← 角色层（决策）
│    │     └── Skills: design, npu-arch   │  ← 能力层（执行）
│    ├── Agent: Developer                 │
│    │     └── Skills: code-gen, compile  │
│    └── Agent: Reviewer                  │
│          └── Skills: code-review, eval  │
└─────────────────────────────────────────┘
```

---

## 5. 结论

| 维度 | PR #38 当前做法 | 业界推荐做法 |
|------|----------------|-------------|
| 架构分层 | Skills 层内部编排 | Team → Agent → Skill 三层分离 |
| 适用场景 | 线性固定流程 | 复杂流程、需决策/分支/门禁 |
| 可维护性 | 中等（流程变长后臃肿） | 高（关注点分离） |
| 可扩展性 | 低（硬编码流程） | 高（可组合不同 Agent/Skill） |
| 建议 | 短期可接受，长期应升级 | 作为目标架构 |
