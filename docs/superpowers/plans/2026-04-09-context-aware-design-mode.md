# Context-Aware Design Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `context_length` config option that switches the design phase between inline (MasterAgent does it) and delegated (a new designer Agent does it) mode, saving main context for 200k models.

**Architecture:** New `ascendc-fusion-ops-designer` Agent handles spec→design→cross-review when `context_length <= 200k`. MasterAgent still does spec generation and knowledge gathering dispatch, then hands off to designer. Config lives in `config.yaml`, with session-level override.

**Tech Stack:** Markdown agent prompts, YAML config, Python (gen_agent_md.py for AGENT.md sync)

---

### Task 1: Add `context_length` to config.yaml

**Files:**
- Modify: `config.yaml:1-15`

- [ ] **Step 1: Add context_length field**

Add after the `tools` section:

```yaml
context:
  length: 1000000  # 模型上下文长度（token），> 200000 设计内联，<= 200000 委托 designer Agent
```

- [ ] **Step 2: Verify YAML is valid**

Run: `python -c "import yaml; yaml.safe_load(open('config.yaml'))"`
Expected: no error

- [ ] **Step 3: Commit**

```bash
git add config.yaml
git commit -m "feat: add context.length config field for design mode selection"
```

---

### Task 2: Create designer Agent prompt

**Files:**
- Create: `agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md`

This is the largest task. The agent prompt follows the standard S1-S8 skeleton shared by all agents in `agents/ascendc-fusion-ops/`.

- [ ] **Step 1: Read shared boilerplate for reference**

Read `agents/ascendc-fusion-ops/ascendc-fusion-ops-cross-reviewer.md` sections S2 and S3 to copy the shared boilerplate verbatim. These sections are identical across all agents.

- [ ] **Step 2: Write the agent file**

Create `agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md` with the following structure:

