# Notes → Skills Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace self-built `docs/knowledge/notes/` system with references to existing `skills/*/references/` on the PR branch, reducing file count by ~76%.

**Architecture:** Work in a git worktree on `pr/ascendc-fusion-ops`. Delete knowledge notes/toolchain, move 21 irreplaceable files to `references/`, rewrite CLAUDE.md + workflows + agent prompts to reference skills instead of notes.

**Tech Stack:** Git worktree, bash, text editing

**Important:** All work happens in `/tmp/pr-trim` worktree on branch `pr/ascendc-fusion-ops`. Master is untouched.

---

### Task 1: Set Up Worktree

**Files:**
- Create: `/tmp/pr-trim` (git worktree)

- [ ] **Step 1: Create worktree for PR branch**

```bash
cd /mnt/workspace/code/opensource_skill
git worktree add /tmp/pr-trim pr/ascendc-fusion-ops
```

- [ ] **Step 2: Verify starting state**

```bash
cd /tmp/pr-trim
git log --oneline -3
ls docs/knowledge/notes/ | wc -l
```
Expected: PR branch checked out, `docs/knowledge/notes/` exists with subdirectories.

---

### Task 2: Move Irreplaceable Files to `references/`

**Files:**
- Move: `docs/knowledge/notes/api_reference/` → `teams/ascendc-fusion-ops-team/references/api_reference/`
- Move: `docs/knowledge/notes/conventions/` → `teams/ascendc-fusion-ops-team/references/conventions/`
- Move: `docs/knowledge/notes/operator_cards/` → `teams/ascendc-fusion-ops-team/references/operator_cards/`
- Move: `docs/knowledge/notes/process/` → `teams/ascendc-fusion-ops-team/references/process/`

- [ ] **Step 1: Move api_reference (9 files)**

```bash
cd /tmp/pr-trim
mkdir -p teams/ascendc-fusion-ops-team/references/api_reference/950
mkdir -p teams/ascendc-fusion-ops-team/references/api_reference/910b
cp docs/knowledge/notes/api_reference/950/*.md teams/ascendc-fusion-ops-team/references/api_reference/950/
cp docs/knowledge/notes/api_reference/910b/*.md teams/ascendc-fusion-ops-team/references/api_reference/910b/
```

- [ ] **Step 2: Move conventions (8 files)**

```bash
mkdir -p teams/ascendc-fusion-ops-team/references/conventions/950
mkdir -p teams/ascendc-fusion-ops-team/references/conventions/910b
mkdir -p teams/ascendc-fusion-ops-team/references/conventions/common
cp docs/knowledge/notes/conventions/950/*.md teams/ascendc-fusion-ops-team/references/conventions/950/
cp docs/knowledge/notes/conventions/910b/*.md teams/ascendc-fusion-ops-team/references/conventions/910b/
cp docs/knowledge/notes/conventions/common/*.md teams/ascendc-fusion-ops-team/references/conventions/common/
```

- [ ] **Step 3: Move operator_cards (2 files)**

```bash
mkdir -p teams/ascendc-fusion-ops-team/references/operator_cards
cp docs/knowledge/notes/operator_cards/*.md teams/ascendc-fusion-ops-team/references/operator_cards/
```

- [ ] **Step 4: Move process (3 files)**

```bash
mkdir -p teams/ascendc-fusion-ops-team/references/process
cp docs/knowledge/notes/process/*.md teams/ascendc-fusion-ops-team/references/process/
```

- [ ] **Step 5: Verify all 21 files moved**

```bash
find teams/ascendc-fusion-ops-team/references/api_reference teams/ascendc-fusion-ops-team/references/conventions teams/ascendc-fusion-ops-team/references/operator_cards teams/ascendc-fusion-ops-team/references/process -name "*.md" | wc -l
```
Expected: 22 (9 api_reference + 8 conventions + 2 operator_cards + 3 process)

- [ ] **Step 6: Commit move**

```bash
git add teams/ascendc-fusion-ops-team/references/api_reference/ teams/ascendc-fusion-ops-team/references/conventions/ teams/ascendc-fusion-ops-team/references/operator_cards/ teams/ascendc-fusion-ops-team/references/process/
git commit -m "refactor: move irreplaceable knowledge files to references/"
```

---

### Task 3: Delete `docs/knowledge/` and Knowledge Toolchain

**Files:**
- Delete: `docs/knowledge/` (entire directory)
- Delete: `scripts/fusion_ops/knowledge/` (entire directory)
- Delete: `tests/fusion_ops/test_search_knowledge.py`

