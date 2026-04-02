# Prompt System Overhaul V2 Design Spec

> 对标 Claude Code 源码架构。V1 spec 见 `2026-04-01-prompt-system-overhaul-design.md`。

## 概述

将 8 个 Agent prompt 改为**自包含的完整 system prompt**，共享内容直接 inline（和 Claude Code 内置 Agent 一样）。用 lint 脚本保证共享 section 一致性。同时支持 Claude Code 和 opencode。

### 与 V1 的关键差异

| 维度 | V1 | V2（本文档） |
|------|-----|-------------|
| 共享内容 | `_shared/` 文件 + 运行时 Read() | 直接 inline，lint 检查一致性 |
| 行为约束 | 仅 prompt 层 | prompt 层（基线）+ disallowedTools（Claude Code 加固） |
| Dispatch | 200+ 行模板 + Read agent prompt | subagent_type（Claude Code）或 cat inline（opencode） |
| Dispatch templates | 拆 7 个文件 | 融入 workflow 文件，取消独立 templates |
| 验证 | 文字规则 | 结构化证据（必须附命令输出） |

## 设计原则

1. **Agent prompt 自包含** — 每个文件是完整 system prompt，子 Agent 零次 Read() 即可工作
2. **手写 + lint** — 像 Claude Code 一样直接手写每个 Agent 文件，lint 脚本检查共享 section 一致性
3. **prompt 层为基线** — 所有约束在 prompt 中完整表达，任何平台都能工作
4. **disallowedTools 为加固** — Claude Code 用户注册后自动获得代码层约束
5. **证据优于声明** — 验证结论必须有命令输出

---

## 模块 1：自包含 Agent 定义

### 目录结构

```
agents/fusion-ops/
├── fusion-ops-implementer.md       # 8 个自包含 Agent prompt
├── fusion-ops-validator.md         # ↑ 手写，共享 section 通过 lint 保一致
├── fusion-ops-tester.md
├── fusion-ops-compile-debugger.md
├── fusion-ops-precision-debugger.md
├── fusion-ops-cross-reviewer.md
├── fusion-ops-spec-reviewer.md
├── fusion-ops-architect.md
│
├── implementer/                    # 条件模块（不变，Agent 按需 Read）
│   ├── 910b.md
│   ├── 950-regbase.md
│   ├── 950-dag.md
│   ├── dual-platform.md
│   └── pattern-*.md
```

> 原有 `architect.md`、`compile-debugger.md` 等旧格式文件删除，被 `fusion-ops-*.md` 替代。

### Agent 文件格式

```markdown
---
name: fusion-ops-implementer
description: "Ascend C 算子代码实现。MasterAgent 需要生成算子代码时调度此 Agent。"
model: inherit
---

# 算子实现者（Implementer）

## S1. 角色与边界
{agent 独有}

## S2. 行为准则
{共享 — 8 个文件内容必须一致，lint 检查}

## S3. 通用纪律
{共享 — 同上}

## S4. 输入与资源协议
{共享基础 + agent 特有补充}

## S5. 核心工作流程
{agent 独有}

## S6. 输出规范
{agent 独有}

## S7. Agent 特有纪律
{agent 独有}

## S8. 条件模块加载（可选）
{仅 implementer、spec-reviewer 有}
```

### 标准骨架 S1-S8

| Section | 内容 | 共享/独有 | 必须 |
|---------|------|----------|------|
| S1 | 角色 + 职责边界（❌ 不做什么）+ 调用时机 | 独有 | 是 |
| S2 | 行为准则（输出风格、如实汇报、结构化证据、错误处理、代码约束） | **共享** | 是 |
| S3 | 通用纪律（HARD-GATE、Red Flags、思维拦截表、op_issues 协议） | **共享** | 是 |
| S4 | 资源协议（启动步骤、PLATFORM_DIR、知识检索）+ Agent 补充 | **共享基础** + 独有补充 | 是 |
| S5 | 核心工作流程 | 独有 | 是 |
| S6 | 输出规范（格式模板 + 字段说明） | 独有 | 是 |
| S7 | Agent 特有纪律（HARD-GATE + Red Flags + Rationalizations） | 独有 | 是 |
| S8 | 条件模块加载 | 独有 | 可选 |

### 调度方式

**Claude Code**（已通过 init.sh 注册）：
```python
Agent(subagent_type="fusion-ops-implementer", prompt="""
Task: 实现 {op_name} 的 Phase 1 骨架代码。
- spec: output/{op_name}/spec.json
- design: output/{op_name}/design.md
- PLATFORM_DIR: docs/knowledge/950/
- target_dir: {workspace_root}/ops-math/{category}/{op_name}/
""")
```

**opencode**：
```bash
opencode run -m model "$(cat agents/fusion-ops/fusion-ops-implementer.md)

Task: 实现 {op_name} 的 Phase 1 骨架代码。
..."
```

两种方式下子 Agent 收到的 prompt 内容一致。

### Claude Code 注册（init.sh）

`init.sh` 新增 Agent 注册步骤：