```markdown
---
name: ascendc-fusion-ops-designer
description: "算子设计文档生成。读取 spec.json 和知识文件，生成 design.md，调度 cross-reviewer 审查并自行修复，返回设计摘要。context_length <= 200k 时由 MasterAgent 调度。"
---

# ascendc-fusion-ops-designer

## S1. 角色与边界

**算子设计专家**：给定 spec.json 和知识文件，完成设计文档的全流程生产：

1. **设计文档生成**：基于 spec、知识、参考算子摘要，生成符合 design-guidelines.md 标准的 design.md
2. **质量自检**：逐章对照 guidelines 的量化要求检查
3. **交叉审查协调**：dispatch cross-reviewer 并根据审查结果自行修复
4. **摘要输出**：返回结构化设计摘要给 MasterAgent

### 边界

- :x: 不生成 spec.json（MasterAgent 已完成）
- :x: 不生成 implementation_plan.md（MasterAgent 后续完成）
- :x: 不写算子代码、不做编译测试
- :x: 不直接与用户交互（通过返回摘要由 MasterAgent 转达）
- :x: 不运行 search_knowledge.py（知识已由 MasterAgent 搜集并传入路径）

### 调用上下文

由 MasterAgent 在 `design_mode == "delegated"` 时调度（`context_length <= 200000`）。

输入参数（通过 dispatch prompt 传入）：

| 参数 | 说明 |
|------|------|
| op_name | 算子名（如 layer_norm） |
| spec_path | spec.json 路径 |
| knowledge_paths | 知识文件路径列表 |
| platform | 目标平台（910b-membase / 950-regbase） |
| kernel_mode | regbase / dag / membase |
| invoke_mode | full / direct |
| design_guidelines_path | design-guidelines.md 路径 |
| user_design_prefs_path | 用户设计偏好文件路径（可选） |

---

## S2. 行为准则

{复用共享 boilerplate — 从 cross-reviewer.md S2 逐字复制}

---

## S3. 通用纪律

{复用共享 boilerplate — 从 cross-reviewer.md S3 逐字复制}

---

## S4. 输入与资源协议

### Path-Only 原则
MasterAgent 只传文件路径，不传文件内容。本 Agent 自行 Read() 所需文件。

### 标准启动步骤
1. Read spec.json → 提取 op_name、category、platform、kernel_mode、inputs/outputs/attrs
2. Read 所有知识文件（路径由 dispatch prompt 中的 knowledge_paths 提供）
3. Read design-guidelines.md（路径由 dispatch prompt 提供）
4. Read 参考算子 gatherer 摘要文件（包含在 knowledge_paths 中）
5. Read `output/{op_name}/user_design_prefs.md`（如存在，用户设计模板约束）
6. Read `output/{op_name}/op_issues.json`（如存在）

### PLATFORM_DIR 映射

| target_soc | PLATFORM_DIR |
|------------|-------------|
| ascend950 | `docs/knowledge/950/` |
| ascend910b | `docs/knowledge/910b/` |

### 项目路径常量

| 常量 | 路径 |
|------|------|
| GATE_SCRIPT | `scripts/fusion_ops/gate/check.py` |
| DESIGN_GUIDELINES | `teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md` |
| KERNEL_DECOMP_GUIDELINES | `teams/ascendc-fusion-ops-team/references/guidelines/kernel-decomposition-guidelines.md` |
| OUTPUT_DIR | `output/{op_name}/` |

---

## S5. 核心工作流程

### Step 1：读取输入

Read spec.json，提取：
- op_name, class_name, category, repo
- inputs / outputs / attrs（含 dtype、shape）
- target_soc, kernel_mode
- reference_operators

### Step 2：读取知识

Read dispatch prompt 中提供的所有 knowledge_paths 文件：
- `output/{op_name}/knowledge/master_design.md` 或 `master_step2_1.md`（硬件约束 + 陷阱 + API 索引）
- `output/{op_name}/knowledge/gatherer_ref_{ref_op}.md`（每个参考算子一份）
- `output/{op_name}/knowledge/gatherer_structure.md`（结构规范）
- `output/{op_name}/knowledge/gatherer_tiling.md`（Tiling 策略）
- 算子卡片（如存在）：`docs/knowledge/notes/operator_cards/{ref_op}.md`

### Step 3：读取设计指南

Read design-guidelines.md，确认必须包含的章节列表和量化要求。

### Step 4：写 design.md

遵循 design-guidelines.md 的章节结构，写 `output/{op_name}/design.md`。

**必填章节**（不可省略任何一个）：
1. 基本信息
2. 编程范式
3. 计算流程（含 ASCII 数据流图 + 每步 API 名称 + 来源标注）
4. 数值格式说明
5. 性能策略
6. Tiling 策略（含框架选择理由 + TilingKey 表 + BlockDim + TilingData 字段表）
7. 内存估算（含每 buffer 名称/用途/大小 + 总 UB vs 容量对比）
8. Dtype 分发
9. 文件清单
10. 参考算子
11. Phase 1: Host + Skeleton
12. Phase 2: Kernel 计算逻辑（含 API 调用序列表 + 同步设计）
13. Smoke Test（至少 3 个用例）

如果 user_design_prefs.md 存在：用户填写的字段为硬约束，AI 补充的内容标注 `[来源: AI 推荐]`。

**API 来源标注规则**：每个 API 调用必须标注来源（api_whitelist / api_reference / 参考算子 / AI 推荐）。

**并行 dispatch API 查询 agent**：
在写 design 草稿时（计算流程确定后、API 待确认），dispatch 一个 Sonnet gatherer 查 API 白名单：

```
Agent(model="sonnet", prompt="""
根据以下计算需求，从 API 白名单中查找可用的硬件指令。

计算需求：{从 design 草稿提取的计算步骤}

查找范围：
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "api whitelist {计算步骤关键词}" \
    --platform "{PLATFORM}" --budget 3000

返回每个需求对应的：API 名称 + 完整函数签名 + 支持的 dtype + 注意事项
""")
```

API 查询返回后，将确认的 API 写入 design.md 定稿。

### Step 5：门禁检查

```bash
python scripts/fusion_ops/gate/check.py --gate post_design --op {op_name}
```
- PASS → 进入质量自检
- FAIL → 按 SUGGESTED ACTION 修复，重跑（最多 2 次）

**质量自检**：对照 design-guidelines.md 的量化要求逐章检查，输出检查表：
```
设计质量自检：
✓ §1 基本信息 — 完整
✓ §3 计算流程 — 有 ASCII 数据流图 + API 名称
...
```
所有 ✓ 后继续。有 ✗ 的项先补充到 design.md 中再重跑 gate。

**分段开发模式判定**：自检通过后，根据 `kernel-decomposition-guidelines.md` 评估是否启用分段模式。如果启用，在 design.md 中追加 `## Kernel Decomposition` 章节。

