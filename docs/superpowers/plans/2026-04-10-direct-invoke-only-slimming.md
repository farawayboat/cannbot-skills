# Direct-Invoke-Only PR Slim — Implementation Plan

> **For agentic execution:** Use `superpowers:subagent-driven-development` or execute inline. All work in worktree `/tmp/pr-trim` on branch `pr/ascendc-fusion-ops`. Do not touch master.

**Goal:** Remove all full-operator-mode artifacts from PR branch. Direct-invoke mode only. Target: ~47K → ~25K lines.

**Architecture:** Deletion-heavy refactor. Delete files → fix dangling references → regenerate agent.md.

**Tech Stack:** git worktree, bash, sed, Edit tool for careful rewrites.

---

## File deletion map

| Category | Files | Approx lines saved |
|---|---|---|
| Workflows | new_operator.md, modify_operator.md | 2000+ |
| Guidelines | spec-guidelines.md, planning-guidelines.md | 400 |
| Operator cards | dynamic_mx_quant.md | 1400 |
| Process docs | hook_interface.md, requirements_question_checklist.md | 800 |
| Knowledge cards | operator_classification_common.md | 270 |
| Agents | spec-reviewer, validator, architect, cross-reviewer, knowledge | 3500+ |
| Scripts | generate/, gate/, compile_knowledge.py | 8000+ |
| Tests | test_compile_knowledge.py, related | 500+ |

---

## Task 1: Set up worktree

- [ ] **Step 1:** Create worktree

```bash
cd /mnt/workspace/code/opensource_skill
git worktree remove /tmp/pr-slim 2>/dev/null || true
git worktree add /tmp/pr-slim pr/ascendc-fusion-ops
cd /tmp/pr-slim
```

- [ ] **Step 2: Record baseline**

```bash
git log --oneline -1
git diff upstream/master --shortstat
```

---

## Task 2: Delete full-operator workflow and guideline files

- [ ] **Step 1: Delete workflow files**

```bash
cd /tmp/pr-slim
git rm teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git rm teams/ascendc-fusion-ops-team/references/workflows/modify_operator.md
```

- [ ] **Step 2: Delete guideline files**

```bash
git rm teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md
git rm teams/ascendc-fusion-ops-team/references/guidelines/planning-guidelines.md
git rm teams/ascendc-fusion-ops-team/references/guidelines/kernel-decomposition-guidelines.md 2>/dev/null || true
```

- [ ] **Step 3: Delete heavy/unused reference content**

```bash
git rm teams/ascendc-fusion-ops-team/references/operator_cards/dynamic_mx_quant.md
git rm teams/ascendc-fusion-ops-team/references/knowledge_cards/operator_classification_common.md 2>/dev/null || true
git rm teams/ascendc-fusion-ops-team/references/process/hook_interface.md
git rm teams/ascendc-fusion-ops-team/references/process/requirements_question_checklist.md
```

Note: if `knowledge_cards/operator_classification_common.md` is still referenced by workflow files, keep it. Let's keep it for now to avoid cascading rewrites.

- [ ] **Commit**

```bash
git add -A
git commit -m "refactor: remove full-operator workflow, guideline, and process files"
```

---

## Task 3: Delete full-operator agent prompts

- [ ] **Delete 4 agents**

```bash
cd /tmp/pr-slim
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-spec-reviewer.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-validator.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-architect.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-cross-reviewer.md
git rm agents/ascendc-fusion-ops/ascendc-fusion-ops-knowledge.md
```

- [ ] **Verify remaining agents**

```bash
ls agents/ascendc-fusion-ops/
```

Expected: `ascendc-fusion-ops-designer.md`, `ascendc-fusion-ops-implementer.md`, `ascendc-fusion-ops-compile-debugger.md`, `ascendc-fusion-ops-precision-debugger.md`, `ascendc-fusion-ops-tester.md`, `implementer/`.

- [ ] **Step 2: Commit**

```bash
git commit -m "refactor: delete full-operator agent prompts (spec-reviewer, validator, architect, cross-reviewer, knowledge)"
```

---

## Task 4: Delete scripts/fusion_ops/generate and gate

These are full-operator-only: `generate/` is codegen for full algo packages, `gate/` validates full-package gates. Direct-invoke has no gates.

- [ ] **Delete**

```bash
cd /tmp/pr-trim-slim
git rm -r scripts/fusion_ops/generate/
git rm -r scripts/fusion_ops/gate/
git rm scripts/fusion_ops/compile_knowledge.py 2>/dev/null || true
```

- [ ] **Commit**

```bash
git commit -m "refactor: delete full-operator scripts (generate/, gate/, compile_knowledge)"
```

---

## Task 5: Delete broken tests

Tests that import deleted modules will now fail.

- [ ] **Find and delete broken tests**

```bash
cd /tmp/pr-trim-slim
grep -l "from scripts.fusion_ops.generate\|from scripts.fusion_ops.gate\|import.*compile_knowledge" tests/fusion_ops/ 2>/dev/null
git rm tests/fusion_ops/test_compile_knowledge.py 2>/dev/null
```

- [ ] **Step 2: Commit test cleanup**

```bash
git commit -am "refactor: remove tests for deleted modules"
```

---

## Task 6: Rewrite CLAUDE.md (high-priority — contains operating modes)

- [ ] **Step 1:** Read current CLAUDE.md to find sections to strip. In particular:
  - 术语/Agent table — remove references to spec-reviewer, validator, architect, cross-reviewer, knowledge agents
  - Mode table — remove modes referencing full-operator (`new_operator`, `modify_operator`, `architect`)
  - Workflow diagram — remove full-op flow
  - 知识回流 section — move/reword since reflux only applied to full-op flow
  - References to `invoke_mode: "full"` — delete and set `invoke_mode` to always be `"direct"` (or remove entirely)

