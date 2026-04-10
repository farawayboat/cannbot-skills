# Direct-Invoke Only PR Slim — Implementation Plan

> **For agentic execution:** Use Subagent-driven development. Steps use checkbox syntax.

**Goal:** On PR branch `pr/ascendc-fusion-ops`, remove all full-operator mode files and references, reducing the PR to direct-invoke mode only. Target: ~47K → ~30K lines.

**Architecture:** Work in worktree `/tmp/pr-trim-slim`. Delete full-operator workflows, agents, scripts, guidelines, and tests. Rewrite CLAUDE.md / AGENT.md to remove full-operator modes. Update `kernel_direct_invoke.md` to not reference deleted files. Regenerate AGENT.md at the end.

**Tech Stack:** git worktree, bash, text edits.

**Scope constraints:**
- Keep: designer, implementer, compile-debugger, precision-debugger, tester, knowledge, operator_catalog.json, references/api_reference, references/conventions, references/templates/direct_invoke, process_cards.md, all scripts/fusion_ops/knowledge/, exec_backend/precision_test/compile scripts, operator_cards/ (keep one as template)
- Delete: spec-reviewer, validator, architect, cross-reviewer, scripts/fusion_ops/generate/, scripts/fusion_ops/gate/, workflows/new_operator.md, workflows/modify_operator.md, dynamic_mx_quant.md, hook_interface.md, requirements_question_checklist.md, operator_classification_common.md, spec/planning/kernel-decomposition guidelines

---

### Task 1: Set up worktree and verify start state

- [ ] **Step 1: Remove any existing slim worktree and create fresh one**

```bash
git worktree remove /tmp/pr-slim 2>/dev/null; true
git worktree add /tmp/pr-slim pr/ascendc-fusion-ops
```

- [ ] **Step 2: Verify baseline stats**

```bash
cd /tmp/pr-slim
git log --oneline -3
git diff upstream/master --shortstat
```
Expected: ~135 files changed, ~47K+ insertions.

---

### Task 2: Delete full-operator workflow files

- [ ] **Step 1: Delete workflows and broken modes**

```bash
cd /tmp/pr-slim
git rm teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git rm teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md
git rm -r teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md
git rm teams/ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md
git rm teams/ascendc-fusion-ops-team/references/guidelines/kernel-decomposition-guidelines.md 2>/dev/null; true
git rm teams/ascendc-fusion-ops-team/references/guidelines/design-guidelines.md 2>/dev/null; true
git rm teams/ascendc-fusion-ops-team/references/guidelines/design-template.md 2>/dev/null; true
git rm teams/ascendc-fusion-ops-team/references/guidelines/kernel-decomposition-guidelines.md 2>/dev/null; true
```

- [ ] **Step 1: Delete full-operator workflow + full-op guidelines**

```bash
cd /tmp/pr-trim
git rm teams/ascendc-fusion-ops-team/references/workflows/new_operator.md \
       teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md \
       teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md \
       teams/ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md \
       teams/ascendc-fusion-ops-team/references/guidelines/design-template.md \
       teams/ascendc-fusion-ops-team/references/guidelines/kernel-decomposition-guidelines.md \
       2>&1 | tail -5
```

If any file does not exist, continue anyway (not all guideline files may be present — use `ls teams/ascendc-fusion-ops-team/references/guidelines/` first).

- [ ] **Step 2: Delete process/ files and knowledge cards file**

```bash
cd /tmp/pr-trim
git rm teams/ascendc-fusion-ops-team/references/process/hook_interface.md \
       teams/ascendc-fusion-ops-team/references/process/requirements_question_checklist.md \
       teams/ascendc-fusion-ops-team/references/knowledge_cards/operator_classification_common.md \
       2>&1 | tail -3
```

Keep: `teams/ascendc-fusion-ops-team/references/process/process_cards.md`

- [ ] **Step 3: Delete operator_cards/dynamic_mx_quant.md**

```bash
cd /tmp/pr-trim
git rm teams/ascendc-fusion-ops-team/references/operator_cards/dynamic_mx_quant.md
```

Keep: `teams/ascendc-fusion-ops-team/references/operator_cards/elewise_membase_template.md` (small template).

- [ ] **Step 4: Commit deletions**

```bash
git commit -m "refactor: delete full-operator workflows and documents from references/"
```