- [ ] **Step 1: Delete docs/knowledge/**

```bash
cd /tmp/pr-trim
git rm -rf docs/knowledge/
```

- [ ] **Step 2: Delete knowledge toolchain scripts**

```bash
git rm -rf scripts/fusion_ops/knowledge/
```

- [ ] **Step 3: Delete knowledge test**

```bash
git rm -f tests/fusion_ops/test_search_knowledge.py
```

- [ ] **Step 4: Check for remaining references to deleted paths**

```bash
grep -rn "scripts/fusion_ops/knowledge/" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" | head -20
grep -rn "docs/knowledge/" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" | head -20
```
Expected: These will show references that need updating in later tasks.

- [ ] **Step 5: Commit deletion**

```bash
git commit -m "refactor: delete docs/knowledge/ and knowledge toolchain"
```

---

### Task 4: Rewrite CLAUDE.md

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md`

This is the largest single-file change. The following sections need modification:

- [ ] **Step 1: Update 项目资源 table (around lines 22-35)**

Replace the knowledge-related rows with:

```markdown
| 资源 | 路径 | 说明 |
|------|------|------|
| 算子目录 | `teams/ascendc-fusion-ops-team/references/operator_catalog.json` | 算子的结构化元数据 |
| API 最佳实践 | `skills/ascendc-api-best-practices/references/` | API 用法指南（11 个文件） |
| 硬件架构 | `skills/ascendc-npu-arch/references/` | NPU 架构和硬件规格 |
| Tiling 设计 | `skills/ascendc-tiling-design/references/` | Tiling 策略和模式 |
| 精度调试 | `skills/ascendc-precision-debug/references/` | 常见陷阱和调试方法 |
| Kernel 开发 | `skills/ascendc-kernel-develop-workflow/references/` | 开发流程和编码规范 |
| 算子模板 | `skills/ascendc-custom-op-template/references/` | 算子开发模板和示例 |
| API 白名单 | `teams/ascendc-fusion-ops-team/references/api_reference/` | 平台 API 白名单和签名参考 |
| 编码规范 | `teams/ascendc-fusion-ops-team/references/conventions/` | 算子工程结构和编码约定 |
| 算子卡片 | `teams/ascendc-fusion-ops-team/references/operator_cards/` | 具体算子实现方案（按需单读） |
| Agent Prompt | `agents/ascendc-fusion-ops/` | 专业 Agent 的 system prompt |
| 调度模板 | 参考当前 Step 的 workflow 文件中的调度信息 | 各 workflow 文件内嵌调度模板 |
| 验证脚本 | `scripts/fusion_ops/validate_op.py` | 算子目录结构验证 |
| 精度测试 | `scripts/fusion_ops/precision_test.py` | 精度测试统一入口 |
| 工作输出 | `output/` | Agent 中间产物（spec.json、design.md 等） |
```

- [ ] **Step 2: Remove 环境检测 §4 (pending knowledge check, around line 55)**

Delete the entire block:
```
4. **检查待审核知识**（`docs/knowledge/notes/_pending/`）
   - 目录中有 .md 文件 → 提醒用户："有 N 条待审核的自动提取知识，是否现在审核？"
   - 空或不存在 → 跳过
```

Renumber §5 → §4.

- [ ] **Step 3: Replace 知识库路径约定 section (around lines 148-167)**

Delete the entire `**知识检索方式**` block (search_knowledge.py command template, candidates mode, operator cards, "所有知识通过 search_knowledge.py 检索获取"). Replace with:

```markdown
**知识来源**：
- **API 用法与最佳实践**：`skills/ascendc-api-best-practices/references/`
- **硬件架构与规格**：`skills/ascendc-npu-arch/references/`
- **已知陷阱与精度问题**：`skills/ascendc-precision-debug/references/`
- **Tiling 策略与模式**：`skills/ascendc-tiling-design/references/`
- **Kernel 开发流程**：`skills/ascendc-kernel-develop-workflow/references/`
- **算子模板与示例**：`skills/ascendc-custom-op-template/references/`
- **API 白名单与签名**：`teams/ascendc-fusion-ops-team/references/api_reference/{950,910b}/`
- **编码规范与工程结构**：`teams/ascendc-fusion-ops-team/references/conventions/{950,910b,common}/`
- **算子卡片**：`teams/ascendc-fusion-ops-team/references/operator_cards/{name}.md`（按需单读）

子 Agent 按需自行 Read 相关 skill references 目录下的文件。MasterAgent 不再主动注入知识。
```

- [ ] **Step 4: Delete 知识回流 section entirely (around lines 230-260)**

Delete from `### 知识回流（必须执行）` through the end of the section including the reflux.py command, build_index.py command, and "回流后必须执行" steps.

- [ ] **Step 5: Update 调度协议 - 知识注入 (around lines 268-275)**

Replace the `**知识注入**` paragraph with:
```markdown
**知识来源**：子 Agent 自行 Read 相关 `skills/*/references/` 下的文件。MasterAgent 在 dispatch 时告知子 Agent 目标平台和 skill 路径，不再主动注入知识内容。
```