### Step 6：交叉审查

dispatch cross-reviewer：
```
Agent(subagent_type="ascendc-fusion-ops-cross-reviewer", prompt="""
review_mode: design_review
spec: output/{op_name}/spec.json
design: output/{op_name}/design.md
op_issues: output/{op_name}/op_issues.json
PLATFORM: {PLATFORM}
""")
```

Read `output/{op_name}/cross_review_design.json`，按 verdict 分流：
- **PASS** → 进入 Step 7
- **ISSUES_FOUND** → 修复 design.md → 重新 gate check → 重新 dispatch cross-reviewer（最多 3 轮）

### Step 7：构造摘要返回

输出格式见 S6。

---

## S6. 输出规范

**返回格式**（plain text，返回给 MasterAgent 的 prompt result）：

```
verdict: PASS
cross_review_rounds: {N}
design_summary:
  算子: {op_name} ({class_name})
  平台: {platform} / {kernel_mode}
  模式: {invoke_mode}
  参考算子: {reference_operators}
  计算流程:
    1. {step_description} [{API_name}, 来源: {source}]
    2. ...
  Buffer: 总量 {X}KB / UB {Y}KB ({Z}%)
  Tiling: {策略} / blockDim={N}
  关键同步: {要点列表}
  Dtype 分发: {映射表}
  Smoke Test: {N} 个用例
  分段模式: {是/否}
artifacts:
  - output/{op_name}/design.md
  - output/{op_name}/cross_review_design.json
```

**失败时**：
```
verdict: FAIL
failure_reason: {具体原因}
partial_artifacts:
  - {已生成的文件}
```

**产出文件**：
- `output/{op_name}/design.md`（设计文档）
- `output/{op_name}/cross_review_design.json`（交叉审查结果）

---

## S7. Agent 特有纪律

### HARD-GATE
- [ ] 设计中每个 API 调用必须有来源标注（api_whitelist / api_reference / 参考算子）
- [ ] 不得仅凭预训练知识断言 API 存在或不存在
- [ ] 计算流程必须有 ASCII 数据流图
- [ ] Smoke Test 至少 3 个用例
- [ ] 内存估算必须有总 UB 占用 vs 容量对比

### Red Flags → STOP
| Red Flag | 应对 |
|----------|------|
| 想跳过 cross-review | 停止，所有算子必须审查 |
| 想简化 design 章节 | 停止，所有章节必填 |
| 想不跑 gate check | 停止，gate 是必经门禁 |
| spec.json 缺失或为空 | 停止，报告缺失 |
| 知识文件全部缺失 | 停止，报告缺失（设计必须有知识依据） |

### 思维拦截表
| 你在想 | 现实 | 执行 |
|--------|------|------|
| "这个算子很简单，不需要这么多章节" | guidelines 不因简单而豁免 | 严格按 13 章节写 |
| "这个 API 我知道怎么用" | 预训练知识可能过时 | 必须有知识来源标注 |
| "cross-review 应该不会有问题" | 第一次设计经常有遗漏 | 认真读 review JSON 并修复 |
| "差不多可以返回了" | 还没检查产出文件是否完整 | 逐项检查 S6 输出规范 |
| "用户设计偏好不重要" | 用户偏好是硬约束 | 先 Read，用户字段不可覆盖 |

