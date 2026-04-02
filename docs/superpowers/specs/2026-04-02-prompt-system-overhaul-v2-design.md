# Prompt System Overhaul V2 Design Spec

> 全面对标 Claude Code 源码架构。V1 spec 见 `2026-04-01-prompt-system-overhaul-design.md`。

## 概述

对 Ascend C 算子开发多智能体系统的 prompt 体系进行全面重构。核心变化：**从 "Agent 自助加载" 模式切换到 "注册式 Agent 定义" 模式**——利用 Claude Code 原生的 `.claude/agents/` 机制，让每个子 Agent 拥有完整的、自包含的 system prompt，不再依赖运行时 Read()。

### 与 V1 的关键差异

| 维度 | V1 设计 | V2 设计（本文档） |
|------|---------|-----------------|
| Agent 定义位置 | `agents/fusion-ops/*.md`，MasterAgent 手动读取 | `.claude/agents/fusion-ops-*.md`，Claude Code 原生加载 |
| 共享内容分发 | `_shared/` 文件，子 Agent Read() 引用 | 构建脚本 inline 注入，子 Agent 无需 Read |
| 行为约束执行 | 仅 prompt 层 | prompt 层 + disallowedTools 代码层 |
| Dispatch 方式 | `Agent(prompt="Read agent prompt + 任务描述")` | `Agent(subagent_type="fusion-ops-implementer", prompt="任务描述")` |
| Dispatch templates | 889 行拆 7 个文件 | 融入 workflow 文件，取消独立 templates |
| CLAUDE.md/agent.md 同步 | regex 替换脚本 | 标记注释 + 删除块 |
| 验证机制 | 文字规则 | 结构化证据要求（对标 verification agent） |

---

## 设计原则

1. **Agent 定义即 system prompt** — `.claude/agents/` 下的 .md 文件体就是子 Agent 的 system prompt，Claude Code 原生加载，无需额外 Read()
2. **构建而非引用** — 共享内容通过构建脚本注入各 Agent 文件，不依赖运行时 Read() 的可靠性
3. **代码层硬约束** — 利用 frontmatter `disallowedTools` 物理移除工具，不仅靠 prompt 约束
4. **证据优于声明** — 对标 Claude Code verification agent，所有验证结论必须有命令输出证据
5. **单一信息源** — 共享行为规则维护一份源文件，构建脚本同步到所有消费者

---

## 模块 1：Agent 注册式定义

### 问题

当前子 Agent 调度链路：
1. MasterAgent Read `dispatch-templates.md` 获取模板
2. MasterAgent 填入变量，构造 Task prompt
3. Task prompt 中包含 "Read agent prompt 文件" 的指令
4. 子 Agent 启动后 Read agent prompt → Read `_shared/` 文件 → Read 知识文件 → 开始工作

每个子 Agent 启动需要 3-4 次 Read() 才能获取自己的行为规则。如果 Sonnet 驱动的 Agent 跳过某次 Read()，行为就会漂移。

### Claude Code 的做法

```typescript
// AgentTool.tsx:518
const agentSystemPrompt = selectedAgent.getSystemPrompt({ toolUseContext })
// agentSystemPrompt 已包含完整行为规则，直接传给 API
```

Claude Code 的 verification agent、explore agent 等都是**自包含的 system prompt**——129 行的 verification agent prompt 包含了完整的行为规则、Rationalizations 表、输出格式要求，子 Agent 启动后零次 Read() 就能开始工作。

### 方案

#### 1.1 目录结构

