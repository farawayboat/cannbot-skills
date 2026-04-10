# Direct-Invoke Only PR Slim Implementation Plan

> **For agentic workers:** Execute tasks in order. Work in worktree `/tmp/pr-trim` on branch `pr/ascendc-fusion-ops`. Do not touch master.

**Goal:** Remove all full-operator-mode files from PR branch, keeping only direct-invoke flow. Target ~47K → ~25K lines.

**Architecture:** Pure deletion + targeted rewrites of CLAUDE.md, kernel_direct_invoke.md, and 5 kept agent prompts. No new files, no logic changes.

**Tech Stack:** git worktree, bash, Edit tool.

---

## Files to keep (whitelist)

**Workflows:** `kernel_direct_invoke.md` only.

**Agents:** `designer`, `implementer`, `compile-debugger`, `precision-debugger`, `tester` (5 agents + `knowledge.md` deprecated stub). Delete `spec-reviewer`, `validator`, `architect`, `cross-reviewer`.

**references/:** api_reference/, conventions/, templates/direct_invoke/, process/process_cards.md, setup/, operator_catalog.json, operator_cards/elewise_membase_template.md.

**scripts/fusion_ops/:** keep knowledge/, exec_backend, precision_test.py, compile_test.py, config.py, validate_op.py, gen_agent_md.py, and other direct-invoke utilities. Delete generate/, gate/, compile_knowledge.py.

---

## Task 1: Create worktree and verify state

- [ ] **Step 1: Create worktree on PR branch**

```bash
cd /mnt/workspace/code/opensource_skill
git worktree add /tmp/pr-slim pr/ascendc-fusion-ops
cd /tmp/pr-slim
git log --oneline -3
```

Expected: HEAD = `d3fecbd docs: add notes-to-skills migration...` (or similar).

- [ ] **Step 2: Check current stats**

```bash
git diff upstream/master --shortstat
```

Record baseline: expected ~135 files changed, ~47K insertions.

---

## Task 2: Delete full-op files in one sweep

- [ ] **Step 1: Delete full-op workflows and guideline files**

```bash
cd /tmp/pr-slim
git rm teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git rm teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md
git rm teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md
git rm teams/ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md
git rm teams/ascendc-fusion-ops-team/references/guidelines/design-template.md 2>/dev/null || true
git rm teams/ascendc-fusion-ops-team/references/guidelines/kernel-decomposition.md 2>/dev/null || true
```

**Step 2: Delete heavy reference files unrelated to direct-invoke**

```bash
git rm teams/ascendc-fusion-ops-team/references/operator_cards/dynamic_mx_quant.md
git rm teams/ascendc-fusion-ops-team/references/process/hook_interface.md
git rm teams/ascendc-fusion-ops-team/references/process/requirements_question_checklist.md
git rm teams/ascendc-fusion-ops-team/references/knowledge_cards/operator_classification_common.md
```

**Step 3: Verify operator_catalog.json, kernel_direct_invoke.md, design-guidelines.md, process_cards.md, elewise_membase_template.md still present**

