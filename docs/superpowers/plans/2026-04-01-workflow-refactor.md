# Workflow 职责重构 + 并行化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor ascendc-fusion-ops-team workflow: MasterAgent directly handles requirements/design/planning, sub-agents only for execution (code, debug, review). Add parallel dispatch for source reading and reviews.

**Architecture:** Move agent prompt files to guidelines/, rewrite workflow steps, update all references across ~30 files. Pure markdown/python editing, no new functionality.

**Tech Stack:** Markdown, Python, Bash (grep verification)

**Spec:** `docs/superpowers/specs/2026-04-01-workflow-refactor-design.md`

---

### Task 1: Create guidelines files from agent prompts

Extract rules from the three agent prompts into new guidelines files. These become MasterAgent's reference docs.

**Files:**
- Read: `agents/ascendc-fusion-ops/requirements-analyst.md`
- Read: `agents/ascendc-fusion-ops/designer.md`
- Read: `agents/ascendc-fusion-ops/plan-writer.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/guidelines/design-guidelines.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md`

- [ ] **Step 1: Read requirements-analyst.md and create spec-guidelines.md**

Extract from requirements-analyst.md:
- spec.json 完整字段定义表（所有字段名、类型、是否必填、说明）
- dtype 验证规则
- reference_operators 选择规则
- reference_algorithm_cards / reference_template_card 字段规则
- 融合算子识别规则（component → reference_algorithm_cards）
- 算子目录匹配逻辑
- 复杂度分级规则

Write to `teams/ascendc-ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md`. 开头说明：这是主 agent 生成 spec.json 时的参考指南。

- [ ] **Step 2: Read designer.md and create design-guidelines.md**