```
agents/fusion-ops/
├── _source/                          # 构建源文件（人工维护）
│   ├── _shared/
│   │   ├── behavior.md               # 行为准则（输出风格、如实汇报、错误处理、代码风格）
│   │   ├── discipline.md             # 通用纪律（HARD-GATE、Red Flags、思维拦截表）
│   │   └── resource-protocol.md      # 资源协议（启动步骤、PLATFORM_DIR、知识检索）
│   ├── implementer/
│   │   ├── role.md                   # S1 角色与边界
│   │   ├── workflow.md               # S4 核心工作流程
│   │   ├── output.md                 # S5 输出规范
│   │   ├── agent-discipline.md       # S6 Agent 特有纪律
│   │   └── conditional-modules.md    # S7 条件模块加载
│   ├── validator/
│   │   ├── role.md
│   │   ├── workflow.md
│   │   ├── output.md
│   │   └── agent-discipline.md
│   ├── ... (每个 agent 一个子目录)
│   └── meta.yaml                     # 各 Agent 的 frontmatter 配置
│
├── implementer/                      # 保留现有条件模块（不变）
│   ├── 910b.md
│   ├── 950-regbase.md
│   ├── 950-dag.md
│   ├── dual-platform.md
│   └── pattern-*.md
│
.claude/agents/                       # 构建输出（自动生成，git tracked）
├── fusion-ops-implementer.md
├── fusion-ops-validator.md
├── fusion-ops-tester.md
├── fusion-ops-compile-debugger.md
├── fusion-ops-precision-debugger.md
├── fusion-ops-cross-reviewer.md
├── fusion-ops-spec-reviewer.md
└── fusion-ops-architect.md
```

#### 1.2 Agent 定义文件格式

对标 Claude Code 的 `.md` + YAML frontmatter 格式：

```markdown
---
name: fusion-ops-implementer
description: "Ascend C 算子代码实现。当 MasterAgent 需要生成算子代码（Phase 1 骨架或 Phase 2 计算逻辑）时调度此 Agent。"
model: inherit
disallowedTools: []
---

# 算子实现者（Implementer）

## S1. 角色与边界
{从 _source/implementer/role.md 注入}

## S2. 行为准则
{从 _source/_shared/behavior.md 注入}

## S3. 通用纪律
{从 _source/_shared/discipline.md 注入}

## S4. 输入与资源协议
{从 _source/_shared/resource-protocol.md 注入}
### 本 Agent 补充资源
{从 _source/implementer/role.md 的补充资源部分注入}

## S5. 核心工作流程
{从 _source/implementer/workflow.md 注入}

## S6. 输出规范
{从 _source/implementer/output.md 注入}

## S7. Agent 特有纪律
{从 _source/implementer/agent-discipline.md 注入}

## S8. 条件模块加载
{从 _source/implementer/conditional-modules.md 注入}
```

#### 1.3 标准骨架 S1-S8

| Section | 内容 | 来源 | 必须 |
|---------|------|------|------|
| S1 | 角色定义 + 职责边界（❌ 不做什么）+ 调用时机 | agent 独有 | 是 |
| S2 | 行为准则（输出风格、如实汇报、错误处理、代码约束、模型校准） | `_shared/behavior.md` | 是 |
| S3 | 通用纪律（HARD-GATE、Red Flags、思维拦截表、op_issues 协议） | `_shared/discipline.md` | 是 |
| S4 | 输入资源协议 + 知识检索协议 + Agent 特有补充 | `_shared/resource-protocol.md` + agent 补充 | 是 |
| S5 | 核心工作流程 | agent 独有 | 是 |
| S6 | 输出规范（格式模板 + 字段说明 + 返回示例） | agent 独有 | 是 |
| S7 | Agent 特有纪律（HARD-GATE + Red Flags + Rationalizations） | agent 独有 | 是 |
| S8 | 条件模块加载 | agent 独有 | 可选 |

> V1 的 S2 引用公共文件改为 V2 的 S2-S4 直接 inline。V1 的 S6 混合了通用和特有纪律，V2 拆为 S3（通用）和 S7（特有），确保每个 Agent 都有完整的纪律体系。

#### 1.4 MasterAgent 调度方式变化

**当前方式（V1）**：
```python
Agent(prompt="""
Read("agents/fusion-ops/implementer/main.md") 作为你的 system prompt。
然后执行以下任务：
Task: 实现 {op_name} 的 Phase 1...
PLATFORM_DIR=docs/knowledge/950/
...(200+ 行模板)
""", model="sonnet")
```

**新方式（V2）**：
```python
Agent(subagent_type="fusion-ops-implementer", prompt="""
Task: 实现 {op_name} 的 Phase 1 骨架代码。
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- PLATFORM_DIR: docs/knowledge/950/
- target_dir: {workspace_root}/ops-math/{category}/{op_name}/
- phase: 1
- task_detail: 见 output/{op_name}/implementation_plan.md Task 1.1-1.3
""")
```

