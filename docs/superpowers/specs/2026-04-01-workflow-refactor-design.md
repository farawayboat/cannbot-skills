# Workflow 职责重构 + 并行化设计

## 目标

重构 fusion-ops-team 的新建算子工作流，将决策层工作从子 agent 收回主 agent，并对资料搜集进行并行化。

## 核心原则

- **决策层主 agent 干，执行层子 agent 干**
- **卡片和知识文件主 agent 直接 Read，只有读参考算子源码才 dispatch 子 agent**
- **可并行的子 agent 用一条消息并行 dispatch**

## 职责划分变更

### 主 agent 直接执行（原来 dispatch 子 agent）

| 步骤 | 原来 | 改为 | 理由 |
|------|------|------|------|
| Step 1 需求分析 + spec.json | dispatch requirements_analyst | 主 agent 直接做 | 需要用户对话上下文 |
| Step 2.1 设计 + design.md | dispatch designer | 主 agent 直接做 | 需要用户偏好和全局理解 |
| Step 2.5 实施计划 | dispatch plan_writer | 主 agent 直接做 | 基于自己写的设计，更连贯 |

### 子 agent 执行（不变）

| 角色 | 职责 |
|------|------|
| implementer | 按 task 写代码 |
| compile_debugger | 编译错误修复 |
| precision_debugger | 精度问题定位修复 |
| cross_reviewer | 设计/代码交叉审查 |
| spec_reviewer | 规格合规审查 |
| validator | 静态检查 |
| tester | 测试执行 |
| architect | 系统变更审查 |

### 子 agent 新角色：参考算子源码阅读（并行）

读参考算子源码文件量大，需要提取关键代码摘要。dispatch 子 agent 做，多个参考算子并行。

## 并行化设计

### Step 2.1 设计前置 — 资料搜集

```
主 agent 自己 Read（直接读，不 dispatch）:
  - 算法卡片: docs/knowledge/operator_cards/algorithms/{name}.md
  - 模板卡片: docs/knowledge/operator_cards/templates/{name}.md
  - 平台知识文件

并行 dispatch 子 agent:
  - 子 agent A → 读 reference_operators[0] 源码 → 返回关键代码摘要
  - 子 agent B → 读 reference_operators[1] 源码 → 返回关键代码摘要

全部返回 → 主 agent 汇总 → 写 design.md
```

### Step 3 审查 — 并行审查

```
代码编译通过后, 并行 dispatch:
  - 子 agent A → cross_reviewer
  - 子 agent B → spec_reviewer
  - 子 agent C → validator

全部返回 → 主 agent 汇总
  优先级: spec_reviewer critical > cross_reviewer error > validator warning
  有问题 → dispatch implementer 修复
```

## Agent Prompt 文件处理

### 问题

`designer.md`（32KB）、`requirements-analyst.md`（20KB）、`plan-writer.md`（15KB）包含大量领域规则。不能直接删除也不能全部内联到 workflow。

### 方案

**移动为执行指南**：从 `agents/fusion-ops/` 移到 `teams/ascendc-fusion-ops-team/references/guidelines/`，不再作为 agent prompt dispatch，而是主 agent 执行对应步骤时 Read 的参考指南。

```
agents/fusion-ops/
  ├── designer.md              → 删除
  ├── requirements-analyst.md  → 删除
  └── plan-writer.md           → 删除

teams/ascendc-fusion-ops-team/references/guidelines/
  ├── spec-guidelines.md       ← 从 requirements-analyst.md 提取 spec 字段定义和验证规则
  ├── design-guidelines.md     ← 从 designer.md 提取设计方法论和规则
  └── planning-guidelines.md   ← 从 plan-writer.md 提取计划拆分规则
```

workflow 中引用方式变为：
```
Step 1: 主 agent Read("teams/.../references/guidelines/spec-guidelines.md") → 按规则生成 spec.json
Step 2.1: 主 agent Read("teams/.../references/guidelines/design-guidelines.md") → 按规则写 design.md
Step 2.5: 主 agent Read("teams/.../references/guidelines/planning-guidelines.md") → 按规则写计划
```

## 完整文件改动清单

### 需要修改的文件

