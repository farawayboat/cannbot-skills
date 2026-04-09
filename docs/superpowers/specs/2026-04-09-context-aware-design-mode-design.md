# Context-Aware Design Mode

## 概述

为适配不同上下文长度的模型（如 200k vs 1M），在算子开发流程的设计阶段引入上下文策略选择。当模型上下文 <= 200k 时，设计阶段委托给独立的 designer Agent 完成，避免主上下文在实施阶段前耗尽。

## 问题背景

从实际会话数据观察，设计阶段（D1-D2.6 / Step 1-2.1.6）在主上下文中消耗 ~80-142k tokens，主要来源：
- 知识检索结果读回（~7k tokens 直接进入主上下文）
- design.md 内联编写（300-500 行在主上下文中生成）
- Cross Review 修复循环（多轮 Edit 失败/重试累积大量 tool output）
- 设计确认模板输出（强制完整输出）

对于 1M 上下文模型（14%），空间充裕。对于 200k 模型（~70%），后续实施+调试阶段几乎没有空间。

## 设计决策

### 配置方式

**config.yaml 新增字段：**
```yaml
context_length: 1000000  # 默认 1M，单位 token
```

**会话覆盖：** 用户在会话中声明（如"我用 200k 模型"、"context 200k"）时，覆盖 config.yaml 的值。

### 模式判定

- `context_length > 200000` → `design_mode = "inline"`（现有行为不变）
- `context_length <= 200000` → `design_mode = "delegated"`（委托设计 Agent）

### 环境展示

在现有环境预检（env_check.py）之后，追加上下文策略展示：
```
上下文策略: delegated（200k, <= 200k 阈值）
  设计阶段将委托给 designer Agent 以节省主上下文
```
或
```
上下文策略: inline（1000k, > 200k 阈值）
  设计阶段由 MasterAgent 内联执行
```

## 功能范围

仅覆盖设计阶段（spec 之后、实施计划之前），不涉及实施/调试阶段的上下文优化。

## 架构设计

### delegated 模式完整流程

```
MasterAgent（主上下文）
  1. 信息收集 & 用户交互（平台、公式、参数等）
  2. 内联生成 spec.json + gate check（轻量，~5k tokens）
  3. 展示 spec 概要给用户确认
  4. 并行 dispatch 知识搜集子 Agent（基于 spec 构造 query）
     - M 个参考算子 gatherer（Sonnet）
     - 结构规范 gatherer（Sonnet）
     - Tiling 策略 gatherer（Sonnet）
     - 搜集结果写入 output/{op_name}/knowledge/
  5. dispatch designer Agent，传入文件路径 + 参数
  6. 接收 designer 返回的摘要（状态 + 设计概要 + 文件路径）
  7. 展示设计摘要给用户确认
  8. 用户确认后继续实施阶段
```

**对比 inline 模式的上下文节省：**
- 知识搜集结果不进主上下文（只有 dispatch 指令 ~0.5k x M+2）
- design.md 编写全过程不进主上下文（现在 ~30-50k）
- cross-review 修复循环不进主上下文（现在 ~20-40k）
- 主上下文新增：spec（~5k）+ dispatch 指令（~2k）+ 摘要返回（~3k）≈ **10k**

### inline 模式

现有行为完全不变。MasterAgent 内联执行设计阶段的所有步骤。

## 新增 Agent：ascendc-fusion-ops-designer

### 基本信息

- 名称：`ascendc-fusion-ops-designer`
- 模型：Opus（不指定 model 参数，默认继承）
- 文件位置：`agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md`

### 职责边界

- **做**：读知识文件、写 design.md、跑 gate check、dispatch cross-reviewer、修复 issues、返回摘要
- **不做**：不生成 spec（MasterAgent 已完成）、不生成 implementation_plan（MasterAgent 后续做）、不写代码、不做精度测试

### Agent Prompt 结构（遵循标准 S1-S8 骨架）