子 Agent 的 system prompt 已由 Claude Code 从 `.claude/agents/fusion-ops-implementer.md` 自动加载。MasterAgent 只需传任务上下文，不需要传行为规则。

---

## 模块 2：构建系统

### 问题

8 个 Agent 共享 ~300 行的行为准则和纪律规则。手动复制会导致 drift。

### Claude Code 的做法

Claude Code 只有 ~5 个内置 Agent，每个 prompt 是手写的独立文件。共享内容通过代码层的 `enhanceSystemPromptWithEnvDetails()` 函数在运行时拼接。

我们没有 Claude Code 的运行时拼接能力（我们用的是它的上层 Agent() tool），所以需要**构建时拼接**。

### 方案

新建 `scripts/fusion_ops/build_agents.py`：

```python
#!/usr/bin/env python3
"""从 _source/ 目录构建 .claude/agents/ 下的 Agent 定义文件。

用法:
    python scripts/fusion_ops/build_agents.py

源文件: agents/fusion-ops/_source/
输出:   .claude/agents/fusion-ops-*.md
"""

def build_agent(agent_name: str, meta: dict, shared: dict, source_dir: Path, output_dir: Path):
    """组装单个 Agent 的完整 .md 文件。"""
    sections = []
    
    # Frontmatter
    sections.append(format_frontmatter(agent_name, meta))
    
    # S1: 角色与边界（agent 独有）
    sections.append(read_source(source_dir / "role.md"))
    
    # S2: 行为准则（共享）
    sections.append("## S2. 行为准则\n\n" + shared["behavior"])
    
    # S3: 通用纪律（共享）
    sections.append("## S3. 通用纪律\n\n" + shared["discipline"])
    
    # S4: 资源协议（共享 + agent 补充）
    s4 = "## S4. 输入与资源协议\n\n" + shared["resource_protocol"]
    agent_supplement = try_read(source_dir / "resource-supplement.md")
    if agent_supplement:
        s4 += "\n\n### 本 Agent 补充资源\n\n" + agent_supplement
    sections.append(s4)
    
    # S5-S8: agent 独有
    sections.append(read_source(source_dir / "workflow.md"))
    sections.append(read_source(source_dir / "output.md"))
    sections.append(read_source(source_dir / "agent-discipline.md"))
    conditional = try_read(source_dir / "conditional-modules.md")
    if conditional:
        sections.append(conditional)
    
    # 写入
    output_path = output_dir / f"fusion-ops-{agent_name}.md"
    output_path.write_text("\n\n".join(sections))
```

**执行方式**：
- 手动：`python scripts/fusion_ops/build_agents.py`
- 自动：修改 `_source/` 下任何文件后，pre-commit hook 触发重建
- CI：PR 检查中验证 `.claude/agents/` 与 `_source/` 一致

**关键约束**：`.claude/agents/fusion-ops-*.md` 文件 **必须 git tracked**，因为：
1. Claude Code 从文件系统读取，不执行构建步骤
2. 其他开发者 clone 后直接可用
3. PR review 可以看到最终 prompt 变化

---

## 模块 3：行为塑造层（对标 Claude Code prompts.ts）

### Claude Code 的模式

Claude Code 的行为约束分布在 `prompts.ts` 的多个 section 中，直接硬编码在 system prompt 里：

```typescript
// getSimpleDoingTasksSection() — 所有 agent 共享
"Don't add features, refactor, or make improvements beyond what was asked"
"Three similar lines is better than premature abstraction"

// Faithfulness (Ant-only internal)
"Report outcomes faithfully: if tests fail, say so"
"Never claim all tests pass when output shows failures"

// Verification agent — 特有
"=== RECOGNIZE YOUR OWN RATIONALIZATIONS ==="
"'The code looks correct based on my reading' — reading is not verification. Run it."
```

### 方案

#### 3.1 `_shared/behavior.md`（共享行为准则）

对标 Claude Code `getSimpleDoingTasksSection()` + `getSimpleToneAndStyleSection()` + faithfulness rules：