---

### Task 3: Delete unused agents

- [ ] **Step 1: Delete full-operator agent prompts**

```bash
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-spec-reviewer.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-validator.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-architect.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-cross-reviewer.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-knowledge.md  # deprecated
```

- [ ] **Step 2: Commit**

```bash
git commit -m "refactor: delete full-operator mode agents (5 agents)"
```

---

### Task 4: Delete scripts/fusion_ops/generate/ and gate/

- [ ] **Step 1: Delete full-operator code generation**

```bash
git rm -r scripts/fusion_ops/generate/
```

This removes: skeleton.py, test_generator.py, golden_tests.py, smoke_cases.py, unit_tests.py, expected_inputs.py, input_tracer.py, pipeline.py, __init__.py

- [ ] **Step 2: Delete gate/ directory (validation for full operators)**

```bash
git rm -r scripts/fusion_ops/gate/
```

- [ ] **Step 3: Delete compile_knowledge.py (build script, not needed for direct-invoke)**

```bash
git rm scripts/fusion_ops/compile_knowledge.py
```

- [ ] **Step 4: Commit**

```bash
cd /tmp/pr-trim-slim
git add -A
git commit -m "refactor: remove full-operator scripts (generate/, gate/, compile_knowledge)"
```

---

### Task 4: Delete full-operator tests

- [ ] **Step 1: Check remaining tests reference deleted modules**

```bash
cd /tmp/pr-trim-slim
grep -l "from scripts.fusion_ops.gate\|from scripts.fusion_ops.generate" tests/fusion_ops/ 2>/dev/null
```

- [ ] **Step 2: Delete tests that reference removed modules**

```bash
# Delete tests that test removed functionality
git rm tests/fusion_ops/test_gate_*.py 2>/dev/null
git rm tests/fusion_ops/test_generate_*.py 2>/dev/null
git rm tests/fusion_ops/test_pipeline*.py 2>/dev/null
```

Verify other tests still reference existing code, delete any broken ones.

- [ ] **Step 3: Commit**

```bash
git commit -m "refactor: remove tests for deleted full-op modules"
```

---

### Task 3: Delete full-operator agents

- [ ] **Step 1: Delete 5 full-op agents**

```bash
cd /tmp/pr-slim
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-spec-reviewer.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-validator.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-architect.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-cross-reviewer.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-knowledge.md
```

- [ ] **Step 2: Verify 5 agents remain**

```bash
ls agents/ascendc-fusion-ops/ascendc-fusion-ops-*.md
```

Expected: designer, implementer, compile-debugger, precision-debugger, tester.

- [ ] **Step 3: Commit**

```bash
git commit -m "refactor: delete full-op agents (spec-reviewer, validator, architect, cross-reviewer, knowledge)"
```

---

### Task 4: Delete full-op scripts

- [ ] **Step 1: Delete generate/ and gate/ directories**

```bash
cd /tmp/pr-slim
git rm -r scripts/fusion_ops/generate/
git rm -r scripts/fusion_ops/gate/
```

- [ ] **Step 2: Delete compile_knowledge.py (used only by notes system)**

```bash
git rm scripts/fusion_ops/compile_knowledge.py
```

- [ ] **Step 3: Delete any full-op-only tests**

```bash
cd /tmp/pr-slim
git ls-files tests/fusion_ops/ | grep -E "test_(generate|gate|validate|cross_review|compile_knowledge)"
```

Delete matching files with `git rm`.

- [ ] **Step 4: Commit**

```bash
git commit -m "refactor: delete full-op scripts (generate/, gate/, compile_knowledge)"
```

---

### Task 5: Delete full-operator-specific reference files

- [ ] **Step 1: Delete unused knowledge/reference files**

```bash
cd /tmp/pr-trim
git rm teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git rm teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md
git rm teams/ascendc-fusion-ops-team/references/workflows/experiment.md 2>/dev/null
git rm teams/ascendc-fusion-ops-team/references/operator_cards/dynamic_mx_quant.md
git rm teams/ascendc-fusion-ops-team/references/process/hook_interface.md
git rm teams/ascendc-fusion-ops-team/references/process/requirements_question_checklist.md
git rm teams/ascendc-fusion-ops-team/references/knowledge_cards/operator_classification_common.md
git rm teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md
git rm teams/ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md
git rm teams/ascendc-fusion-ops-team/references/guidelines/kernel-decomposition-guidelines.md 2>/dev/null || true
```

