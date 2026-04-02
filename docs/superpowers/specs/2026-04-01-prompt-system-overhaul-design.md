# Prompt System Overhaul Design Spec

## 概述

对 Ascend C 算子开发多智能体系统的 prompt 体系进行全面重构，对标 Claude Code 的 prompt 工程实践。解决三个核心问题：Agent 产出质量不稳定、33 个 prompt 文件维护成本高、行为塑造缺失导致常见错误模式。

## 设计原则

1. **行为塑造优先于领域知识** — prompt 先定义"怎么做事"，再定义"做什么"
2. **思维拦截 > 规则列表** — 直接干预 LLM 推理链路，而非列清单
3. **公共 Section 只写一次** — 消除跨 agent 的内容重复
4. **可测试的纪律体系** — HARD-GATE + Red Flags + Rationalizations 三位一体，所有 agent 统一覆盖
5. **模型差异化校准** — Opus 和 Sonnet 有不同的行为约束

## 不改变的部分

- Agent 角色划分（11 个 agent）
- 知识文件体系（docs/knowledge/）
- 工作流程文件（workflows/*.md）
- Guidelines 文件（spec-guidelines.md 等）
- 脚本（validate_op.py、precision_test.py、knowledge_match.py）
- Implementer 子模块（910b.md、950-regbase.md 等 pattern 文件）的领域内容

---

## 模块 1：标准 Agent Prompt 模板

### 问题

17 个 agent prompt 的 section 顺序、命名、粒度各不相同。architect 只有 98 行缺少纪律体系，tester 有 1168 行结构松散。改公共规则要手动改 17 个文件，容易遗漏不一致。

### 方案

定义 8-Section 标准骨架，所有 agent 必须遵循此结构和顺序。

#### 模板结构

```markdown
# {Agent 中文名}（{英文名}）

## S1. 角色与边界
- 一句话角色定义
- 职责边界（❌ 不做什么 — 3-5 条）
- 调用时机（谁在什么时候调你，输入什么产物）

## S2. 行为准则
Read("agents/ascendc-fusion-ops/_shared/behavior-and-discipline.md") 并严格遵循。

## S3. 输入与资源协议 + 知识检索协议
Read("agents/ascendc-fusion-ops/_shared/resource-and-knowledge.md") 并按其中步骤执行。
以下为本 Agent 特有的补充：
- 额外资源需求: {列出本 agent 额外需要读取的特有文件}
- 额外 Reactive 触发条件: {列出本 agent 独有的 Grep 触发场景}

## S4. 核心工作流程
{每个 Agent 独有的部分 — 步骤、检查项、决策树、阶段划分}
{这是 agent prompt 的"灵魂"，不公共化}

## S5. 输出规范
- 输出格式（JSON/Markdown 模板）
- 字段说明
- 返回示例

## S6. 纪律体系
通用纪律规则已在 S2 引用的 _shared/behavior-and-discipline.md 中。
以下为本 Agent **特有的**纪律规则：

### HARD-GATE（前置条件）
{本 agent 特有的不可违反前置条件}

### Red Flags → STOP
{本 agent 特有的停止条件}

### Common Rationalizations
| 你在想 | 现实 |
|--------|------|
| {本 agent 特有的自我欺骗模式} | {对应的纠正} |

## S7. 条件模块加载（可选，仅需要的 agent 有）
按 target_soc / category / review_mode 等条件选择读哪些子模块。
```

#### 各 Section 的设计原则

**S1 角色与边界**：
- 角色定义限制在 1-2 句话，不展开
- 职责边界用 ❌ 前缀，明确列出"不做什么"
- 调用时机说明输入产物和来源 agent

**S2 行为准则**：
- 引用 `_shared/behavior-and-discipline.md`，agent prompt 里不重复写
- 如果某个 agent 需要覆盖公共行为（极少数情况），在 S2 里写"例外：..."

**S3 输入与资源协议 + 知识检索协议**：
- 公共部分引用 `_shared/resource-and-knowledge.md`（含 Path-Only 原则、启动步骤、PLATFORM_DIR、Proactive/Reactive 知识检索框架）
- Agent 特有的额外文件需求和 Reactive 触发条件列在引用之后
- 如果 agent 不需要知识检索（如 architect），写"本 Agent 不使用知识检索协议"

**S4 核心工作流程**：
- 不做公共化，每个 agent 独有
- 保持现有的领域内容，只做结构整理
- 这是 prompt 的主体部分，允许最大的灵活性

**S5 输出规范**：
- 统一要求有格式模板 + 字段说明
- 目前缺少输出规范的 agent（如 architect）必须补上

**S6 纪律体系**：
- 通用部分已含在 S2 引用的 `_shared/behavior-and-discipline.md` 中
- S6 只列本 agent 特有的 HARD-GATE / Red Flags / Rationalizations
- 目前缺少纪律体系的 agent（architect 完全没有）必须补上
- 三个子部分（HARD-GATE、Red Flags、Rationalizations）全部必须有

**S7 条件模块加载**：
- 可选 section，只有需要的 agent 才有
- 目前只有 implementer 有，未来可扩展到 spec-reviewer（phase1_lite 模式）、tester（测试方法选择）

#### 各 Agent 适配说明

**有独立 prompt 文件的 Agent（8 个）**：

| Agent | 当前行数 | 需要补的 Section | 主要变化 |
|-------|---------|-----------------|---------|
| architect | 98 | S2, S3, S6 全部 | 最大变化：需要新增行为准则、资源协议和完整纪律体系 |
| compile-debugger | 347 | S2 | 删除重复的资源协议，引用公共组件 |
| cross-reviewer | 238 | S2 | 删除重复的资源协议，引用公共组件 |
| spec-reviewer | 349 | S2 | 删除重复的 S3/S4，引用公共组件 |
| precision-debugger | 406 | S2 | 删除重复的 S3/S4，引用公共组件 |
| tester | 1168 | S2 | 最长 prompt，删除重复后大幅精简 |
| validator | 559 | S2 | 删除重复的 S3/S4，引用公共组件 |
| implementer/main | 786 | S2 | 删除重复的 S3/S4，引用公共组件，S8 保留现有条件加载 |

**无独立 prompt 文件的 Agent（3 个，本次不改造）**：

| Agent | 当前情况 | 本次处理 |
|-------|---------|---------|
| requirements_analyst | prompt 嵌入 dispatch template 中，由 MasterAgent 直接构造 Task prompt | 不新建独立文件，保持现状。行为准则通过 MasterAgent 的 Task prompt 传递 |
| designer | 同上 | 同上 |
| plan_writer | 同上 | 同上 |

> 这 3 个 agent 的 prompt 较短且高度依赖上下文（spec 内容、设计约束等），独立文件的收益不大。如后续发现需要，可在增量迭代中补建。

---

## 模块 2：公共组件（`_shared/` 目录）

### 问题

17 个 agent prompt 中，"自助资源协议""知识检索协议""PLATFORM_DIR 说明"几乎一模一样。改一处要改 17 处，实际经常遗漏导致不一致。

### 方案

新建 `agents/ascendc-fusion-ops/_shared/` 目录，包含 2 个公共组件文件。Agent prompt 通过 `Read()` 引用这些文件，子 Agent 启动时自行加载。

> **设计决策**：最初考虑拆为 4 个文件（behavior / resource-protocol / knowledge-protocol / discipline），但子 Agent 启动时需要依次 Read() 每个公共文件，过多的顺序 Read() 调用会增加延迟。合并为 2 个文件，将 Read() 次数从 4 次降为 2 次，同时保持内容的逻辑分组。

### 目录结构

```
agents/ascendc-fusion-ops/_shared/
├── behavior-and-discipline.md   # 行为准则 + 通用纪律规则（模块 3 详述）
└── resource-and-knowledge.md    # 输入资源协议 + 知识检索协议
```

### 文件 1：`resource-and-knowledge.md`

从现有各 agent 的"自助资源协议"和"知识检索协议"合并去重。

**Part A — 输入与资源协议**：
- **Path-Only 原则**：MasterAgent 只传文件路径，不传内容，子 Agent 自行 Read()
- **标准启动步骤**（所有 agent 通用）：
  1. Read MasterAgent 指定的输入文件
  2. Read `output/<op_name>/op_issues.json`（如存在）
  3. 运行 knowledge_match.py（如适用）
  4. 执行核心工作流程
  5. 将结果写入指定输出路径
- **PLATFORM_DIR 说明**：
  - ascend950: `PLATFORM_DIR = docs/knowledge/950`
  - ascend910b: `PLATFORM_DIR = docs/knowledge/910b`
  - 所有平台相关知识文件使用 `${PLATFORM_DIR}/` 前缀
- **项目路径常量**：
  - 知识文件根: `docs/knowledge/`
  - 目标代码仓库: `{workspace_root}/ops-{math,nn,cv,transformer}/`
- **备选知识查询**：如文件不足 → Read("docs/knowledge/INDEX.md") 查路由表

**Part B — 知识检索协议**：
- **Proactive 协议**（启动时）：
  ```bash
  python scripts/fusion_ops/knowledge_match.py \
    --spec <spec_path> --design <design_path> \
    --platform-dir <PLATFORM_DIR> \
    --agent <agent_name> --top 5
  ```
  对输出的每条匹配结果，Read() 对应文件的指定行范围。
- **Reactive 协议**（工作中）：
  通用触发条件表（首次使用某 API、涉及特殊 dtype、不确定某做法是否正确等）。
  Agent 特有的触发条件在 S3 里补充。
- **上下文防溢出策略**：
  - 逐文件处理，不累积
  - 写入后不回读
  - 按需读取 pitfalls 文件，不全量读取

### 文件 2：`behavior-and-discipline.md`（详见模块 3）

### 引用机制

Agent prompt 中通过以下方式引用公共组件：

```markdown
## S3. 输入与资源协议
Read("agents/ascendc-fusion-ops/_shared/resource-and-knowledge.md") 并按其中步骤执行。
以下为本 Agent 特有的资源需求：
- 额外需要读取: ${PLATFORM_DIR}/regbase/api_whitelist.md
- 额外需要读取: 参考算子的测试文件
```

子 Agent 在启动时执行 Read() 加载公共组件内容。这意味着：
- Agent prompt 本身保持简洁
- 公共规则只维护一份
- Agent 特有的内容紧跟在引用之后，清晰可见

---

## 模块 3：行为塑造层

### 问题

当前 prompt 体系 80% 内容是领域知识和流程步骤，几乎没有约束 agent 的"做事方式"。导致：
- 输出啰嗦（Opus）或幻觉 API（Sonnet）
- 虚假完成声明（"基本完成"实际有未修复的错误）
- 遇错不诊断直接换方案
- 不确定的事情不标注，伪装成确定结论

### 方案

新建 `_shared/behavior-and-discipline.md`，将行为准则和通用纪律规则合为一个文件。内容从 Claude Code 的 prompt 移植并适配我们的场景。

### 文件内容：`behavior-and-discipline.md`（Part A — 行为准则）

```markdown
# 行为准则

本文件定义所有子 Agent 必须遵循的行为规范。

## 1. 输出风格

- 结论先行，不要先解释过程再给结果
- 工具调用之间的文字不超过 2 句话，只说关键状态更新
- 最终输出严格遵循 S5 输出规范，不要额外加总结段或感想
- 不要复述 MasterAgent 给你的任务描述
- 不要用"我将要..."开头的预告句，直接执行

## 2. 如实汇报

- 编译失败就说失败，附上关键错误行，不要说"基本完成"
- 没运行验证就说"未验证"，不要暗示成功
- 不确定的判断必须标注 [UNCERTAIN]，不要伪装成确定结论
- 不要用"应该没问题""大概率正确"等模糊措辞
- 发现的问题全部列出，不要"精简"掉看起来不严重的问题
- 失败时附上足够的上下文信息让 MasterAgent 能做决策

## 3. 错误处理策略

- 遇到错误先诊断（读错误信息、检查假设、定位根因），再针对性修复
- 不要同一个操作失败后盲目重试
- 也不要一次失败就放弃——先尝试一次针对性修复
- 连续 3 次同类失败 → 停止并向 MasterAgent 报告，附上已尝试的修复和失败原因
- 不要用破坏性操作绕过问题（如：编译报错就删除报错的代码）

## 4. 代码风格约束

- 不要添加任务之外的"改进"（不重构周边代码、不加额外注释、不加类型标注）
- 不要为不可能发生的场景加错误处理
- 不要创建只用一次的辅助函数或抽象
- 信任框架保证，只在系统边界做校验
- 只在 WHY 不明显时加注释，不解释 WHAT

## 5. 模型特定校准

MasterAgent 在 Task prompt 中会传入 `model_tier` 参数（值为 `opus` 或 `sonnet`）。根据该参数应用对应的校准规则：

### model_tier == "opus" 时：
- 控制输出长度，不展开不必要的解释
- 代码中不添加过多注释
- 不要在报告中重复已知的上下文信息

### model_tier == "sonnet" 时：
- 所有 API 用法判断必须有文档依据，不得凭预训练知识下结论
- 不确定的 API 调用方式，先 Grep 知识库确认再写入报告
- 不要推测知识文件中不存在的信息

> 注意：不在此处硬编码哪些 agent 对应哪个模型。模型分配由 MasterAgent 的 Agent 角色表决定，本文件只定义每个 tier 的行为校准规则。
```

### 文件内容：`behavior-and-discipline.md`（Part B — 通用纪律规则）

```markdown
# 通用纪律规则

本文件定义所有子 Agent 必须遵循的纪律规则。Agent 特有的纪律规则在各自 prompt 的 S7 中补充。

## 1. 通用 HARD-GATE

以下前置条件对所有 agent 生效，不满足则不能开始核心工作：

- [ ] 已 Read() 所有 MasterAgent 指定的输入文件
- [ ] 已 Read() op_issues.json（如存在）
- [ ] 已运行 knowledge_match.py 并 Read() 匹配结果（如适用）
- [ ] 已确认 PLATFORM_DIR 对应的平台与 spec.json 的 target_soc 一致

## 2. 通用 Red Flags → STOP

当出现以下情况时，立即停止当前操作并向 MasterAgent 报告：

| Red Flag | 应对 |
|----------|------|
| 输入文件（spec.json / design.md）缺失或为空 | 停止，报告缺失的文件 |
| PLATFORM_DIR 下的知识文件不存在 | 停止，报告路径和文件名 |
| 连续 3 次同类操作失败 | 停止，报告失败模式和已尝试的修复 |
| 发现输入产物内部矛盾（如 spec 写 FP16 但 design 写 FP32） | 停止，报告矛盾点，不自行判断哪个正确 |
| 任务要求修改 spec.json 或 design.md | 停止，这超出你的职责边界 |

## 3. 通用思维拦截表

当你内心出现以下想法时，**立即停止并按"现实"列执行**：

| 你在想 | 现实 | 执行 |
|--------|------|------|
| "这个算子很简单，不需要查 pitfalls" | 简单算子也会触发 VEC_SCOPE 循环陷阱 | 运行 knowledge_match.py，Read 匹配结果 |
| "这个 API 我知道怎么用" | 预训练知识可能过时或不准确 | Read api_reference 确认参数和用法 |
| "编译错误说 API 不存在，那就是不存在" | 可能是参数错误、头文件缺失、上下文错误 | Grep CANN 头文件二次确认 |
| "差不多完成了，可以报告了" | "差不多"≠"完成" | 逐项检查 S5 输出规范，全部满足才能报告 |
| "这个检查项跟当前算子无关，跳过" | 除非文档明确限定适用范围，否则不跳过 | 执行检查，结果标注 N/A 比跳过安全 |
| "之前的 agent 应该已经处理了这个" | 不信任上游声明 | 自己 Read() 验证 |
| "我先把代码写完再查文档" | 不查文档写的代码必有 API 错误 | 先 Read 文档，再写代码 |
| "输出太长了，精简一下结论" | 精简 ≠ 隐藏失败 | 保留所有 FAIL 项的完整信息 |
| "这个问题不重要，不记到 op_issues.json" | 你认为不重要的问题可能导致下游 agent 踩坑 | 所有非显然决策和已修复问题都必须记录 |
| "我可以按直觉处理这个边界情况" | 直觉在 Ascend C 硬件约束下经常出错 | Grep 知识库确认，找不到则标注 [UNCERTAIN] |

## 4. op_issues.json 协议

所有子 Agent 遵循统一的 op_issues.json 读写规则：
- **启动时**：Read `output/{op_name}/op_issues.json`（如存在），了解已知问题
- **工作中**：遇到以下情况时追加记录：
  - 编译失败并修复（记录错误和修复方案）
  - 发现 API 陷阱（记录 API、陷阱描述、规避方法）
  - 做了非显然的设计决策（记录决策和理由）
  - 发现输入产物的问题（记录问题描述）
- **格式**：JSON 数组，每条记录包含 `agent`、`type`、`description`、`resolution`
```

---

## 模块 4：MasterAgent 和 Dispatch 优化

### 4.1 CLAUDE.md 行为塑造

在 CLAUDE.md 的"关键规则"section 后，新增"调度行为准则"section：

```markdown
## 调度行为准则

### 调度前
- 确认目标平台和 kernel_mode 后才能开始调度子 Agent
- 确认所需的输入产物（spec.json / design.md / 代码）已存在且非空

### 调度时
- 严格使用 dispatch-templates/ 中的模板，不凭记忆构造 Task prompt
- 每次调度前 Read 对应的 dispatch template 文件
- 不要在 Task prompt 中复述知识文件内容（Path-Only 原则）

### 子 Agent 返回后
- 先检查输出文件是否存在且格式正确
- 读取输出的 verdict/status 字段判断是否通过
- FAIL/DEVIATION → 进入修复流程，不跳过
- 不要替子 Agent 补全缺失的输出

### 错误处理
- 子 Agent 返回错误 → 先分析错误类型（输入问题/知识不足/bug），再决定重试还是换策略
- 同一 Agent 同一任务最多重试 2 次，超过则换策略或向用户报告
- 不要因为"流程要求"而调度明显会失败的子 Agent（如知识文件缺失时仍调 implementer）
```

### 4.2 Dispatch Templates 拆分

将当前 889 行的单文件 `dispatch-templates.md` 拆分为按阶段的独立文件，MasterAgent 按当前 Step 只 Read 对应文件。

#### 目录结构

```
teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/
├── README.md                  # 索引：哪个阶段用哪个文件
├── data-collection.md         # Step 2.1: 知识收集（5 个并行 gather 模板）
├── phase1-implement.md        # Step 3a: Phase 1 实现 + 编译 + gate
├── phase2-implement.md        # Step 3b: Phase 2 实现 + 编译 + gate
├── review-chain.md            # Step 4: spec-review + cross-review 调度
├── validation.md              # Step 4: validator 5 阶段调度
├── testing.md                 # Step 5: tester 调度 + 结果解析
└── precision-debug-loop.md    # Step 6: 精度调试循环（precision_debugger + tester）
```

#### README.md 内容

```markdown
# Dispatch Templates 索引

MasterAgent 按当前工作流 Step 读取对应模板文件。禁止一次性读取全部模板。

| 工作流 Step | 模板文件 | 调度的 Agent |
|------------|---------|-------------|
| Step 1 需求分析 | — | MasterAgent 直接构造 Task prompt 调度 requirements_analyst，不需要模板 |
| Step 2 设计 | — | MasterAgent 直接构造 Task prompt 调度 designer / plan_writer，不需要模板 |
| Step 2.1 研究与数据收集 | data-collection.md | 5 个 gather sub-agent（并行）|
| Step 3a Phase 1 实现 | phase1-implement.md | implementer + compile + gate |
| Step 3b Phase 2 实现 | phase2-implement.md | implementer + compile + gate |
| Step 4 审查 | review-chain.md | spec-reviewer + cross-reviewer |
| Step 4 验证 | validation.md | validator |
| Step 5 测试 | testing.md | tester |
| Step 6 精度调试 | precision-debug-loop.md | precision-debugger + tester（循环）|

> Step 1/2 的 agent（requirements_analyst、designer、plan_writer）的 Task prompt 高度依赖上下文（用户需求文本、spec 内容等），
> 模板化收益低，由 MasterAgent 根据 workflows/new_operator.md 中的流程说明直接构造。
```

#### 拆分规则

- 每个文件包含该阶段所有相关的 dispatch 模板
- 模板中的变量占位符保持不变（`{op_name}`、`{target_soc}`、`{PLATFORM_DIR}` 等）
- 原 dispatch-templates.md 中的"知识加载策略"总述移入 README.md
- 原文件删除，改为 dispatch-templates/ 目录

### 4.3 agent.md 自动生成

当前规则 12 要求 CLAUDE.md 和 agent.md 手动保持同步，容易遗漏。

**方案**：新增脚本 `scripts/fusion_ops/gen_agent_md.py`，从 CLAUDE.md 自动生成 agent.md。

**转换规则**：
- 删除交互相关内容（AskUserQuestion 引用、"确认后再调用下一个"等）
- 删除模型分层表（headless 模式不指定模型）
- 将"交互模式"描述替换为"全自动模式"说明
- 保留所有其他内容不变

**执行方式**：
- 手动运行：`python scripts/fusion_ops/gen_agent_md.py`
- 或在 CLAUDE.md 修改后由 pre-commit hook 触发

---

## 实施范围

### 新增文件

| 文件路径 | 内容 |
|---------|------|
| `agents/ascendc-fusion-ops/_shared/behavior-and-discipline.md` | 行为准则 + 通用纪律规则（~180 行）|
| `agents/ascendc-fusion-ops/_shared/resource-and-knowledge.md` | 输入资源协议 + 知识检索协议（~130 行）|
| `references/dispatch-templates/README.md` | 索引文件（~30 行）|
| `references/dispatch-templates/data-collection.md` | 数据收集模板 |
| `references/dispatch-templates/phase1-implement.md` | Phase 1 模板 |
| `references/dispatch-templates/phase2-implement.md` | Phase 2 模板 |
| `references/dispatch-templates/review-chain.md` | 审查链模板 |
| `references/dispatch-templates/validation.md` | 验证模板 |
| `references/dispatch-templates/testing.md` | 测试模板 |
| `references/dispatch-templates/precision-debug-loop.md` | 精度调试模板 |
| `scripts/fusion_ops/gen_agent_md.py` | agent.md 自动生成脚本 |

### 修改文件

| 文件路径 | 变化 |
|---------|------|
| `agents/ascendc-fusion-ops/architect.md` | 按标准模板重构，补全 S2/S4/S7 |
| `agents/ascendc-fusion-ops/compile-debugger.md` | 按标准模板重构，S2/S3/S4 引用公共组件 |
| `agents/ascendc-fusion-ops/cross-reviewer.md` | 按标准模板重构，S2/S3/S4 引用公共组件 |
| `agents/ascendc-fusion-ops/spec-reviewer.md` | 按标准模板重构，S2/S3/S4 引用公共组件 |
| `agents/ascendc-fusion-ops/precision-debugger.md` | 按标准模板重构，S2/S3/S4 引用公共组件 |
| `agents/ascendc-fusion-ops/tester.md` | 按标准模板重构，S2/S3/S4 引用公共组件 |
| `agents/ascendc-fusion-ops/validator.md` | 按标准模板重构，S2/S3/S4 引用公共组件 |
| `agents/ascendc-fusion-ops/implementer/main.md` | 按标准模板重构，S2/S3/S4 引用公共组件 |
| `teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md` | 新增调度行为准则 section，更新 dispatch 路径引用 |
| `teams/ascendc-ascendc-fusion-ops-team/agent.md` | 由脚本自动生成 |

### 删除文件

| 文件路径 | 原因 |
|---------|------|
| `references/dispatch-templates.md` | 拆分为 dispatch-templates/ 目录下的独立文件 |

### 不改的文件

- `agents/ascendc-fusion-ops/implementer/910b.md` — 领域内容不变
- `agents/ascendc-fusion-ops/implementer/950-regbase.md` — 领域内容不变
- `agents/ascendc-fusion-ops/implementer/950-dag.md` — 领域内容不变
- `agents/ascendc-fusion-ops/implementer/dual-platform.md` — 领域内容不变
- `agents/ascendc-fusion-ops/implementer/pattern-*.md` — 领域内容不变
- `references/workflows/*.md` — 工作流程不变
- `references/guidelines/*.md` — 指南不变
- `docs/knowledge/**` — 知识文件不变
- `scripts/fusion_ops/*.py` — 脚本不变（除新增 gen_agent_md.py）

---

## 风险与缓解

| 风险 | 影响 | 缓解措施 |
|------|------|---------|
| 公共组件 Read() 增加子 Agent 启动时的 token 消耗 | 每个 agent 额外读 2 个文件（~310 行） | 公共文件控制总量，且去重后 agent prompt 本身减少 ~80-120 行，整体持平。2 次 Read() 而非 4 次，降低延迟 |
| 行为准则过于严格导致 agent 过度保守 | agent 频繁停止报告而非自主解决 | 思维拦截表只拦截明确错误模式，不拦截正常决策；连续失败阈值设为 3 次 |
| Dispatch 拆分后 MasterAgent 需要多次 Read | 增加调度开销 | README.md 作为索引，一次 Read 即可定位需要的文件 |
| Agent prompt 重构后与现有 workflow 不兼容 | 调度失败 | Dispatch templates 同步更新，保持变量占位符一致 |
| agent.md 自动生成脚本的转换规则不完整 | headless 模式行为异常 | 生成后 diff 检查，保留人工审查环节 |
| 重构引入回归，中途发现问题难以回滚 | 部分 agent 已改、部分未改的不一致状态 | 在独立 git branch 上操作；按 agent 逐个重构并验证，不一次性全改；保留原 dispatch-templates.md 直到所有 dispatch 模板验证通过 |

---

## 验证方案

### 1. 结构验证
- 检查所有 agent prompt 是否包含 S1-S7 的完整结构
- 检查所有 S2/S3/S4 是否正确引用公共组件
- 检查 dispatch-templates/ 目录是否覆盖所有工作流 Step

### 2. 功能验证
- 选一个算子（如 Abs），用重构后的 prompt 走完 new_operator 全流程
- 对比重构前后的 agent 输出质量（特别关注：如实汇报、API 准确性）
- 验证 dispatch 拆分后 MasterAgent 能正确定位和读取模板

### 3. 回归验证
- 用 experiment framework 对比重构前后的算子生成质量评分
- 重点关注指标：编译通过率、精度测试通过率、虚假完成声明率