| Section | 内容要点 |
|---------|---------|
| S1. 角色与边界 | 角色：算子设计专家。调用上下文：`design_mode == "delegated"` 时由 MasterAgent dispatch。输入参数表（op_name, spec_path, knowledge_paths, platform, kernel_mode, invoke_mode, design_guidelines_path）。 |
| S2. 行为准则 | 复用共享 boilerplate（输出风格、如实汇报、结构化证据要求、错误处理、代码约束、模型校准） |
| S3. 通用纪律 | 复用共享 boilerplate（HARD-GATE 4 项、Red Flags → STOP 表、思维拦截表、op_issues.json 协议） |
| S4. 输入与资源协议 | Path-Only 原则 + 标准启动步骤；Agent 补充：1) Read spec.json，2) Read 知识文件（路径由 dispatch 传入），3) Read design-guidelines.md，4) Read 参考算子 gatherer 摘要文件，5) 如存在 user_design_prefs.md 则 Read。PLATFORM_DIR 映射表 + 项目路径常量表。 |
| S5. 核心工作流程 | Step 1-7 详细流程；cross-reviewer dispatch 协议；修复循环规则（最多 3 轮）；gate check 命令模板 |
| S6. 输出规范 | 返回格式模板（plain text） |
| S7. Agent 特有纪律 | HARD-GATE：设计必须有知识出处标注、不得凭预训练知识断言 API 存在性；Red Flags → STOP 表；思维拦截表（agent-specific） |
| S8. 条件模块加载 | 根据 kernel_mode 加载对应平台的设计参考模块 |

### S5 核心工作流程

```
Step 1: Read spec.json → 提取基本信息（op_name, category, platform, kernel_mode, inputs/outputs/attrs）
Step 2: Read 知识文件（dispatch 传入的路径列表）
Step 3: Read design-guidelines.md
Step 4: 写 design.md（遵循 guidelines 的章节结构，所有章节必填）
Step 5: gate check
        python scripts/fusion_ops/gate/check.py --gate post_design --op {op_name}
        FAIL → 按 SUGGESTED ACTION 修复，重跑（最多 2 次）
Step 6: dispatch cross-reviewer
        Agent(subagent_type="ascendc-fusion-ops-cross-reviewer",
              prompt="review_mode=design_review, op_name={op_name}, ...")
        Read output/{op_name}/cross_review_design.json
        ISSUES_FOUND → 修复 design.md → 重新 dispatch cross-reviewer（最多 3 轮）
Step 7: 构造摘要 → 返回
```

### S6 返回格式

```
verdict: PASS
cross_review_rounds: {N}
design_summary:
  算子: {op_name} ({class_name})
  平台: {platform} / {kernel_mode}
  模式: {invoke_mode}
  计算流程:
    1. {step_description} [{API_name}]
    2. ...
  Buffer: 总量 {X}KB / UB {Y}KB ({Z}%)
  Tiling: {策略} / blockDim={N}
  关键同步: {要点列表}
  Dtype 分发: {映射表}
  Smoke Test: {N} 个用例
artifacts:
  - output/{op_name}/design.md
  - output/{op_name}/cross_review_design.json
```

### dispatch 模板（MasterAgent 使用）

```
Agent(subagent_type="ascendc-fusion-ops-designer", prompt="""
op_name: {op_name}
spec_path: output/{op_name}/spec.json
knowledge_paths:
  - output/{op_name}/knowledge/master_step2_1.md
  - output/{op_name}/knowledge/gatherer_ref_{ref_op}.md  (per reference op)
  - output/{op_name}/knowledge/gatherer_structure.md
  - output/{op_name}/knowledge/gatherer_tiling.md
platform: {PLATFORM}
kernel_mode: {kernel_mode}
invoke_mode: {invoke_mode}
design_guidelines_path: teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
user_design_prefs_path: output/{op_name}/user_design_prefs.md  (if exists)
""")
```

## 修改清单

### 新增文件

| 文件 | 说明 |
|------|------|
| `agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md` | Designer Agent prompt |

### 修改文件

| 文件 | 修改内容 |
|------|---------|
| `teams/ascendc-fusion-ops-team/CLAUDE.md` | 环境检测追加上下文策略（第 5 步）；Agent 角色表新增 designer 行；调度行为准则追加 design_mode 确认 |
| `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md` | D2 前插入上下文策略判定 + D2-delegated 分支 |
| `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` | Step 2.1 前插入上下文策略判定 + Step 2.1-delegated 分支 |
| `config.yaml` | 新增 `context_length: 1000000` 字段 |

### 不修改

- 现有 Agent prompt 文件 — 不改动
- inline 模式流程 — 完全不变
- 实施/调试阶段 — 不在本次范围