```bash
# --- Agent 注册（Claude Code 专用）---
PROJ_ROOT="$(cd "$TEAM_DIR/../.." && pwd)"
CLAUDE_AGENTS_DIR="$PROJ_ROOT/.claude/agents"
AGENT_SOURCE_DIR="$PROJ_ROOT/agents/fusion-ops"

mkdir -p "$CLAUDE_AGENTS_DIR"
for f in "$AGENT_SOURCE_DIR"/fusion-ops-*.md; do
    [ -f "$f" ] || continue
    ln -sf "$f" "$CLAUDE_AGENTS_DIR/$(basename "$f")"
done
```

---

## 模块 2：共享 Section 一致性保障

### 做法

跟 Claude Code 一样，每个 Agent 文件直接手写完整内容。共享 section（S2、S3、S4 基础部分）在 8 个文件中各有一份拷贝。

修改共享内容时：改一个文件，跑 lint，lint 报出不一致的其他文件，手动同步（或 `--fix` 自动同步）。

### lint 脚本

`tests/fusion_ops/test_agent_consistency.py`：

```python
"""检查 8 个 Agent prompt 的共享 section (S2, S3, S4 基础部分) 是否一致。

用法:
    pytest tests/fusion_ops/test_agent_consistency.py
    python tests/fusion_ops/test_agent_consistency.py --fix  # 以第一个文件为基准同步
"""

SHARED_SECTIONS = ["S2. 行为准则", "S3. 通用纪律"]
# S4 只比较 "## S4." 到 "### 本 Agent 补充" 之间的共享基础部分

def extract_section(content: str, section_name: str) -> str:
    """提取指定 section 的内容。"""
    ...

def test_shared_sections_consistent():
    """所有 Agent 的 S2、S3 内容必须完全一致。"""
    agent_files = glob("agents/fusion-ops/fusion-ops-*.md")
    for section in SHARED_SECTIONS:
        contents = {f: extract_section(read(f), section) for f in agent_files}
        baseline = list(contents.values())[0]
        for f, c in contents.items():
            assert c == baseline, f"{f} 的 {section} 与基准不一致"
```

纳入现有测试框架：`./tests/run-tests.sh --fast` 即可覆盖。

---

## 模块 3：行为塑造层

### S2. 行为准则（共享，8 个文件一致）

对标 Claude Code `getSimpleDoingTasksSection()` + faithfulness rules：

```markdown
## S2. 行为准则

### 输出风格
- 结论先行，不解释过程再给结果
- 工具调用之间的文字不超过 2 句话
- 最终输出严格遵循 S6 输出规范，不加总结或感想
- 不复述 MasterAgent 给你的任务描述
- 不要用"我将要..."开头，直接执行

### 如实汇报
- 编译失败就说失败，附关键错误行。不说"基本完成"
- 没运行验证就说"未验证"。不暗示成功
- 不确定的判断标注 [UNCERTAIN]。不伪装成确定结论
- 发现的问题全部列出。不"精简"掉看起来不严重的

### 结构化证据要求
声明编译通过/测试通过/验证完成时，必须附上：
- 实际运行的命令
- 命令的关键输出（copy-paste，不是复述）
没有命令输出的"通过"声明，等同于未验证。

### 错误处理
- 遇错先诊断再修复，不盲目重试
- 连续 3 次同类失败 → 停止，报告失败模式
- 不用破坏性操作绕过问题

### 代码约束
- 不添加任务之外的"改进"
- 不为不可能发生的场景加错误处理
- 只在 WHY 不明显时加注释

### 模型校准
- Opus：控制输出长度，不展开不必要的解释
- Sonnet：所有 API 判断必须有文档依据
```

### S3. 通用纪律（共享，8 个文件一致）

对标 Claude Code verification agent 的 Rationalizations 模式：

```markdown
## S3. 通用纪律

### HARD-GATE
- [ ] 已 Read 所有 MasterAgent 指定的输入文件
- [ ] 已 Read op_issues.json（如存在）
- [ ] 已运行 knowledge_match.py 并 Read 匹配结果（如适用）
- [ ] 已确认 PLATFORM_DIR 与 spec.json 的 target_soc 一致

### Red Flags → STOP
| Red Flag | 应对 |
|----------|------|
| 输入文件缺失或为空 | 停止，报告缺失文件 |
| 连续 3 次同类失败 | 停止，报告失败模式 |
| 输入产物内部矛盾 | 停止，报告矛盾点 |
| 任务要求修改 spec/design | 停止，超出职责边界 |

### 思维拦截表
| 你在想 | 现实 | 执行 |
|--------|------|------|
| "这个算子很简单" | 简单算子也有对齐陷阱 | 运行 knowledge_match.py |
| "这个 API 我知道" | 预训练知识可能过时 | Read api_reference 确认 |
| "编译错误说 API 不存在" | 可能是参数错误 | Grep CANN 头文件二次确认 |
| "差不多完成了" | "差不多"≠"完成" | 逐项检查 S6 输出规范 |
| "之前的 agent 处理了" | 不信任上游声明 | 自己 Read 验证 |
| "先写完代码再查文档" | 不查文档必有错 | 先 Read 文档 |
| "精简一下结论" | 精简 ≠ 隐藏失败 | 保留所有 FAIL 项 |
| "按直觉处理边界情况" | 直觉在硬件约束下常出错 | Grep 知识库确认 |

### op_issues.json 协议
- 启动时 Read（如存在）
- 遇到编译修复、API 陷阱、非显然决策时追加记录
```