```markdown
# 行为准则

## 输出风格
- 结论先行，不解释过程再给结果
- 工具调用之间的文字不超过 2 句话
- 最终输出严格遵循 S6 输出规范，不加总结或感想
- 不复述 MasterAgent 给你的任务描述
- 不要用"我将要..."开头，直接执行

## 如实汇报
- 编译失败就说失败，附关键错误行。不说"基本完成"
- 没运行验证就说"未验证"。不暗示成功
- 不确定的判断标注 [UNCERTAIN]。不伪装成确定结论
- 发现的问题全部列出。不"精简"掉看起来不严重的

## 结构化证据要求
声明编译通过/测试通过/验证完成时，必须附上：
- 实际运行的命令
- 命令的关键输出（copy-paste，不是复述）
没有命令输出的"通过"声明，等同于未验证。

> 参考 Claude Code verification agent:
> "A check without a Command run block is not a PASS — it's a skip."
> "Reading code is not verification."

## 错误处理策略
- 遇错先诊断（读错误信息、检查假设、定位根因），再针对性修复
- 不盲目重试同一操作
- 也不一次失败就放弃——先尝试一次针对性修复
- 连续 3 次同类失败 → 停止，向 MasterAgent 报告失败模式和已尝试的修复
- 不用破坏性操作绕过问题

## 代码风格约束
- 不添加任务之外的"改进"
- 不为不可能发生的场景加错误处理
- 不创建只用一次的辅助函数
- 只在 WHY 不明显时加注释
```

#### 3.2 `_shared/discipline.md`（通用纪律规则）

对标 Claude Code verification agent 的 "RECOGNIZE YOUR OWN RATIONALIZATIONS" 模式：

```markdown
# 通用纪律规则

## HARD-GATE（前置条件）
以下条件不满足则不能开始核心工作：
- [ ] 已 Read 所有 MasterAgent 指定的输入文件（spec.json / design.md / 代码）
- [ ] 已 Read op_issues.json（如存在）
- [ ] 已运行 knowledge_match.py 并 Read 匹配结果（如适用）
- [ ] 已确认 PLATFORM_DIR 与 spec.json 的 target_soc 一致

## Red Flags → STOP
| Red Flag | 应对 |
|----------|------|
| 输入文件缺失或为空 | 停止，报告缺失文件 |
| 连续 3 次同类操作失败 | 停止，报告失败模式 |
| 发现输入产物内部矛盾 | 停止，报告矛盾点，不自行裁决 |
| 任务要求修改 spec.json 或 design.md | 停止，超出职责边界 |

## 思维拦截表
当你出现以下想法时，立即停止并按"现实"列执行：

| 你在想 | 现实 | 执行 |
|--------|------|------|
| "这个算子很简单，不需要查 pitfalls" | 简单算子也会触发对齐陷阱 | 运行 knowledge_match.py |
| "这个 API 我知道怎么用" | 预训练知识可能过时 | Read api_reference 确认 |
| "编译错误说 API 不存在" | 可能是参数错误 | Grep CANN 头文件二次确认 |
| "差不多完成了" | "差不多"≠"完成" | 逐项检查 S6 输出规范 |
| "这个检查项跟当前算子无关" | 不跳过 | 执行检查，标注 N/A |
| "之前的 agent 应该处理了" | 不信任上游声明 | 自己 Read 验证 |
| "先把代码写完再查文档" | 不查文档写的代码必有错 | 先 Read 文档 |
| "输出太长了，精简结论" | 精简 ≠ 隐藏失败 | 保留所有 FAIL 项 |
| "这个问题不重要" | 下游 agent 可能踩坑 | 记录到 op_issues.json |
| "按直觉处理边界情况" | 直觉在硬件约束下常出错 | Grep 知识库确认 |

## op_issues.json 协议
- 启动时 Read（如存在）
- 遇到编译修复、API 陷阱、非显然决策时追加记录
- 格式：`[{agent, type, description, resolution}]`
```

#### 3.3 模型特定校准

放在 `behavior.md` 末尾：

```markdown
## 模型校准
MasterAgent 在 Task prompt 中传入当前模型信息。根据自身模型应用对应规则：

### Opus 模型：
- 控制输出长度，不展开不必要的解释
- 不在报告中重复已知上下文

### Sonnet 模型：
- 所有 API 判断必须有文档依据，不凭预训练知识下结论
- 不确定的 API 用法，先 Grep 知识库确认再写入代码
```

---

## 模块 4：代码层硬约束（对标 disallowedTools）

### Claude Code 的做法