```bash
ls teams/ascendc-fusion-ops-team/references/operator_catalog.json
ls teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
ls teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md
ls teams/ascendc-fusion-ops-team/references/process/process_cards.md
ls teams/ascendc-fusion-ops-team/references/operator_cards/elewise_membase_template.md
```
All 5 must exist.

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "refactor: delete full-op workflow, guidelines, oversized doc files"
```

---

### Task 3: Delete 5 full-op agent prompt files

- [ ] **Step 1: Delete agents**

```bash
cd /tmp/pr-slim
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-spec-reviewer.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-validator.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-architect.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-cross-reviewer.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-knowledge.md
```

- [ ] **Step 2: Verify 5 remain**

```bash
ls agents/ascendc-fusion-ops/*.md
```

Expected: designer, implementer, compile-debugger, precision-debugger, tester.

- [ ] **Step 3: Commit**

```bash
git commit -m "refactor: delete full-operator mode agents (spec-reviewer, validator, architect, cross-reviewer, knowledge)"
```

---

### Task 4: Delete full-op scripts

- [ ] **Step 1: Delete generate/ and gate/ directories**

```bash
cd /tmp/pr-slim
git rm -r scripts/fusion_ops/generate/
git rm -r scripts/fusion_ops/gate/
```

- [ ] **Step 2: Delete compile_knowledge.py if it's notes-build tool (not runtime)**

Check its purpose first:
```bash
head -20 scripts/fusion_ops/compile_knowledge.py 2>/dev/null || echo "already deleted"
```
If it's for building knowledge index, keep it (needed for repo mode). If it's for compiling operators, delete it.

- [ ] **Step 3: Verify kept scripts still exist**

```bash
ls scripts/fusion_ops/
```

Expected: `__init__.py`, `common/`, `config.py` (if exists), `env_check.py` (if exists), `knowledge/`, `precision_test.py`, `validate_op.py`, `exec_backend/` (if exists), `gen_agent_md.py` (if exists).

- [ ] **Step 4: Commit**

```bash
git commit -m "refactor: delete scripts/fusion_ops/generate/ and gate/ (full-op only)"
```

---

### Task 5: Clean up tests for deleted scripts

- [ ] **Step 1: Find tests that reference deleted scripts**

```bash
cd /tmp/pr-slim
grep -rln "from scripts.fusion_ops.generate\|from scripts.fusion_ops.gate\|compile_knowledge\|scripts.fusion_ops.generate\|scripts.fusion_ops.gate" tests/
```

- [ ] **Step 2: Delete tests for deleted scripts**

For each test file found, decide:
- If test is entirely about deleted code → `git rm <file>`
- If test has partial references → edit to remove the broken parts (or delete if most of it is broken)

```bash
cd /tmp/pr-slim
# Delete obviously broken tests (adjust based on Step 1 output):
git rm tests/fusion_ops/test_compile_knowledge.py 2>/dev/null || true
```

- [ ] **Step 3: Commit**

```bash
git commit -m "test: delete tests for removed full-op scripts"
```

---

### Task 6: Rewrite CLAUDE.md to drop full-op mode

- [ ] **Step 1: Read current CLAUDE.md**

```bash
cd /tmp/pr-slim
cat teams/ascendc-fusion-ops-team/CLAUDE.md | head -200
```

- [ ] **Step 2: Apply edits**

Edits needed (use Edit tool):

1. **术语约定 section** (lines ~5-15): Delete the `invoke_mode` description entirely. Keep only `kernel_mode` (regbase/dag/membase). PR supports only direct-invoke, so `invoke_mode` is always `direct` and doesn't need to be mentioned.

2. **模式 1 (工作模式)**: Replace the "完整算子模式（推荐）" vs "Kernel 直调模式" choice with a single mode:
   ```
   ### 模式 1: 算子开发（直调模式）
   触发词："写个 XXX 算子"、"实现 XXX"、"做一个直调算子"
   流程：Read `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`
   ```
   Remove all "完整算子模式" / "full operator" references.

3. **模式 6 (修改已有算子)**: Delete entirely — no modify_operator.md workflow.

4. **模式 7 (系统变更审查 / architect)**: Delete entirely.

5. **Agent 角色表 & 职责**: Delete the following agents from the list:
   - ascendc-fusion-ops-spec-reviewer
   - ascendc-fusion-ops-validator
   - ascendc-fusion-ops-architect
   - ascendc-fusion-ops-cross-reviewer
   - ascendc-fusion-ops-knowledge

   Keep: designer, implementer, compile-debugger, precision-debugger, tester.

- [ ] **Step 3: Also fix PLATFORM_DIR / knowledge table to not mention deleted directories**

Search for stale entries:
```bash
grep -n "spec-reviewer\|validator\|architect\|cross-reviewer\|new_operator\.md\|modify_operator\.md\|spec\.json" teams/ascendc-fusion-ops-team/CLAUDE.md
```

For each match, delete or update the line.

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md
git commit -m "refactor: prune CLAUDE.md to direct-invoke mode only"
```

---

### Task 7: Update kernel_direct_invoke.md

The direct-invoke workflow may have references to full-op only files (spec.json, design-template, etc). Trim those.

- [ ] **Step 1: Grep for stale refs**

```bash
cd /tmp/pr-slim
grep -n "spec\.json\|new_operator\|modify_operator\|spec-reviewer\|validator\|architect\|cross-reviewer\|spec-guidelines\|design-template\|planning-guidelines\|operator_classification" teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
```

- [ ] **Step 2: For each stale ref, edit the file to remove/replace the line**

Use Edit tool to remove references to deleted files and agents. If a whole section is about cross_review or validator, delete the section.

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
git commit -m "refactor: slim kernel_direct_invoke.md references"
```

---

### Task 6: Rewrite CLAUDE.md

- [ ] **Step 1: Read CLAUDE.md**

```bash
cd /tmp/pr-slim
cat teams/ascendc-fusion-ops-team/CLAUDE.md
```

- [ ] **Step 2: Delete full-op mode sections**

Apply these edits (exact strings may differ; use Edit tool with unique context):

1. In `## 模式分类` section:
   - Delete the "完整算子" mode description
   - Delete the "修改算子" mode description  
   - Delete the "系统变更审查" mode description
   - Keep only: direct-invoke (kernel 直调), 调试, 分析咨询, 环境配置, experiment (if present)

2. In `## 可用 Agent` table or list:
   - Delete rows for spec-reviewer, validator, architect, cross-reviewer
   - Keep only: designer, implementer, compile-debugger, precision-debugger, tester
   - Mark knowledge as "deprecated / repo-mode only" if still mentioned

3. In `## 知识源配置` or similar section:
   - Keep the skills/repo dual-mode description
   - Remove any reference to deleted paths

4. Search for and remove any references to:
   - `new_operator.md`
   - `modify_operator.md`
   - `spec.json` requirement flows
   - `gate_check` / `validate_op.py --full-package`
   - 5 deleted agents

- [ ] **Step 2: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md
git commit -m "refactor: rewrite CLAUDE.md for direct-invoke-only mode"
```

---

### Task 6: Slim down kernel_direct_invoke.md

**File:** `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md` (936 lines)

This file is the primary workflow. It was written assuming full-operator mode machinery existed. Need to ensure:
- Remove references to spec-reviewer, validator, architect, cross-reviewer
- Remove fallback links to `new_operator.md` / `modify_operator.md`
- Remove `spec.json` creation/review steps that depend on deleted guidelines
- Keep the core direct-invoke flow intact

- [ ] **Step 1: Grep for dead references**

```bash
cd /tmp/pr-slim
grep -n "spec-reviewer\|validator\|architect\|cross-reviewer\|new_operator\|modify_operator\|spec-guidelines\|planning-guidelines\|operator_classification\|hook_interface\|requirements_question" teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
```

- [ ] **Step 2: Edit the file to remove each match**

For each match found:
- If it's in a subsection about full-op or spec review, delete the whole section
- If it's a single line mention, delete the line
- If it's a reference in the agent roster, update to only list kept agents

- [ ] **Step 3: Commit**

```bash
git commit -m "refactor: slim kernel_direct_invoke.md for direct-invoke-only PR"
```

---

### Task 7: Regenerate AGENT.md and verify

- [ ] **Step 1: Regenerate AGENT.md from CLAUDE.md**

```bash
cd /tmp/pr-slim
python3 scripts/fusion_ops/gen_agent_md.py 2>&1 | tail -20
```

- [ ] **Step 2: Verify no dangling references to deleted things**

```bash
grep -rn "spec-reviewer\|validator\|architect\|cross-reviewer\|new_operator\.md\|modify_operator\.md\|spec-guidelines\|planning-guidelines\|hook_interface\|requirements_question\|operator_classification" teams/ agents/ scripts/ --include="*.md" --include="*.py" | grep -v "scripts/fusion_ops/knowledge/" | head -30
```

Expected: minimal matches, only in superpowers/specs files (which are planning docs).

- [ ] **Step 2: Fix any remaining references**

For each file with a stale reference, Edit to remove or update.

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "chore: regenerate AGENT.md and fix dangling references"
```

---

## Task 8: Delete unused tests

- [ ] **Step 1: Find tests for deleted scripts**

```bash
cd /tmp/pr-slim
ls tests/fusion_ops/ 2>/dev/null
```

- [ ] **Step 2: Run the test suite (or check by name) to find which reference deleted code**

```bash
grep -l "scripts\.fusion_ops\.generate\|scripts\.fusion_ops\.gate\|compile_knowledge" tests/fusion_ops/*.py 2>/dev/null
```

- [ ] **Step 3: Delete failing tests**

For each file found, delete with `git rm`.

- [ ] **Step 4: Commit**

```bash
git commit -m "chore: remove tests for deleted full-op scripts"
```

---

## Task 9: Final verification and push

- [ ] **Step 1: Verify stats**

```bash
cd /tmp/pr-slim
git diff upstream/master --shortstat
```

Expected: ~80-100 files changed, ~25K additions (from ~135 files / ~47K).

- [ ] **Step 2: Verify no dangling refs to deleted items**

```bash
grep -rn "spec-reviewer\|validator\.md\|architect\.md\|cross-reviewer\|new_operator\.md\|modify_operator\.md" teams/ agents/ scripts/ 2>/dev/null | grep -v "docs/superpowers" | head -20
```

Should return empty.

- [ ] **Step 2: Push**

```bash
git push origin pr/ascendc-fusion-ops --force
```

- [ ] **Step 3: Clean up worktree**

```bash
cd /mnt/workspace/code/opensource_skill
git worktree remove /tmp/pr-slim
```

---

## Notes for executor

- Work in `/tmp/pr-slim` worktree, never touch master
- Each Task is a separate commit
- Task 5 (CLAUDE.md rewrite) and Task 6 (workflow rewrite) are the trickiest — grep exhaustively for broken refs
- It's OK for the PR branch to remain on top of a slightly older upstream/master — we're deleting, not rebasing