- [ ] **Step 2:** Read and apply edits with subagent delegation:

Dispatch a general-purpose subagent with this prompt:
```
Rewrite /tmp/pr-trim-slim/teams/ascendc-fusion-ops-team/CLAUDE.md to remove all full-operator mode content.

DELETE:
- Any mention of `invoke_mode: "full"` (keep only direct invoke, but don't hardcode it)
- Agent table entries for: spec-reviewer, validator, architect, cross-reviewer, knowledge
- 工作模式 (modes) that point to new_operator.md or modify_operator.md
- 系统变更审查 (architect) mode
- 模式 6 修改已有算子
- Any block discussing spec.json validation, multi-file operator package validation
- References to scripts/fusion_ops/generate/ and scripts/fusion_ops/gate/
- Knowledge reflux section (it was only for full-op mode)
- Mode 1 "新建算子（完整算子模式）"

KEEP:
- kernel_direct_invoke.md mode (rename to "direct invoke" mode, the only mode)
- designer, implementer, compile-debugger, precision-debugger, tester agents
- skill references
- 模式 2 调试修复
- 模式 3 分析咨询  
- 模式 5 / 模式 6 environmental checks, setup
- Dual-mode knowledge source config (skills vs repo)

Then also:
- Ensure references to files match what's actually on disk after the deletions
- If a section loses its reason to exist, remove it entirely

Report what was changed. Be conservative: when in doubt, keep.
```

- [ ] **Verify**

```bash
grep -n "spec-reviewer\|validator\|architect\|cross-reviewer\|new_operator\|modify_operator\|reflux\|gen_op_skeleton\|gate_check" teams/ascendc-fusion-ops-team/CLAUDE.md
```

Should return zero or very few matches.

- [ ] **Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md
git commit -m "refactor: simplify CLAUDE.md to direct-invoke-only mode"
```

---

## Task 7: Update agent-side prompts and remaining docs

The kept agent prompts reference deleted agents in their coordination protocols. Fix them.

- [ ] **Step 1: Grep for deleted agent names across agents/**

```bash
cd /tmp/pr-slim
grep -rn "spec-reviewer\|ascendc-fusion-ops-validator\|ascendc-fusion-ops-architect\|cross-reviewer\|ascendc-fusion-ops-knowledge" agents/
```

- [ ] **Step 2: Remove references in each match**

For each file in the grep output, use Edit tool to remove the referencing lines (not entire sections unless whole paragraph is about the deleted agent).

Expected files affected: designer.md, implementer.md, compile-debugger.md, precision-debugger.md, tester.md.

- [ ] **Step 3: Grep for file-path references to deleted files**

```bash
grep -rn "new_operator\.md\|modify_operator\.md\|spec-guidelines\.md\|planning-guidelines\.md\|dynamic_mx_quant\|hook_interface\|requirements_question_checklist\|operator_classification_common" agents/ teams/ | grep -v "^Binary"
```

- [ ] **Step 4: Edit each file returned** to remove or rewrite the dangling references.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "refactor: remove dangling references to deleted full-op content in agent prompts"
```

---

## Task 8: Simplify kernel_direct_invoke.md workflow

`kernel_direct_invoke.md` may still reference full-op gate steps. Simplify it.

- [ ] **Step 1: Read workflow file**

```bash
cat teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md | head -100
```

- [ ] **Step 2: Search for full-op references inside**

```bash
grep -n "spec\.json\|gate_check\|validator\|architect\|cross_review\|spec-reviewer" teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
```

- [ ] **Step 3: Edit** the file to remove blocks that use full-op artifacts.

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
git commit -m "refactor: trim full-op references from kernel_direct_invoke workflow"
```

---

## Task 9: Regenerate AGENT.md

- [ ] **Step 1: Run regeneration**

```bash
cd /tmp/pr-slim
python3 scripts/fusion_ops/gen_agent_md.py
```

- [ ] **Step 2: Verify no stale references**

```bash
grep -c "spec-reviewer\|validator\|architect\|cross-reviewer\|new_operator\|modify_operator" teams/ascendc-fusion-ops-team/AGENT.md
```

Expected: 0 or very few.

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/AGENT.md
git commit -m "chore: regenerate AGENT.md after direct-invoke slim"
```

---

## Task 10: Final verification and push

- [ ] **Step 1: Stats**

```bash
cd /tmp/pr-slim
git diff upstream/master --shortstat
```

Target: ~100 files, ~25k insertions (down from ~135 files, 47k).

- [ ] **Step 2: Final dangling references scan**

```bash
grep -rn "spec-reviewer\|cross-reviewer\|architect\|validator\|new_operator\|modify_operator\|generate/\|gate/" teams/ agents/ scripts/ --include="*.md" --include="*.py" | grep -v "superpowers" | head -20
```

Fix any matches before pushing.

- [ ] **Step 3: Push**

```bash
git push origin pr/ascendc-fusion-ops --force
```

- [ ] **Step 4: Clean up worktree**

```bash
cd /mnt/workspace/code/opensource_skill
git worktree remove /tmp/pr-slim
```

---

## Execution notes

- Work entirely in `/tmp/pr-slim` worktree. Do not touch master or any other branch.
- This is a deletion task — no test harness runs. Verification = dangling-reference grep.
- Task 6 (CLAUDE.md rewrite) is the most complex — expect 15-30 minutes of careful editing.
- Tasks 2, 3, 4 are mechanical deletes.
- After push, PR stats should show ~90 files, ~25K lines (down from 139 files, ~47K lines).