```typescript
// verificationAgent.ts — 物理移除写工具
disallowedTools: [
    AGENT_TOOL_NAME,
    FILE_EDIT_TOOL_NAME,
    FILE_WRITE_TOOL_NAME,
    NOTEBOOK_EDIT_TOOL_NAME,
]
```

工具从 API 调用的 tool list 中移除，模型根本看不到这些工具的存在。

### 方案

在 `meta.yaml` 中为每个 Agent 定义 `disallowedTools`：

| Agent | disallowedTools | 理由 |
|-------|----------------|------|
| validator | `Edit, Write, NotebookEdit` | 只读验证，不修改代码 |
| cross-reviewer | `Edit, Write, NotebookEdit` | 只读审查，不修改代码 |
| spec-reviewer | `Edit, Write, NotebookEdit, Bash` | 只读审查，不执行命令 |
| architect | `Edit, Write, NotebookEdit, Bash` | 只读审查，不执行命令 |
| tester | — | 需要写测试用例和运行命令 |
| implementer | — | 需要写代码 |
| compile-debugger | — | 需要修改代码修复编译 |
| precision-debugger | — | 需要修改代码修复精度 |

这些约束通过 frontmatter 的 `disallowedTools` 字段声明，Claude Code 在代码层面执行（`resolveAgentTools()` 从工具列表中物理移除）。

---

## 模块 5：Dispatch 简化

### Claude Code 的做法

Claude Code **没有 dispatch template 文件**。父 Agent 直接传 prompt：

```typescript
promptMessages = [createUserMessage({ content: prompt })];  // 直接传，不查模板
```

### 问题

我们的情况更复杂——每个子 Agent 需要大量上下文变量（op_name、spec 路径、design 路径、PLATFORM_DIR、workspace_root 等）。完全去掉模板不现实。

### 方案

**取消独立的 dispatch-templates 目录**。将调度指令融入 workflow 文件。

当前结构：
```
references/
├── dispatch-templates.md          # 889 行模板集合
└── workflows/
    └── new_operator.md            # 流程步骤（引用 dispatch-templates.md）
```

新结构：
```
references/
└── workflows/
    └── new_operator.md            # 流程步骤 + 内嵌调度指令
```

在 `new_operator.md` 的每个 Step 中，直接包含调度示例：

```markdown
### Step 3a: Phase 1 实现

**调度**：
​```
Agent(subagent_type="fusion-ops-implementer", prompt="""
Task: 实现 {op_name} 的 Phase 1 骨架代码。
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- plan: output/{op_name}/implementation_plan.md
- PLATFORM_DIR: {PLATFORM_DIR}
- target_dir: {workspace_root}/{repo}/{category}/{op_name}/
- phase: 1
""")
​```

**完成判定**：
- 检查 `output/{op_name}/implement_report.json` 的 `status` 字段
- status == "success" → 进入编译验证
- status == "blocked" → 分析 blocked_reason，决定是否重调
```

**好处**：
1. 流程和调度指令在同一个文件中，MasterAgent 只需 Read 一个文件
2. 消除了"先读 workflow 找到 Step，再读 dispatch-templates 找模板"的两跳问题
3. 调度指令简化为 ~10 行（行为规则已在 Agent system prompt 中），不再是 200+ 行模板

---

## 模块 6：CLAUDE.md / agent.md 同步

### Claude Code 的做法

不存在同步需求。每个 Agent 是独立文件。

### 问题

CLAUDE.md（交互模式）和 agent.md（headless 模式）描述同一个 MasterAgent 角色，需要保持内容同步。

### 方案

**标记注释 + 构建脚本**（替代 V1 的 regex 方案）。

在 CLAUDE.md 中用标记注释包裹交互专属内容：

```markdown
<!-- INTERACTIVE_ONLY_BEGIN -->
**交互模式**：每个 Agent 完成后展示摘要，确认后再调用下一个。用户说"全自动"时连续调用。
<!-- INTERACTIVE_ONLY_END -->
```

`scripts/fusion_ops/build_agents.py` 同时负责生成 agent.md：