| 文件 | 改什么 |
|------|--------|
| `references/workflows/new_operator.md` | 重写 Step 1/2.1/2.5 为主 agent 执行 + Read guidelines；设计前置改为并行资料搜集；审查改为并行 |
| `references/workflows/modify_operator.md` | 同步改造：Mode 5 的需求分析和设计也改为主 agent 执行 |
| `references/dispatch-templates.md` | 删除 requirements_analyst/designer/plan_writer 的 dispatch 模板；新增"参考算子源码阅读"模板；审查模板标注可并行 |
| `CLAUDE.md` | Agent 角色表删除 requirements_analyst/designer/plan_writer 行；删除"MasterAgent 禁止直接生成产物"规则；新增参考算子源码阅读角色 |
| `agent.md` | 同步 CLAUDE.md 变更 |
| `ARCHITECTURE.md` | 更新 agent 表、mermaid 流程图、产物表 |
| `README.md` | 更新 agent 表和流程描述 |
| `agents/fusion-ops/cross-reviewer.md` | 删除对 plan_writer 的引用 |
| `agents/fusion-ops/implementer/main.md` | "回退 designer"改为"回退主 agent 重新设计" |
| `agents/fusion-ops/precision-debugger.md` | 升级目标从 "designer/requirements_analyst" 改为"主 agent" |
| `agents/fusion-ops/compile-debugger.md` | "重新运行 designer"改为"主 agent 重新设计" |
| `scripts/fusion_ops/knowledge_match.py` | 删除 designer/requirements_analyst 的 agent 映射 |
| `scripts/fusion_ops/gate/check.py` | SUGGESTED ACTION 消息从"re-dispatch X"改为"主 agent 重新执行 Step X" |
| `scripts/fusion_ops/generate/pipeline.py` | 删除对 agent prompt 文件的 Read() 调用 |
| `scripts/fusion_ops/generate/expected_inputs.py` | 删除对 agent prompt 文件的 ExpectedInput 条目 |
| `scripts/fusion_ops/experiment/optimizer.py` | 更新 prompt 文件路径引用 |
| `docs/knowledge/*.md` | `@agents:` 标签中 designer/req_analyst/plan_writer 改为 master_agent |

### 需要移动/新建的文件

| 操作 | 路径 |
|------|------|
| 新建 | `references/guidelines/spec-guidelines.md`（从 requirements-analyst.md 提取） |
| 新建 | `references/guidelines/design-guidelines.md`（从 designer.md 提取） |
| 新建 | `references/guidelines/planning-guidelines.md`（从 plan-writer.md 提取） |

### 需要删除的文件

| 文件 | 理由 |
|------|------|
| `agents/fusion-ops/designer.md` | 不再 dispatch，规则移至 guidelines |
| `agents/fusion-ops/requirements-analyst.md` | 不再 dispatch，规则移至 guidelines |
| `agents/fusion-ops/plan-writer.md` | 不再 dispatch，规则移至 guidelines |

### 不改的文件

| 文件 | 理由 |
|------|------|
| `agents/fusion-ops/implementer/*` | 仍作为子 agent dispatch |
| `agents/fusion-ops/compile-debugger.md` | 仍作为子 agent dispatch（内容需改，已列在修改列表） |
| `agents/fusion-ops/precision-debugger.md` | 同上 |
| `agents/fusion-ops/cross-reviewer.md` | 同上 |
| `agents/fusion-ops/spec-reviewer.md` | 不变 |
| `agents/fusion-ops/validator.md` | 不变 |
| `agents/fusion-ops/tester.md` | 不变 |
| `agents/fusion-ops/architect.md` | 不变 |
| `scripts/fusion_ops/gate/contracts.py` | 不变（校验字段名已更新） |
| `scripts/fusion_ops/gate/cross_stage.py` | 不变 |

## 新增的 dispatch 模板

### 参考算子源码阅读模板

```
Task: 阅读参考算子 {ref_op} 的源码，提取关键设计摘要。

源码路径: {workspace_root}/{repo}/{category}/{ref_op}/

要求返回（总计不超过 200 行）:
1. 文件结构（列出所有文件及其职责）
2. TilingData 关键字段
3. Tiling 策略（UB 预算、核间分配、full-load/loop 判断）
4. Kernel 计算流程（关键 API 调用序列）
5. 特殊处理（数值稳定性、对齐、padding）

只读代码，不做修改。
```

## 流程对比

### 原流程
```
Step 1.1: 主 agent 收集需求
Step 1.2: dispatch requirements_analyst(Mode A) → questions.json
Step 1.3: 主 agent 展示问题
Step 1.4: dispatch requirements_analyst(Mode B) → spec.json
Step 2.1: dispatch designer → design.md
Step 2.5: dispatch plan_writer → implementation_plan.md
Step 3.x: 串行 dispatch cross_reviewer → spec_reviewer → validator
```

### 新流程
```
Step 1: 主 agent Read spec-guidelines → 直接与用户对话 → spec.json
Step 2.1:
  主 agent Read 卡片 + 知识文件 + design-guidelines
  并行 dispatch 子 agent 读参考算子源码
  主 agent 汇总 → design.md
Step 2.5: 主 agent Read planning-guidelines → implementation_plan.md
Step 3.x: 并行 dispatch cross_reviewer + spec_reviewer + validator
```