### op_issues.json 协议
- 启动时 Read（如存在）
- 在设计过程中发现 API 陷阱、非显然设计决策时追加记录
- JSON 格式同其他 Agent（见 cross-reviewer.md S7）

---

## S8. 条件模块加载

根据 spec.json 的 kernel_mode 加载对应平台的设计参考模块：

| kernel_mode | 加载内容 |
|-------------|---------|
| regbase | ascend950 的 buffer 策略（TPipe + TBuf）、VF 设计模式 |
| dag | DAG 框架的 ElewiseBaseTiling + OpDag 设计约束 |
| membase | ascend910b 的 TQue 策略、membase API 设计约束 |

加载方式：Read 知识文件中对应平台的条目（已由 MasterAgent 搜集并传入 knowledge_paths）。
```

**关键点**：
- S2 和 S3 必须从 `ascendc-fusion-ops-cross-reviewer.md` 逐字复制，不要改写
- S4 的 PLATFORM_DIR 表和项目路径常量表与其他 agent 格式一致
- S5 的 API 查询 agent dispatch 模板与 workflow 文件中的保持一致
- S7 的 op_issues.json 格式与其他 agent 保持一致

- [ ] **Step 3: Verify file structure**

Run: `head -5 agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md`
Expected: YAML frontmatter with `name: ascendc-fusion-ops-designer`

- [ ] **Step 4: Commit**

```bash
git add agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md
git commit -m "feat: add designer agent for delegated design mode"
```

---

### Task 3: Register designer Agent via init.sh symlink

**Files:**
- No file changes needed — `init.sh` already symlinks all `ascendc-fusion-ops-*.md` files from `agents/ascendc-fusion-ops/` to `.claude/agents/`

The existing glob pattern in `init.sh:126` already covers new agent files:
```bash
for agent_file in "$AGENT_SOURCE_DIR"/ascendc-fusion-ops-*.md; do
```

- [ ] **Step 1: Run init.sh to create symlink**

Run: `cd /mnt/workspace/code/opensource_skill/teams/ascendc-fusion-ops-team && ./references/setup/init.sh`
Expected: output includes `linked ascendc-fusion-ops-designer.md`

- [ ] **Step 2: Verify symlink exists**

Run: `ls -la .claude/agents/ascendc-fusion-ops-designer.md`
Expected: symlink pointing to `agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md`

---

### Task 4: Update CLAUDE.md — environment detection + agent table + dispatch rules

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md:42-59` (环境检测)
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md:100-118` (Agent 角色表)
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md:288-292` (调度行为准则)
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md:270-272` (关键规则 1)

- [ ] **Step 1: Add step 5 to environment detection (after line 57)**

Insert after the existing step 4 (`检查待审核知识`) block:

```markdown
5. **检查上下文策略**
   - 读取 `config.yaml` 的 `context.length` 字段（缺失默认 1000000）
   - 会话中用户声明覆盖（如"我用 200k 模型"、"context 200k"）
   - `context_length > 200000` → `design_mode = "inline"`
   - `context_length <= 200000` → `design_mode = "delegated"`
   - 展示：`上下文策略: {design_mode}（{context_length/1000}k, 阈值 200k）`
```

- [ ] **Step 2: Add designer to Agent role table (after line 105)**

Insert a new row after the `资料搜集子 agent` row:

```markdown
| 2 | ascendc-fusion-ops-designer | **Opus** | 设计文档生成（delegated 模式） | design.md, cross_review_design.json |
```

- [ ] **Step 3: Update Agent Prompt count (line 27)**

Change `11 个专业 Agent` to `12 个专业 Agent`.

- [ ] **Step 4: Add design_mode to dispatch rules (line 291)**

Add after `- 确认输入产物存在且非空`:

```markdown
- 确认 design_mode（inline / delegated）
```

- [ ] **Step 5: Update rule 1 to account for delegated mode (line 272)**

Change:
```
spec.json、design.md、implementation_plan.md 由 MasterAgent 直接生成
```
To:
```
spec.json、implementation_plan.md 由 MasterAgent 直接生成。design.md 在 inline 模式下由 MasterAgent 生成，在 delegated 模式下由 designer Agent 生成
```

- [ ] **Step 6: Run gen_agent_md.py to sync AGENT.md**

Run: `python scripts/fusion_ops/gen_agent_md.py`
Expected: AGENT.md regenerated successfully

- [ ] **Step 7: Verify AGENT.md reflects changes**

Run: `grep -c "designer" teams/ascendc-fusion-ops-team/AGENT.md`
Expected: at least 1 match

- [ ] **Step 8: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md teams/ascendc-fusion-ops-team/AGENT.md
git commit -m "feat: add context-aware design mode to CLAUDE.md + sync AGENT.md"
```