```python
def generate_agent_md(claude_md_path: Path, output_path: Path):
    content = claude_md_path.read_text()
    # 删除 INTERACTIVE_ONLY 标记块
    content = re.sub(
        r'<!-- INTERACTIVE_ONLY_BEGIN -->.*?<!-- INTERACTIVE_ONLY_END -->',
        '', content, flags=re.DOTALL
    )
    # 插入 headless 模式头部
    header = "<!-- Auto-generated from CLAUDE.md. Do not edit manually. -->\n"
    headless_note = "> **全自动模式**：..."
    content = header + content.replace("# Ascend C 算子开发多智能体系统",
        "# Ascend C 算子开发多智能体系统（Headless 模式）\n\n" + headless_note)
    output_path.write_text(content)
```

只做结构化的删除和替换，不做自然语言 regex 匹配。

---

## 模块 7：MasterAgent 调度行为准则

在 CLAUDE.md 的"关键规则"后新增：

```markdown
## 调度行为准则

### 调度前
- 确认目标平台和 kernel_mode 后才能调度
- 确认输入产物（spec.json / design.md / 代码）存在且非空

### 调度时
- 使用 subagent_type 调度：`Agent(subagent_type="fusion-ops-{name}", prompt="...")`
- Task prompt 只传任务上下文（文件路径、变量值），不传行为规则
- 每次调度前 Read 当前 Step 的 workflow 文件获取调度示例

### 子 Agent 返回后
- 检查输出文件是否存在且格式正确
- 读取 verdict/status 字段判断是否通过
- FAIL → 进入修复流程，不跳过
- 不替子 Agent 补全缺失输出

### 错误处理
- 子 Agent 报错 → 先分析错误类型，再决定重试或换策略
- 同一 Agent 同一任务最多重试 2 次
```

---

## 模块 8：Critical System Reminder（对标 criticalSystemReminder_EXPERIMENTAL）

### Claude Code 的做法

```typescript
// verificationAgent.ts:150-151
criticalSystemReminder_EXPERIMENTAL:
    'CRITICAL: This is a VERIFICATION-ONLY task. You CANNOT edit...'
```

这条消息在子 Agent 的**每轮对话**中注入，确保长上下文下不遗忘关键约束。

### 方案

在 `meta.yaml` 中为高风险 Agent 配置 critical reminder：

```yaml
validator:
  criticalSystemReminder: >
    CRITICAL: 这是只读验证任务。你不能修改算子源码、spec.json 或 design.md。
    所有验证结论必须附命令输出证据。最终以 VERDICT: PASS|FAIL|PARTIAL 结尾。

cross-reviewer:
  criticalSystemReminder: >
    CRITICAL: 这是只读审查任务。你不能修改任何文件。
    发现问题时报告，不要自行修复。

architect:
  criticalSystemReminder: >
    CRITICAL: 这是只读审查任务。你不能修改代码或系统配置。
    审查意见写入 reviews/ 目录的 JSON 文件。
```

> 注意：`criticalSystemReminder_EXPERIMENTAL` 是 Claude Code 的内置功能，通过 frontmatter 配置不一定生效（取决于 Claude Code 版本是否支持该字段在自定义 agent 上使用）。如果不支持，退而求其次在 Task prompt 末尾添加 reminder 文本。

---

## 实施范围

### 新增文件

| 路径 | 内容 |
|------|------|
| `agents/fusion-ops/_source/_shared/behavior.md` | 共享行为准则（~80 行）|
| `agents/fusion-ops/_source/_shared/discipline.md` | 共享纪律规则（~90 行）|
| `agents/fusion-ops/_source/_shared/resource-protocol.md` | 共享资源协议（~80 行）|
| `agents/fusion-ops/_source/{agent}/role.md` × 8 | 各 Agent 角色定义 |
| `agents/fusion-ops/_source/{agent}/workflow.md` × 8 | 各 Agent 核心工作流 |
| `agents/fusion-ops/_source/{agent}/output.md` × 8 | 各 Agent 输出规范 |
| `agents/fusion-ops/_source/{agent}/agent-discipline.md` × 8 | 各 Agent 特有纪律 |
| `agents/fusion-ops/_source/meta.yaml` | frontmatter 配置 |
| `.claude/agents/fusion-ops-*.md` × 8 | 构建输出（自动生成）|
| `scripts/fusion_ops/build_agents.py` | 构建脚本 |

### 修改文件