- [ ] **Step 2: Delete ops/ examples and kernel-decomposition artifacts**

Check and delete if present:

```bash
git rm -r teams/ascendc-fusion-ops-team/ops/ 2>/dev/null || true
```

- [ ] **Step 3: Commit**

```bash
git commit -m "refactor: delete full-operator references/ content"
```

---

### Task 6: Delete unused scripts

- [ ] **Step 1: Delete scripts/fusion_ops/generate/ and gate/**

```bash
cd /tmp/pr-trim-slim
git rm -r scripts/fusion_ops/generate/ scripts/fusion_ops/gate/
```

- [ ] **Step 2: Delete compile_knowledge tests**

```bash
git rm tests/fusion_ops/test_compile_knowledge.py 2>/dev/null || true
git rm tests/fusion_ops/test_generate*.py 2>/dev/null || true
git rm tests/fusion_ops/test_gate*.py 2>/dev/null || true
```

- [ ] **Step 4: Commit**

```bash
git commit -m "refactor: delete full-op scripts and their tests"
```

---

### Task 7: Rewrite CLAUDE.md

CLAUDE.md has ~300 lines of full-operator content. This task dispatches a subagent to rewrite CLAUDE.md for direct-invoke-only mode.

**Subagent instructions (see Task 7 Agent spec below).**

- [ ] Dispatch subagent with this task scope:
  - Remove Mode 1 (full operator) from 工作模式 / mode list; keep only direct-invoke as default
  - Remove Mode 6 (modify operator)
  - Remove Mode 3 (system variable change / architect)
  - Remove all references to deleted agents (spec-reviewer, validator, architect, cross-reviewer)
  - Remove 知识回流 section (repo-mode only, which now has no target)
  - Update "Agent 角色表与模型分工" to show only remaining 5 agents (designer, implementer, compile-debugger, precision-debugger, tester) + 1 deprecated knowledge agent
  - Remove "Dual-mode knowledge" parts that reference full-op reflux flow
  - Remove all `new_operator.md` references and replace with `kernel_direct_invoke.md`
  - Update "执行检查" / "工作流阶段" to show direct-invoke phases only

- [ ] Commit

```bash
git commit -m "refactor: slim CLAUDE.md to direct-invoke mode only"
```

### Task 7: Rewrite workflow kernel_direct_invoke.md

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`

- [ ] **Step 1: Scan for references to deleted files**

```bash
cd /tmp/pr-trim-slim
grep -nE "spec-reviewer|validator|architect|cross-reviewer|new_operator|modify_operator|operator_classification|spec-guidelines|planning-guidelines|hook_interface|requirements_question" teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
```

- [ ] **Step 2: Fix each reference** — either delete the block or replace with a valid path/agent.

- [ ] **Step 3: Commit**

```bash
git commit -m "refactor: update kernel_direct_invoke.md for slim direct-invoke-only PR"
```

---

### Task 8: Regenerate AGENT.md

- [ ] Run `python scripts/fusion_ops/gen_agent_md.py` (or equivalent) to regenerate from updated CLAUDE.md. Check for the exact script name:

```bash
ls scripts/fusion_ops/*agent*
```

- [ ] Commit

---

### Task 9: Final verification and push

- [ ] **Step 1: Final dangling-reference scan**

```bash
cd /tmp/pr-trim-slim
grep -rn "new_operator\.md\|modify_operator\.md\|spec-reviewer\|validator\|architect\.md\|cross-reviewer" teams/ agents/ scripts/ tests/ --include="*.md" --include="*.py" 2>/dev/null | head -30
```

Fix any remaining references.

- [ ] **Step 2: Stats check**

```bash
git diff upstream/master --stat | tail -1
```

Expected: ~110 files, ~30K insertions.

- [ ] **Step 3: Push**

```bash
git push origin pr/ascendc-fusion-ops --force
```

---

## Abort plan — too incomplete to proceed

I have a rough plan above but it's incomplete (truncated mid-task, has malformed steps). Instead of committing a broken plan, let me write a cleaner, shorter plan just covering the high-risk cleanups and leave the mechanical deletions as simple bash scripts.