Extract from designer.md:
- 设计文档必须包含的章节列表
- 融合算子知识加载规则（算法卡片、模板卡片、参考算子）
- 平台知识文件选择规则（regbase → 950/regbase/*, membase → 910b/*）
- TilingData 设计规则
- Kernel 计算流程设计规则
- TilingKey 编码规则
- 数值稳定性分析要求
- 文件清单生成规则

Write to `teams/ascendc-ascendc-fusion-ops-team/references/guidelines/design-guidelines.md`.

- [ ] **Step 3: Read plan-writer.md and create planning-guidelines.md**

Extract from plan-writer.md:
- Phase 拆分规则（Phase 1: Host + Skeleton, Phase 2: Kernel）
- Task 原子性要求
- Task 描述格式
- 依赖关系标注规则
- plan_progress.json 格式

Write to `teams/ascendc-ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md`.

- [ ] **Step 4: Commit**

```bash
cd /mnt/workspace/code/opensource_skill
git add teams/ascendc-ascendc-fusion-ops-team/references/guidelines/
git commit -m "feat: create guidelines files extracted from agent prompts"
```

---

### Task 2: Delete old agent prompt files

**Files:**
- Delete: `agents/ascendc-fusion-ops/requirements-analyst.md`
- Delete: `agents/ascendc-fusion-ops/designer.md`
- Delete: `agents/ascendc-fusion-ops/plan-writer.md`

- [ ] **Step 1: Delete files**

```bash
cd /mnt/workspace/code/opensource_skill
rm agents/ascendc-fusion-ops/requirements-analyst.md
rm agents/ascendc-fusion-ops/designer.md
rm agents/ascendc-fusion-ops/plan-writer.md
```

- [ ] **Step 2: Commit**

```bash
git add -A
git commit -m "chore: remove agent prompts replaced by guidelines (designer, requirements-analyst, plan-writer)"
```

---

### Task 3: Rewrite new_operator.md workflow

The biggest change. Rewrite Steps 1, 2.1, 2.5 for MasterAgent direct execution, add parallel dispatch for source reading and reviews.

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/references/workflows/new_operator.md`

- [ ] **Step 1: Read current new_operator.md fully**

- [ ] **Step 2: Rewrite Step 1 (需求分析)**

Replace Steps 1.1-1.4 (dispatch requirements_analyst twice) with:

```markdown
### Step 1：需求分析 — MasterAgent 直接执行

主 agent Read("teams/ascendc-ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md")，按其规则执行。

#### 快速通道
（保留现有快速通道内容不变）

#### 标准流程
如果用户需求信息不完整：
1. 向用户收集关键信息（平台、接口、公式等）
2. 主 agent 直接生成 spec.json（不 dispatch 子 agent）
3. 门禁检查：python scripts/fusion_ops/gate/check.py --gate post_spec --op {op_name}
4. 展示 spec 概要给用户确认
```

- [ ] **Step 3: Rewrite Step 2.1 (设计)**

Replace dispatch designer with:

```markdown
### Step 2.1：算子设计 — MasterAgent 直接执行

主 agent Read("teams/ascendc-ascendc-fusion-ops-team/references/guidelines/design-guidelines.md")，按其规则执行。

#### 2.1a 资料搜集

**主 agent 直接 Read（卡片已是精炼摘要）：**
- N 张算法卡片: docs/knowledge/operator_cards/algorithms/{name}.md（reference_algorithm_cards 有多少读多少）
- 1 张模板卡片: docs/knowledge/operator_cards/templates/{reference_template_card}.md
- 无算法卡片时：主 agent 去 ops-* 读源码按 TEMPLATE.md 生成卡片

**并行 dispatch M+4 个子 agent（一条消息全部 dispatch）：**
- 子 agent 1..M → 读参考算子源码（每个 reference_operators 一个，用"参考算子源码阅读"模板）
- 子 agent P1 → 读平台硬件与 API 约束（hardware_spec + api_whitelist + api_reference）
- 子 agent P2 → 读 Pitfalls 经验文档（5 个 pitfalls_*.md，按当前算子筛选相关条目）
- 子 agent P3 → 读算子结构规范（op_structure_guide + coding_conventions + cmake_conventions）
- 子 agent P4 → 读 Tiling 策略（tiling_strategies + 匹配的 tiling_pattern_*）

#### 2.1b 设计

全部子 agent 返回后，主 agent 汇总卡片 + 全部摘要 → 写 design.md → output/{op_name}/design.md

门禁检查：python scripts/fusion_ops/gate/check.py --gate post_design --op {op_name}
展示设计摘要给用户确认。
```

- [ ] **Step 4: Rewrite Step 2.5 (实施计划)**

Replace dispatch plan_writer with:

```markdown
### Step 2.5：实施计划 — MasterAgent 直接执行

主 agent Read("teams/ascendc-ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md")，按其规则执行。
直接写 implementation_plan.md → output/{op_name}/implementation_plan.md
门禁检查：python scripts/fusion_ops/gate/check.py --gate post_plan --op {op_name}
展示计划摘要给用户确认。
```

- [ ] **Step 5: Rewrite Step 2.1.5 + 3.1c + 3.2 (审查并行化)**

将串行审查改为并行：

```markdown
### Step 3.1c + 3.2：代码审查 — 并行 dispatch

代码编译通过后，并行 dispatch 三个审查子 agent：
  - cross_reviewer（设计一致性）
  - spec_reviewer（规格合规）
  - validator（静态检查）

全部返回后，主 agent 汇总：
  优先级：spec_reviewer critical > cross_reviewer error > validator warning
  有问题 → dispatch implementer 修复 → 重新并行审查（最多 3 轮）
```

- [ ] **Step 6: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/references/workflows/new_operator.md
git commit -m "refactor: rewrite new_operator workflow - MasterAgent direct execution + parallel dispatch"
```

---

### Task 4: Update CLAUDE.md and agent.md

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md`
- Modify: `teams/ascendc-ascendc-fusion-ops-team/agent.md`

- [ ] **Step 1: Update CLAUDE.md agent role table**

Remove rows for requirements_analyst, designer, plan_writer. Add row for 参考算子源码阅读:

```
| # | Agent | 模型 | 角色 | 输出 |
|---|-------|------|------|------|
| — | MasterAgent | Opus | 需求分析 + 设计 + 计划 | spec.json, design.md, implementation_plan.md |
| 1 | 参考算子源码阅读 | Sonnet | 读参考算子源码 | 关键代码摘要（并行） |
| 2 | implementer | **Opus** | 代码生成 | 写入 ops-* 仓库 |
| ... (其余不变) |
```

- [ ] **Step 2: Delete "MasterAgent 禁止直接生成产物" rule**

In CLAUDE.md, find and remove the rule around line 209 that says MasterAgent must dispatch sub-agents for spec.json/design.md. Replace with:

```
**MasterAgent 直接负责**：spec.json、design.md、implementation_plan.md 由 MasterAgent 直接生成（参考 guidelines/ 下的执行指南）。代码编写和调试通过 dispatch 子 agent 完成。
```

- [ ] **Step 3: Apply same changes to agent.md**

Read agent.md, apply the same role table and rule changes.

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md teams/ascendc-ascendc-fusion-ops-team/agent.md
git commit -m "refactor: update CLAUDE.md/agent.md - MasterAgent direct execution roles"
```

---

### Task 5: Update dispatch-templates.md

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md`

- [ ] **Step 1: Read dispatch-templates.md fully**

- [ ] **Step 2: Remove dispatch templates for deleted agents**

Delete these template sections:
- Step 1a (requirements_analyst - Ambiguity Detection): ~lines 24-49
- Step 1c (requirements_analyst - Spec Generation): ~lines 53-83
- Step 2 (designer - Architecture Design): ~lines 102-164
- Step 2.5 (plan_writer - Implementation Planning): ~lines 168-210

Also remove any other sections that Read() the deleted agent files:
- Lines referencing `Read("agents/ascendc-fusion-ops/requirements-analyst.md")`
- Lines referencing `Read("agents/ascendc-fusion-ops/designer.md")`
- Lines referencing `Read("agents/ascendc-fusion-ops/plan-writer.md")`

- [ ] **Step 3: Add 5 new dispatch templates for parallel resource reading**

Add these new template sections (exact content in spec § 新增的 dispatch 模板):
1. **参考算子源码阅读模板**（per reference_operator）
2. **平台硬件与 API 约束阅读模板**
3. **Pitfalls 经验文档阅读模板**
4. **算子结构规范阅读模板**
5. **Tiling 策略阅读模板**

Each template specifies: which files to read, what to extract, return format.

- [ ] **Step 4: Mark review templates as parallelizable**

At the cross_reviewer, spec_reviewer, and validator dispatch template sections, add a note:

```
> **并行 dispatch**：本模板与 cross_reviewer / spec_reviewer / validator 可在同一条消息中并行 dispatch。
```

- [ ] **Step 5: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md
git commit -m "refactor: update dispatch-templates - remove old agent templates, add source reader template"
```

---

### Task 6: Update modify_operator.md workflow

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/references/workflows/modify_operator.md`

- [ ] **Step 1: Read modify_operator.md**

- [ ] **Step 2: Update Step 1 and Step 2.1**

Same pattern as new_operator.md:
- Step 1: replace dispatch requirements_analyst → MasterAgent Read spec-guidelines + 直接执行
- Step 2.1: replace dispatch designer → MasterAgent Read design-guidelines + 并行读参考算子 + 直接写 design.md
- Step 2.5: replace dispatch plan_writer → MasterAgent Read planning-guidelines + 直接写

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/references/workflows/modify_operator.md
git commit -m "refactor: update modify_operator workflow - MasterAgent direct execution"
```

---

### Task 7: Update remaining agent prompt files

Fix references to deleted agents in the agent prompts that are kept.

**Files:**
- Modify: `agents/ascendc-fusion-ops/cross-reviewer.md` (line 67, 236)
- Modify: `agents/ascendc-fusion-ops/implementer/main.md` (lines 631, 675)
- Modify: `agents/ascendc-fusion-ops/precision-debugger.md` (lines 374, 376, 395)
- Modify: `agents/ascendc-fusion-ops/compile-debugger.md` (line 329)

- [ ] **Step 1: Update cross-reviewer.md**

- Remove reference to "plan_writer" timing (line 67)
- Change code modification notes referencing "designer" (line 236) → "MasterAgent"

- [ ] **Step 2: Update implementer/main.md**

- Line 631: "回退 designer" → "回退 MasterAgent 重新设计"
- Line 675: Same pattern

- [ ] **Step 3: Update precision-debugger.md**

- Lines 374, 376: Escalation to "designer" / "requirements_analyst" → "MasterAgent"
- Line 395: scope limitation referencing "designer" → "MasterAgent"

- [ ] **Step 4: Update compile-debugger.md**

- Line 329: "re-running designer/implementer" → "MasterAgent 重新设计 / re-dispatch implementer"

- [ ] **Step 5: Commit**

```bash
git add agents/ascendc-fusion-ops/
git commit -m "refactor: update agent prompts - replace designer/req_analyst/plan_writer refs with MasterAgent"
```

---

### Task 8: Update Python scripts

**Files:**
- Modify: `scripts/fusion_ops/knowledge_match.py` (lines 36, 41)
- Modify: `scripts/fusion_ops/gate/check.py` (lines 69, 107, 168)
- Modify: `scripts/fusion_ops/generate/pipeline.py` (lines 378, 418)
- Modify: `scripts/fusion_ops/generate/expected_inputs.py` (lines 37, 41)
- Modify: `scripts/fusion_ops/experiment/optimizer.py` (lines 274-275)

- [ ] **Step 1: Update knowledge_match.py**

Remove agent name mappings for "designer" (line 36) and "requirements_analyst" (line 41). Either remove these entries or replace with "master_agent".

- [ ] **Step 2: Update gate/check.py**

Change SUGGESTED ACTION messages:
- Line 69: "re-dispatch requirements_analyst" → "MasterAgent 重新执行 Step 1（需求分析）"
- Line 107: "re-dispatch designer" → "MasterAgent 重新执行 Step 2.1（设计）"
- Line 168: "re-dispatch plan_writer" → "MasterAgent 重新执行 Step 2.5（计划）"

- [ ] **Step 3: Update generate/pipeline.py**

- Line 378: Remove `Read("agents/ascendc-fusion-ops/requirements-analyst.md")` call
- Line 418: Remove `Read("agents/ascendc-fusion-ops/designer.md")` call

Replace with reads to the new guidelines files if needed, or remove entirely.

- [ ] **Step 4: Update generate/expected_inputs.py**

- Lines 37, 41: Remove ExpectedInput entries for deleted agent prompt files

- [ ] **Step 5: Update experiment/optimizer.py**

- Lines 274-275: Update comment references from agent prompt paths to guidelines paths

- [ ] **Step 6: Commit**

```bash
git add scripts/fusion_ops/
git commit -m "refactor: update Python scripts - replace deleted agent references"
```

---

### Task 9: Update documentation files

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/ARCHITECTURE.md`
- Modify: `teams/ascendc-ascendc-fusion-ops-team/README.md`

- [ ] **Step 1: Update ARCHITECTURE.md**

- Update agent table (lines 270-272): Remove requirements_analyst, designer, plan_writer rows. Add MasterAgent row and 参考算子源码阅读 row.
- Update mermaid flowchart (line 290+): Remove RA, DS, PW nodes. Replace with single "MasterAgent" node for spec+design+plan.
- Update artifact mapping table (lines 398-400): Update producer column.

- [ ] **Step 2: Update README.md**

- Update directory listing (lines 30-32): Remove deleted agent files
- Update agent table (lines 118-119): Remove deleted agents, add MasterAgent capabilities
- Update workflow descriptions (lines 141-149): Reflect new flow

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/ARCHITECTURE.md teams/ascendc-ascendc-fusion-ops-team/README.md
git commit -m "docs: update ARCHITECTURE.md and README.md for workflow refactor"
```

---

### Task 10: Update knowledge file @agents tags

**Files:**
- Modify: ~20 files in `docs/knowledge/` with `@agents:` tags

- [ ] **Step 1: Bulk replace @agents tags**

```bash
cd /mnt/workspace/code/opensource_skill
# Replace designer → master_agent in @agents tags
find docs/knowledge -name "*.md" -exec sed -i 's/@agents:\(.*\)designer/@agents:\1master_agent/g' {} +
# Replace req_analyst → master_agent
find docs/knowledge -name "*.md" -exec sed -i 's/@agents:\(.*\)req_analyst/@agents:\1master_agent/g' {} +
# Replace plan_writer → remove (or master_agent)
find docs/knowledge -name "*.md" -exec sed -i 's/@agents:\(.*\)plan_writer/@agents:\1master_agent/g' {} +
# Deduplicate master_agent if it appears twice
find docs/knowledge -name "*.md" -exec sed -i 's/master_agent,\s*master_agent/master_agent/g' {} +
```

- [ ] **Step 2: Verify**

```bash
grep -rn "designer\|req_analyst\|plan_writer" docs/knowledge/ --include="*.md" | grep "@agents"
```
Expected: no matches.

- [ ] **Step 3: Commit**

```bash
git add docs/knowledge/
git commit -m "refactor: update @agents tags in knowledge files - replace deleted agents with master_agent"
```

---

### Task 11: Update test files

**Files:**
- Modify: `tests/fusion_ops/test_knowledge_match.py` (lines 55-59)

- [ ] **Step 1: Update test**

Change test case from `agent="designer"` to `agent="master_agent"` or remove the agent-specific test if no longer relevant.

- [ ] **Step 2: Commit**

```bash
git add tests/
git commit -m "refactor: update tests for workflow refactor"
```

---

### Task 12: Final verification

- [ ] **Step 1: Check no remaining references to deleted agents**

```bash
cd /mnt/workspace/code/opensource_skill
echo "=== requirements_analyst ==="
grep -rn "requirements_analyst\|requirements-analyst" --include="*.md" --include="*.py" . | grep -v ".git/" | grep -v "docs/superpowers/" | grep -v "output/" | grep -v "guidelines/"

echo "=== designer (as agent dispatch) ==="
grep -rn "dispatch.*designer\|Read.*designer\.md\|agents/ascendc-fusion-ops/designer" --include="*.md" --include="*.py" . | grep -v ".git/" | grep -v "docs/superpowers/" | grep -v "output/"

echo "=== plan_writer ==="
grep -rn "plan_writer\|plan-writer\.md" --include="*.md" --include="*.py" . | grep -v ".git/" | grep -v "docs/superpowers/" | grep -v "output/" | grep -v "guidelines/"

echo "=== deleted file references ==="
grep -rn "agents/ascendc-fusion-ops/requirements-analyst\|agents/ascendc-fusion-ops/designer\|agents/ascendc-fusion-ops/plan-writer" --include="*.md" --include="*.py" . | grep -v ".git/" | grep -v "docs/superpowers/"
```

Expected: no matches (some general uses of "designer" as a word are OK, but no dispatch/Read references).

- [ ] **Step 2: Verify guidelines files exist**

```bash
ls -la teams/ascendc-ascendc-fusion-ops-team/references/guidelines/
```
Expected: spec-guidelines.md, design-guidelines.md, planning-guidelines.md

- [ ] **Step 3: Verify deleted files are gone**

```bash
ls agents/ascendc-fusion-ops/designer.md agents/ascendc-fusion-ops/requirements-analyst.md agents/ascendc-fusion-ops/plan-writer.md 2>&1
```
Expected: "No such file or directory" for all three.

- [ ] **Step 4: Verify remaining agent files**

```bash
ls agents/ascendc-fusion-ops/
ls agents/ascendc-fusion-ops/implementer/
```
Expected: architect.md, compile-debugger.md, cross-reviewer.md, implementer/, precision-debugger.md, spec-reviewer.md, tester.md, validator.md + implementer subdirectory.

- [ ] **Step 5: Final commit if fixes needed**

```bash
git status
git diff --cached --quiet && git diff --quiet || (git add -A && git commit -m "fix: final workflow refactor verification fixes")
```