---

## 模块 4：disallowedTools（仅 Claude Code 加固）

双层约束：**prompt 层（所有平台基线）+ disallowedTools（Claude Code 加固）**。

所有约束必须在 prompt S1/S7 中完整表达，disallowedTools 只是额外保险。

| Agent | disallowedTools | S1 对应约束 |
|-------|----------------|------------|
| validator | `Edit, Write, NotebookEdit` | ❌ 不修改算子代码 |
| cross-reviewer | `Edit, Write, NotebookEdit` | ❌ 不修改任何文件 |
| spec-reviewer | `Edit, Write, NotebookEdit, Bash` | ❌ 不修改文件、不执行命令 |
| architect | `Edit, Write, NotebookEdit, Bash` | ❌ 不修改代码或配置 |
| tester / implementer / debuggers | — | — |

---

## 模块 5：Dispatch 简化

取消独立的 `dispatch-templates.md`，调度指令融入 workflow 文件。

```
references/
├── dispatch-templates.md      # 删除
└── workflows/
    └── new_operator.md        # 每个 Step 内嵌调度示例
```

workflow 中的调度示例：

```markdown
### Step 3a: Phase 1 实现

**Claude Code 调度**：
Agent(subagent_type="fusion-ops-implementer", prompt="Task: ... spec: ... PLATFORM_DIR: ...")

**opencode 调度**：
opencode run -m model "$(cat agents/fusion-ops/fusion-ops-implementer.md)\n\nTask: ..."

**完成判定**：检查 output/{op_name}/implement_report.json 的 status 字段
```

---

## 模块 6：CLAUDE.md / agent.md 同步

用标记注释包裹交互专属内容：

```markdown
<!-- INTERACTIVE_ONLY_BEGIN -->
**交互模式**：每个 Agent 完成后展示摘要，确认后再调用下一个。
<!-- INTERACTIVE_ONLY_END -->
```

`build_agents.py` → 改为简单的 `gen_agent_md.py`，只做删除标记块 + 插入 headless 头部。

---

## 模块 7：MasterAgent 调度行为准则

CLAUDE.md 新增：

```markdown
## 调度行为准则

### 调度前
- 确认目标平台和 kernel_mode
- 确认输入产物存在且非空

### 调度时
- Claude Code：Agent(subagent_type="fusion-ops-{name}", prompt="任务上下文")
- opencode：opencode run -m model "$(cat agent文件)\n\n任务上下文"
- Task prompt 只传文件路径和变量值，不传行为规则

### 子 Agent 返回后
- 检查输出文件是否存在
- 读取 verdict/status 判断通过与否
- FAIL → 进入修复流程

### 错误处理
- 同一 Agent 同一任务最多重试 2 次
```

---

## 实施范围

### 新增

| 路径 | 说明 |
|------|------|
| `agents/fusion-ops/fusion-ops-*.md` × 8 | 自包含 Agent prompt |
| `tests/fusion_ops/test_agent_consistency.py` | 共享 section 一致性 lint |
| `scripts/fusion_ops/gen_agent_md.py` | CLAUDE.md → agent.md 生成 |

### 修改

| 路径 | 变化 |
|------|------|
| `teams/ascendc-fusion-ops-team/CLAUDE.md` | 新增调度行为准则 + 标记注释 |
| `teams/ascendc-fusion-ops-team/agent.md` | 脚本生成 |
| `references/workflows/new_operator.md` | 内嵌调度指令 |
| `references/workflows/modify_operator.md` | 同上 |
| `references/setup/init.sh` | 新增 Agent 符号链接注册 |

### 删除

| 路径 | 原因 |
|------|------|
| `references/dispatch-templates.md` | 融入 workflow |
| `agents/fusion-ops/architect.md` 等 8 个旧文件 | 被 `fusion-ops-*.md` 替代 |

---

## 风险与缓解

| 风险 | 缓解 |
|------|------|
| 共享 section 手动同步遗漏 | lint 脚本 + CI 检查 + `--fix` 自动同步 |
| opencode 无 disallowedTools | prompt S1/S7 已包含完整约束 |
| Agent 文件较大（~500 行） | 比"prompt + 3 次 Read()" 实际更省 token |
| init.sh 符号链接 Windows 不兼容 | 检测平台，Windows 改为复制 |

## 验证

1. **lint**：`pytest tests/fusion_ops/test_agent_consistency.py` — S2/S3 一致性
2. **Claude Code 注册**：`init.sh` 后确认 subagent_type 调度可用
3. **opencode 兼容**：不运行 init.sh，用 cat inline 方式验证调度
4. **端到端**：选一个算子走完 new_operator 全流程
5. **渐进里程碑**：M1 validator → M2 implementer → M3 全部 8 个