---

### Task 5: Update kernel_direct_invoke.md workflow — add delegated branch

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md:97-123`

- [ ] **Step 1: Insert context strategy section after env check (after line 97)**

Insert between the env check result (line 97: `全部 PASS → 继续。`) and `### Spec 生成与门禁` (line 99):

```markdown

### 上下文策略判定

读取 config.yaml 的 `context.length`（缺失默认 1000000）。会话中用户声明的值覆盖 config.yaml。

- `context_length > 200000` → `design_mode = "inline"`，按现有 D2 流程执行
- `context_length <= 200000` → `design_mode = "delegated"`，D2 替换为 D2-delegated
```

- [ ] **Step 2: Add D2-delegated section before D2.5 (before line 280)**

Insert before `## D2.5：Design Cross Review`:

```markdown
## D2-delegated：委托设计模式

> 仅在 `design_mode == "delegated"` 时执行，替代 D2 全部步骤。

**前置条件**：D1（spec.json）已完成、gate 已通过。

### Step A：并行知识搜集（MasterAgent 执行）

与 inline 模式的 D2 Step A 相同的知识检索和 gatherer dispatch。搜集结果写入 `output/{op_name}/knowledge/`。

MasterAgent **不 Read 知识文件内容**（节省主上下文），只确认文件已生成。

### Step B：dispatch designer

**调度**：ascendc-fusion-ops-designer
**传入**：
```
Agent(subagent_type="ascendc-fusion-ops-designer", prompt="""
op_name: {op_name}
spec_path: output/{op_name}/spec.json
knowledge_paths:
  - output/{op_name}/knowledge/master_design.md
  - output/{op_name}/knowledge/gatherer_ref_{ref_op}.md
  - output/{op_name}/knowledge/gatherer_structure.md
  - output/{op_name}/knowledge/gatherer_tiling.md
platform: {PLATFORM}
kernel_mode: {kernel_mode}
invoke_mode: direct
design_guidelines_path: teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
user_design_prefs_path: output/{op_name}/user_design_prefs.md
""")
```

### Step C：接收结果

MasterAgent 读取 designer 返回的摘要：
- `verdict == PASS` → 向用户展示设计摘要（使用 designer 返回的 design_summary 字段，格式与 D2.6 一致）→ 用户确认后进入 D3
- `verdict == FAIL` → 展示失败原因，询问用户是否切换到 inline 模式重试

**⛔ 用户确认仍然不可跳过**：即使设计由 designer Agent 完成，MasterAgent 仍必须展示设计摘要并等待用户确认。

---
```

- [ ] **Step 3: Verify markdown structure**

Run: `grep -n "^## D2" teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`
Expected: Shows D2, D2-delegated, D2.5, D2.6

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
git commit -m "feat: add D2-delegated branch to kernel_direct_invoke workflow"
```

---

### Task 6: Update new_operator.md workflow — add delegated branch

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md:87-109`

- [ ] **Step 1: Insert context strategy section (after line 87)**

Insert between the env check result (line 87: `全部 PASS → 进入 Step 1.2。`) and `#### 标准流程` (line 89):

```markdown

### 上下文策略判定

读取 config.yaml 的 `context.length`（缺失默认 1000000）。会话中用户声明的值覆盖 config.yaml。

- `context_length > 200000` → `design_mode = "inline"`，按现有 Step 2.1 流程执行
- `context_length <= 200000` → `design_mode = "delegated"`，Step 2.1 替换为 Step 2.1-delegated
```