- [ ] **Step 6: Update 调度行为准则 - 知识注入时机 (around lines 315-322)**

Replace the 4 injection timing bullets with:
```markdown
### 知识来源
子 Agent 按需自行 Read 以下 skill references：
- **设计阶段**：`skills/ascendc-npu-arch/references/`（硬件约束）、`skills/ascendc-tiling-design/references/`（tiling 策略）
- **实现阶段**：`skills/ascendc-api-best-practices/references/`（API 用法）、`skills/ascendc-kernel-develop-workflow/references/`（编码规范）、`references/conventions/`（工程结构）、`references/api_reference/`（API 签名）
- **调试阶段**：`skills/ascendc-precision-debug/references/`（陷阱排查）、`references/api_reference/`（API 校验）
- **咨询模式**：按问题类型 Read 对应 skill references
```

- [ ] **Step 7: Update 关键规则**

Rule 2 — replace entire rule with:
```markdown
2. **知识自助加载**：子 Agent 自行 Read 相关 `skills/*/references/` 下的文件获取知识。MasterAgent 在 dispatch 时告知平台和 skill 路径，不主动注入知识内容。
```

Rule 10 — change "通过 search_knowledge.py 检索 api_whitelist、hardware、pitfalls 等知识" to:
```
通过 Read `skills/ascendc-api-best-practices/references/` 和 `references/api_reference/` 获取文档依据
```

Rule 11 — change "从权威源（如 `api_whitelist.md`）" to:
```
从权威源（如 `references/api_reference/{platform}/api_whitelist*.md`）
```

Delete Rule 14 (knowledge already injected) entirely. Renumber subsequent rules.

Delete Rule 16 (reflux after debug) entirely. Renumber subsequent rules.

- [ ] **Step 8: Update 模式流程表 (around line 182)**

Change `docs/knowledge/notes/process/process_cards.md` to `teams/ascendc-fusion-ops-team/references/process/process_cards.md`.

- [ ] **Step 9: Update 调试修复流程 Step 2.5 (around lines 220-225)**

Delete the entire `**Step 2.5：知识注入（调试前）**` block (search_knowledge.py calls for pitfalls and hardware). Replace with:
```markdown
**Step 2.5：知识来源（调试前）**
precision_debugger 自行 Read 以下文件：
- `skills/ascendc-precision-debug/references/common-traps.md`（已知陷阱）
- `skills/ascendc-npu-arch/references/npu-arch-guide.md`（硬件约束）
- `references/api_reference/{platform}/api_whitelist*.md`（API 校验）
```

- [ ] **Step 10: Remove deprecated Agent #12 from role table (around line 123)**

Delete the row for `ascendc-fusion-ops-knowledge` agent.

- [ ] **Step 11: Commit CLAUDE.md changes**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md
git commit -m "refactor: rewrite CLAUDE.md to use skills instead of knowledge notes"
```

---

### Task 5: Rewrite Workflow Files

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md`

For all three files, apply these changes:

- [ ] **Step 1: Replace `docs/knowledge/notes/conventions/` paths**

In all three workflow files, replace:
- `docs/knowledge/notes/conventions/950/op_structure_guide_{kernel_mode}.md` → `teams/ascendc-fusion-ops-team/references/conventions/950/op_structure_guide_{kernel_mode}.md`
- `docs/knowledge/notes/conventions/950/coding_conventions.md` → `teams/ascendc-fusion-ops-team/references/conventions/950/coding_conventions.md`
- `docs/knowledge/notes/conventions/910b/op_structure_guide.md` → `teams/ascendc-fusion-ops-team/references/conventions/910b/op_structure_guide.md`
- `docs/knowledge/notes/conventions/910b/coding_conventions.md` → `teams/ascendc-fusion-ops-team/references/conventions/910b/coding_conventions.md`
- `docs/knowledge/notes/conventions/common/repo_cmake_conventions.md` → `teams/ascendc-fusion-ops-team/references/conventions/common/repo_cmake_conventions.md`

- [ ] **Step 2: Replace `docs/knowledge/notes/api_reference/` paths**

In all three workflow files, replace:
- `docs/knowledge/notes/api_reference/950/api_reference_sync.md` → `teams/ascendc-fusion-ops-team/references/api_reference/950/api_reference_sync.md`
- `docs/knowledge/notes/api_reference/950/api_reference_host.md` → `teams/ascendc-fusion-ops-team/references/api_reference/950/api_reference_host.md`
- `docs/knowledge/notes/api_reference/950/api_reference_regbase.md` → `teams/ascendc-fusion-ops-team/references/api_reference/950/api_reference_regbase.md`
- `docs/knowledge/notes/api_reference/910b/api_reference_sync.md` → `teams/ascendc-fusion-ops-team/references/api_reference/910b/api_reference_sync.md`
- `docs/knowledge/notes/api_reference/910b/api_reference_host.md` → `teams/ascendc-fusion-ops-team/references/api_reference/910b/api_reference_host.md`
- `docs/knowledge/notes/api_reference/910b/api_reference.md` → `teams/ascendc-fusion-ops-team/references/api_reference/910b/api_reference.md`

- [ ] **Step 3: Replace `docs/knowledge/notes/operator_cards/` paths**

- `docs/knowledge/notes/operator_cards/{ref_op}.md` → `teams/ascendc-fusion-ops-team/references/operator_cards/{ref_op}.md`

- [ ] **Step 4: Replace `docs/knowledge/notes/knowledge_cards/` paths**

- `docs/knowledge/notes/knowledge_cards/operator_classification_common.md` → `skills/ascendc-kernel-develop-workflow/references/phase1-design.md` (contains operator classification guidance)

If no exact match exists in skills, keep the file in `references/` and update path accordingly.

- [ ] **Step 5: Replace all `search_knowledge.py` call blocks**

Find all blocks like:
```bash
python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "..." --platform "..." --budget N ...
```

Replace each with a directive for the sub-agent to self-read the appropriate skill:
```markdown
子 Agent 自行 Read 以下 skill references：
- `skills/ascendc-api-best-practices/references/`（API 用法）
- `skills/ascendc-precision-debug/references/`（已知陷阱）
- （按上下文选择相关文件）
```

- [ ] **Step 6: Remove knowledge reflux steps**

Delete all `reflux.py` command blocks and "知识回流" steps from each workflow.

- [ ] **Step 7: Remove `build_index.py` calls**

Delete all `build_index.py` command blocks.

- [ ] **Step 8: Commit workflow changes**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/
git commit -m "refactor: rewrite workflows to use skills instead of search_knowledge"
```

---

### Task 6: Rewrite Agent Prompts

**Files:**
- Modify: All 10 files in `agents/ascendc-fusion-ops/`

- [ ] **Step 1: Update PLATFORM_DIR references in all agents**

Every agent has a section mapping PLATFORM_DIR to `docs/knowledge/{950,910b}/`. Replace these blocks. The new pattern should point to skill references:

Old:
```
PLATFORM_DIR:
  ascend950: docs/knowledge/950/
  ascend910b: docs/knowledge/910b/
```

New:
```
知识来源（子 Agent 自行按需 Read）:
  API 用法: skills/ascendc-api-best-practices/references/
  硬件架构: skills/ascendc-npu-arch/references/
  已知陷阱: skills/ascendc-precision-debug/references/
  API 白名单: teams/ascendc-fusion-ops-team/references/api_reference/{950,910b}/
  编码规范: teams/ascendc-fusion-ops-team/references/conventions/{950,910b,common}/
```

Apply to all 10 agent files.

- [ ] **Step 2: Update `docs/knowledge/INDEX.md` references**

Several agents reference `docs/knowledge/INDEX.md` as a routing table. Delete these references — the skill paths above replace the routing function.

Affected: compile-debugger.md, implementer.md, precision-debugger.md, spec-reviewer.md, validator.md, knowledge.md.

- [ ] **Step 3: Update operator_cards path in designer.md**

Change `docs/knowledge/notes/operator_cards/{ref_op}.md` to `teams/ascendc-fusion-ops-team/references/operator_cards/{ref_op}.md`.

- [ ] **Step 4: Update tester.md pitfalls path**

Change `${PLATFORM_DIR}/pitfalls_*.md` to `skills/ascendc-precision-debug/references/common-traps.md`.
Change `docs/knowledge/common/operator_classification.md` to `skills/ascendc-kernel-develop-workflow/references/phase1-design.md` (or keep in `references/` if moved there).

- [ ] **Step 5: Handle deprecated knowledge agent**

File `ascendc-fusion-ops-knowledge.md` is already marked DEPRECATED. Either delete it entirely or leave as-is with a note. Recommend: delete since search_knowledge.py no longer exists.

```bash
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-knowledge.md
```

- [ ] **Step 6: Commit agent changes**

```bash
git add agents/ascendc-fusion-ops/
git commit -m "refactor: rewrite agent prompts to use skills instead of knowledge notes"
```

---

### Task 7: Regenerate agent.md

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/agent.md`

- [ ] **Step 1: Regenerate agent.md from CLAUDE.md**

Per project rule 12, after modifying CLAUDE.md, regenerate agent.md:

```bash
cd /tmp/pr-trim
python scripts/fusion_ops/gen_agent_md.py
```

- [ ] **Step 2: Verify agent.md reflects CLAUDE.md changes**

```bash
grep -c "search_knowledge" teams/ascendc-fusion-ops-team/agent.md
grep -c "reflux" teams/ascendc-fusion-ops-team/agent.md
grep -c "knowledge_index" teams/ascendc-fusion-ops-team/agent.md
```
Expected: All return 0.

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/agent.md
git commit -m "chore: regenerate agent.md after CLAUDE.md rewrite"
```

---

### Task 8: Clean Up Remaining References

**Files:**
- Modify: Any files still referencing deleted paths

- [ ] **Step 1: Full grep for stale references**

```bash
cd /tmp/pr-trim
grep -rn "docs/knowledge" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" --include="*.sh" | grep -v "superpowers/specs" | head -30
grep -rn "search_knowledge" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" --include="*.sh" | head -20
grep -rn "knowledge_index" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" --include="*.sh" | head -20
grep -rn "reflux" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" --include="*.sh" | head -20
grep -rn "PLATFORM_DIR" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" --include="*.sh" | head -20
```

- [ ] **Step 2: Fix any remaining references found**

For each remaining reference, update the path or delete the reference as appropriate based on context.

- [ ] **Step 3: Commit fixes**

```bash
git add -A
git commit -m "fix: clean up remaining stale knowledge path references"
```

---

### Task 9: Verify and Push

- [ ] **Step 1: Verify no broken references**

```bash
cd /tmp/pr-trim
# Should all return 0
grep -rc "docs/knowledge" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" | grep -v ":0$" | grep -v "superpowers/"
grep -rc "search_knowledge" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" | grep -v ":0$"
grep -rc "reflux\.py" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" | grep -v ":0$"
```

- [ ] **Step 2: Check PR stats**

```bash
git diff upstream/master --stat | tail -1
```
Expected: ~150 files, ~40K lines (down from 637 files, 76K lines).

- [ ] **Step 3: Force push PR branch**

```bash
git push origin pr/ascendc-fusion-ops --force
```

- [ ] **Step 4: Clean up worktree**

```bash
cd /mnt/workspace/code/opensource_skill
git worktree remove /tmp/pr-trim
```

---

### Task 10: Verify knowledge_cards migration (may need adjustment)

The `operator_classification_common.md` knowledge card is directly referenced by workflow files. Verify whether the skill equivalent exists or if this file needs to stay in `references/`.

- [ ] **Step 1: Check if operator_classification content exists in skills**

```bash
grep -rl "operator_classification\|算子分类" skills/ --include="*.md" | head -5
```

- [ ] **Step 2: If no skill equivalent, move to references/**

```bash
# Only if needed:
mkdir -p teams/ascendc-fusion-ops-team/references/knowledge_cards/
cp docs/knowledge/notes/knowledge_cards/operator_classification_common.md teams/ascendc-fusion-ops-team/references/knowledge_cards/
```

- [ ] **Step 3: Update workflow references to point to new location**

- [ ] **Step 4: Commit if changes made**

```bash
git add -A
git commit -m "fix: move operator_classification to references/ (no skill equivalent)"
```

**Note:** This task should run before Task 3 (deletion) if the file needs to be preserved. Reorder execution accordingly.
