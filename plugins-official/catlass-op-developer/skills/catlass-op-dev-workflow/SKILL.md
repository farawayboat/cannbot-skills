---
name: catlass-op-dev-workflow
description: "Catlass 算子端到端开发工作流。同时支持直调模式（ops-direct-invoke Step 1-7）和注册调用模式（ops-registry-invoke 四阶段流程），仅追加 catlass kernel 代码生成的增量约束。"
---

# Catlass Operator Development Workflow

> 本工作流是 catlass 算子的**多模式开发约束层**。本文档只描述 catlass kernel 代码生成的**模式无关增量约束**。

## Catlass 唯一差异

op_kernel 内部用 catlass 模板拼装计算 pipeline。其余工程职责（起骨架、目录、OpDef、Tiling 注册、CMake、构建、UT/ST、上库）全部交由所选模式的工作流（ops-direct-invoke 或 ops-registry-invoke）。

## 通用约束

| # | 约束 |
|---|------|
| G1 | `operator_name` 含 `catlass` 子串（snake_case） |
| G2 | 工作区根 `./catlass/` 存在（含 `include/`、`examples/`） |
| G3 | catlass 编译选项由工程模板注入到 op_kernel 编译命令行 |

---

## 模式一：直调模式（ops-direct-invoke）

> 对应 `catlass-op-developer` AGENTS.md 中的 Step 1-7 工作流。

| Step | catlass 增量 |
|------|-------------|
| Step 1 环境检查 | 校验 G1（命名）、G2（catlass 源码就绪） |
| Step 2 设计 | architect 加载 `catlass-op-design` 完成组件选型，嵌入 DESIGN.md |
| Step 2.5 设计串讲 | 追加 catlass 选型可实现性审查 |
| Step 3 开发 | developer 加载 `catlass-op-develop` 生成 op_kernel 内 catlass 拼装代码 |
| Step 4 审查 | reviewer 追加 C1–C11 检视项 |
| Step 6 性能验收 | developer 加载 `catlass-op-perf-tune` 调参 |

---

## 模式二：注册调用模式（ops-registry-invoke）

> 复用于算子仓场景。catlass 增量约束层叠在 `ops-registry-invoke-workflow` 四阶段之上。

收到 catlass 算子需求时，**MUST** 同时加载：
1. `catlass-op-dev-workflow`（catlass 增量约束）
2. `ops-registry-invoke-workflow`（工程流程）

### 阶段增量

| 阶段 | catlass 增量 |
|------|-------------|
| 1.1 开发准备 | 校验 G1、G2 |
| 1.3 方案设计 | architect 加载 `catlass-op-design` 完成组件选型，嵌入 DESIGN.md |
| 1.3R 方案评审 | 追加 catlass 设计章节完整性检查 |
| 1.4 测试设计 | tester 加载 `catlass-op-develop` 写入 TEST.md（catlass kernel 运行期 shape 约束） |
| 阶段二 A1-Main | developer 加载 `catlass-op-develop` 生成 op_kernel 内 catlass 拼装代码 |
| 3.1 性能验收 | developer 加载 `catlass-op-perf-tune` 调参 |
| 4.2 代码检视 | reviewer 追加 C1–C11 检视项 |

### Subagent 映射（注册调用模式）

| ops-registry-invoke | catlass-op-dev |
|------|---------|
| `ascendc-ops-architect` | `catlass-op-architect` |
| `ascendc-ops-developer` | `catlass-op-developer` |
| `ascendc-ops-reviewer` | `catlass-op-reviewer` |
| `ascendc-ops-tester` | `catlass-op-tester` |

## Subagent 映射总表

| 角色 | 负责 | 适用模式 |
|------|------|---------|
| `catlass-op-architect` | 需求分析 → 组件选型 → 输出 DESIGN.md 中 catlass 章节 | 两种模式 |
| `catlass-op-developer` | 代码实现 + 性能调优 | 两种模式 |
| `catlass-op-reviewer` | 代码检视（catlass 专属检视项 C1–C11） | 两种模式 |
| `catlass-op-tester` | 测试设计（catlass shape 约束 + 分支覆盖） | 注册调用模式 |
