# Workflow 职责重构 + 并行化设计

## 目标

重构 fusion-ops-team 的新建算子工作流（new_operator.md），将决策层工作从子 agent 收回主 agent，并对资料搜集进行并行化。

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
| Step 2.5 实施计划 + implementation_plan.md | dispatch plan_writer | 主 agent 直接做 | 基于自己写的设计，更连贯 |

### 子 agent 执行（不变）

| 角色 | 职责 |
|------|------|
| implementer | 按 task 写代码（per-task dispatch，串行） |
| compile_debugger | 编译错误修复 |
| precision_debugger | 精度问题定位修复 |
| cross_reviewer | 设计/代码交叉审查 |
| spec_reviewer | 规格合规审查 |
| validator | 静态检查 |

### 子 agent 新增角色：参考算子源码阅读（并行）

读参考算子源码文件量大（10-20 个文件），需要提取关键代码摘要。dispatch 子 agent 做，多个参考算子并行。

## 并行化设计

### Step 2.1 设计前置 — 资料搜集

```
主 agent 自己 Read（直接读，不 dispatch）:
  - Read 算法卡片: docs/knowledge/operator_cards/algorithms/{name}.md
  - Read 模板卡片: docs/knowledge/operator_cards/templates/{name}.md
  - Read 平台知识: docs/knowledge/950/regbase/*.md 或 910b/*.md

并行 dispatch 子 agent（一条消息多个 Agent 调用）:
  - 子 agent A → 读 reference_operators[0] 源码 → 返回: tiling 模式, kernel 结构, 关键代码片段
  - 子 agent B → 读 reference_operators[1] 源码 → 返回: 同上
  - (如有更多参考算子，继续并行)

全部返回 → 主 agent 结合卡片 + 源码摘要 → 写 design.md
```

**资料搜集子 agent 的 dispatch 模板**需要明确：
- 去哪里找算子源码（`{workspace_root}/{repo}/{category}/{op_name}/`）
- 返回什么格式（tiling 策略摘要、kernel 计算流程、关键 API 列表、文件结构）
- 返回长度限制（关键代码片段不超过 200 行，避免污染主 agent context）

### Step 3 审查 — 并行审查

```
Phase 2 代码编译通过后，并行 dispatch:
  - 子 agent A → cross_reviewer（设计一致性审查）
  - 子 agent B → spec_reviewer（规格合规审查）
  - 子 agent C → validator（静态检查）

全部返回 → 主 agent 汇总 → 有问题则 dispatch implementer 修复
```

原来是串行执行 cross_reviewer → spec_reviewer → validator，改为并行后可节省 2/3 审查时间。

## 文件改动清单

### 需要修改的文件

| 文件 | 改什么 |
|------|--------|
| `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` | 重写 Step 1（主 agent 直接做需求分析）、Step 2.1（主 agent 设计 + 并行资料搜集）、Step 2.5（主 agent 写计划）、Step 3 审查（并行） |
| `teams/ascendc-fusion-ops-team/references/dispatch-templates.md` | 删除 requirements_analyst / designer / plan_writer 的 dispatch 模板；新增"参考算子源码阅读"子 agent 的 dispatch 模板；合并审查模板为并行版 |
| `teams/ascendc-fusion-ops-team/CLAUDE.md` | Agent 角色表更新：requirements_analyst / designer / plan_writer 标记为"主 agent 内置能力"而非独立子 agent；保留其 prompt 文件路径作为执行规则参考 |

### 需要删除的文件

| 文件 | 理由 |
|------|------|
| `agents/fusion-ops/designer.md` | 不再 dispatch，设计规则直接写入 new_operator.md Step 2.1 |
| `agents/fusion-ops/requirements-analyst.md` | 不再 dispatch，spec 字段定义和需求收集规则写入 new_operator.md Step 1 |
| `agents/fusion-ops/plan-writer.md` | 不再 dispatch，计划拆分规则写入 new_operator.md Step 2.5 |

### 不改的文件

| 文件 | 理由 |
|------|------|
| `agents/fusion-ops/implementer/*` | 不变，仍作为子 agent dispatch |
| `agents/fusion-ops/compile-debugger.md` | 不变 |
| `agents/fusion-ops/precision-debugger.md` | 不变 |
| `agents/fusion-ops/cross-reviewer.md` | 不变，但改为并行 dispatch |
| `agents/fusion-ops/spec-reviewer.md` | 不变，但改为并行 dispatch |
| `agents/fusion-ops/validator.md` | 不变，但改为并行 dispatch |
| `scripts/fusion_ops/gate/*` | 不变 |

## 新增的 dispatch 模板

### 参考算子源码阅读模板

```
Task: 阅读参考算子 {ref_op} 的源码，提取关键设计摘要。

源码路径: {workspace_root}/{repo}/{category}/{ref_op}/

要求返回（总计不超过 200 行）:
1. 文件结构（列出所有文件及其职责）
2. TilingData 关键字段（完整结构体定义或关键字段摘要）
3. Tiling 策略（UB 预算计算、核间分配、full-load/loop 判断逻辑）
4. Kernel 计算流程（关键 API 调用序列）
5. 特殊处理（数值稳定性、对齐、padding 等）

只读代码，不做修改。
```

## 流程变更对比

### 原流程
```
Step 1.1: 主 agent 收集需求
Step 1.2: dispatch requirements_analyst(Mode A) → questions.json
Step 1.3: 主 agent 展示问题给用户
Step 1.4: dispatch requirements_analyst(Mode B) → spec.json
Step 2.1: dispatch designer → design.md
Step 2.5: dispatch plan_writer → implementation_plan.md
Step 3.x: 串行 dispatch cross_reviewer → spec_reviewer → validator
```

### 新流程
```
Step 1: 主 agent 直接与用户对话 → spec.json（快速通道或逐步收集）
Step 2.1: 
  主 agent Read 卡片 + 知识文件
  并行 dispatch 子 agent 读参考算子源码（N 个并行）
  主 agent 汇总 → design.md
Step 2.5: 主 agent 直接写 → implementation_plan.md
Step 3.x: 并行 dispatch cross_reviewer + spec_reviewer + validator
```

减少了 4 次串行 dispatch（requirements_analyst ×2, designer, plan_writer），增加了并行资料搜集。整体流程更快、上下文更连贯。