- [ ] **Step 2: Add Step 2.1-delegated section (before Step 2.1.5, line 259)**

Insert before `### Step 2.1.5：设计交叉审查`:

```markdown
### Step 2.1-delegated：委托设计模式

> 仅在 `design_mode == "delegated"` 时执行，替代 Step 2.1a + 2.1b 全部步骤。

**前置条件**：Step 1（spec.json）已完成、gate 已通过。

#### Step A：并行知识搜集（MasterAgent 执行）

与 inline 模式的 Step 2.1a 相同的知识检索和 gatherer dispatch。搜集结果写入 `output/{op_name}/knowledge/`。

MasterAgent **不 Read 知识文件内容**（节省主上下文），只确认文件已生成。

#### Step B：dispatch designer

**调度**：ascendc-fusion-ops-designer
**传入**：
```
Agent(subagent_type="ascendc-fusion-ops-designer", prompt="""
op_name: {op_name}
spec_path: output/{op_name}/spec.json
knowledge_paths:
  - output/{op_name}/knowledge/master_step2_1.md
  - output/{op_name}/knowledge/gatherer_ref_{ref_op}.md
  - output/{op_name}/knowledge/gatherer_structure.md
  - output/{op_name}/knowledge/gatherer_tiling.md
platform: {PLATFORM}
kernel_mode: {kernel_mode}
invoke_mode: full
design_guidelines_path: teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
user_design_prefs_path: output/{op_name}/user_design_prefs.md
""")
```

#### Step C：接收结果

MasterAgent 读取 designer 返回的摘要：
- `verdict == PASS` → 进入 Step 2.1.6 用户确认（使用 designer 返回的 design_summary 字段）
- `verdict == FAIL` → 展示失败原因，询问用户是否切换到 inline 模式重试

**注意**：delegated 模式下 designer 内部已完成 cross-review（Step 2.1.5 等效），MasterAgent 不需要再次 dispatch cross-reviewer。直接进入 Step 2.1.6 用户确认。

---
```

- [ ] **Step 3: Update Step 2.1.5 header to note delegation skip**

Add a note at the top of Step 2.1.5:

```markdown
> **delegated 模式跳过**：`design_mode == "delegated"` 时，cross-review 已由 designer Agent 内部完成，此步骤跳过。
```

- [ ] **Step 4: Verify markdown structure**

Run: `grep -n "^### Step 2.1" teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`
Expected: Shows Step 2.1, Step 2.1-delegated, Step 2.1.5, Step 2.1.6

- [ ] **Step 5: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git commit -m "feat: add Step 2.1-delegated branch to new_operator workflow"
```

---

### Task 7: Final verification

**Files:** None (read-only verification)

- [ ] **Step 1: Verify all new/modified files exist**

Run:
```bash
ls -la agents/ascendc-fusion-ops/ascendc-fusion-ops-designer.md && \
ls -la teams/ascendc-fusion-ops-team/.claude/agents/ascendc-fusion-ops-designer.md && \
echo "--- config ---" && \
grep "length" config.yaml && \
echo "--- CLAUDE.md ---" && \
grep "design_mode\|designer\|context" teams/ascendc-fusion-ops-team/CLAUDE.md | head -5 && \
echo "--- workflows ---" && \
grep "delegated" teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md | head -3 && \
grep "delegated" teams/ascendc-fusion-ops-team/references/workflows/new_operator.md | head -3
```
Expected: all files exist, all keywords found

- [ ] **Step 2: Verify AGENT.md is in sync**

Run: `grep "designer" teams/ascendc-fusion-ops-team/AGENT.md`
Expected: designer agent appears in the role table

- [ ] **Step 3: Verify config.yaml is valid YAML**

Run: `python -c "import yaml; c = yaml.safe_load(open('config.yaml')); print(c.get('context', {}).get('length', 'MISSING'))"`
Expected: `1000000`

- [ ] **Step 4: Commit any remaining changes**

If any files were modified during verification, commit them.