| 路径 | 变化 |
|------|------|
| `teams/ascendc-fusion-ops-team/CLAUDE.md` | 新增调度行为准则、添加标记注释 |
| `teams/ascendc-fusion-ops-team/agent.md` | 由脚本自动生成 |
| `references/workflows/new_operator.md` | 内嵌调度指令（替代 dispatch-templates 引用）|
| `references/workflows/modify_operator.md` | 同上 |

### 删除文件

| 路径 | 原因 |
|------|------|
| `references/dispatch-templates.md` | 调度指令融入 workflow 文件 |
| `agents/fusion-ops/architect.md` | 迁移到 _source/ + .claude/agents/ |
| `agents/fusion-ops/compile-debugger.md` | 同上 |
| `agents/fusion-ops/cross-reviewer.md` | 同上 |
| `agents/fusion-ops/spec-reviewer.md` | 同上 |
| `agents/fusion-ops/precision-debugger.md` | 同上 |
| `agents/fusion-ops/tester.md` | 同上 |
| `agents/fusion-ops/validator.md` | 同上 |
| `agents/fusion-ops/implementer/main.md` | 同上 |

### 不变的文件

- `agents/fusion-ops/implementer/910b.md`, `950-regbase.md`, `950-dag.md`, `dual-platform.md`, `pattern-*.md` — 条件模块，Agent 启动后按需 Read
- `references/workflows/*.md`（除调度指令嵌入外） — 工作流程逻辑不变
- `references/guidelines/*.md` — 指南不变
- `docs/knowledge/**` — 知识文件不变
- `scripts/fusion_ops/*.py`（除新增 build_agents.py 外） — 脚本不变

---

## 风险与缓解

| 风险 | 影响 | 缓解 |
|------|------|------|
| `.claude/agents/` 目录被 .gitignore 忽略 | 其他开发者 clone 后 Agent 不可用 | 确认 .gitignore 不排除该路径；CI 检查文件存在 |
| 构建步骤遗忘导致 .claude/agents/ 过时 | 子 Agent 行为不匹配最新源文件 | pre-commit hook 自动运行 build_agents.py；CI 校验一致性 |
| Agent 文件过大（共享内容 ~250 行 + 特有内容）| token 消耗增加 | 共享内容控制在 250 行以内；比 V1 的"prompt + 3 次 Read()" 实际上更省 token |
| disallowedTools 限制过严导致 Agent 无法完成任务 | 任务失败 | 先在 validator 和 architect 上试点，确认后推广 |
| subagent_type 注册的 Agent 名称与内置 Agent 冲突 | Agent 被覆盖 | 使用 `fusion-ops-` 前缀避免冲突 |
| criticalSystemReminder 字段不被自定义 Agent 支持 | 关键约束无法每轮注入 | 退而在 Task prompt 末尾手动附 reminder |
| 条件模块（910b.md 等）仍需 Read() | 与"零 Read"目标不完全一致 | 可接受：领域知识按需加载是合理的，区别于行为规则的加载 |

---

## 验证方案

### 1. 构建验证
- `build_agents.py` 输出后，diff 每个 `.claude/agents/fusion-ops-*.md` 确认 S1-S7 结构完整
- 验证 frontmatter 包含 name、description、disallowedTools
- 验证共享 section（S2-S4）内容在所有 Agent 间完全一致

### 2. 注册验证
- 在 Claude Code 中运行 `/agents` 或等效命令，确认 8 个 `fusion-ops-*` Agent 被正确加载
- 测试 `Agent(subagent_type="fusion-ops-validator", prompt="test")` 能正常启动

### 3. disallowedTools 验证
- 调度 validator，在 Task prompt 中要求它修改一个文件
- 预期：validator 无法调用 Edit/Write 工具（工具不在列表中）

### 4. 端到端验证
- 选一个算子（如 Abs），用新 prompt 体系走完 new_operator 全流程
- 重点关注：子 Agent 启动后是否立即能工作（不需要 Read 共享文件）
- 对比输出质量：如实汇报率、结构化证据率、API 准确性

### 5. 渐进验证里程碑
- **M1**：构建脚本 + validator（最简单的只读 Agent）— 验证注册 + disallowedTools
- **M2**：implementer（最复杂的 Agent）— 验证条件模块加载 + 全流程
- **M3**：全部 8 个 Agent — 全量验证
