# Prompt System Overhaul Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restructure all agent prompts to a standardized 7-section template with shared components, behavioral shaping, and split dispatch templates.

**Architecture:** Extract common prompt sections into 2 shared files (`_shared/behavior-and-discipline.md`, `_shared/resource-and-knowledge.md`). Rewrite 8 agent prompts to a standard S1-S7 structure. Split monolithic dispatch template into per-phase files. Add behavioral shaping layer adapted from Claude Code.

**Spec:** `docs/superpowers/specs/2026-04-01-prompt-system-overhaul-design.md`

**Key paths:**
- Agent prompts: `agents/ascendc-fusion-ops/`
- Shared components: `agents/ascendc-fusion-ops/_shared/` (new)
- Dispatch templates: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md` → `dispatch-templates/` (new dir)
- MasterAgent: `teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md`

---

### Task 1: Create shared component — `behavior-and-discipline.md`

**Files:**
- Create: `agents/ascendc-fusion-ops/_shared/behavior-and-discipline.md`

- [ ] **Step 1: Create `_shared/` directory and write `behavior-and-discipline.md`**

Write the file with two parts as specified in the design spec Module 3:
- **Part A — 行为准则**: 5 sections (输出风格, 如实汇报, 错误处理策略, 代码风格约束, 模型特定校准)
- **Part B — 通用纪律规则**: 4 sections (通用 HARD-GATE, 通用 Red Flags, 通用思维拦截表, op_issues.json 协议)

Content is fully defined in the spec — copy verbatim from the two ```` ```markdown ```` blocks in Module 3, merging them into a single file with a clear `---` separator between Part A and Part B.

- [ ] **Step 2: Verify file structure**

Read the created file and confirm:
- Part A has 5 numbered sections
- Part B has 4 numbered sections
- 思维拦截表 has 10 rows
- model_tier calibration uses parameter-based approach (not hardcoded agent names)

- [ ] **Step 3: Commit**

```bash
git add agents/ascendc-fusion-ops/_shared/behavior-and-discipline.md
git commit -m "feat(prompts): add shared behavior and discipline component"
```

---

### Task 2: Create shared component — `resource-and-knowledge.md`

**Files:**
- Create: `agents/ascendc-fusion-ops/_shared/resource-and-knowledge.md`
- Reference: existing agent prompts for dedup (read `agents/ascendc-fusion-ops/implementer/main.md` lines 17-82, `agents/ascendc-fusion-ops/validator.md` lines 13-84, `agents/ascendc-fusion-ops/cross-reviewer.md` lines 15-62)

- [ ] **Step 1: Read existing resource/knowledge sections from 3 agents**

Read the "自助资源协议" and "知识检索协议" sections from implementer/main.md, validator.md, and cross-reviewer.md. Identify the common content vs agent-specific content.

- [ ] **Step 2: Write `resource-and-knowledge.md`**

Merge the common parts into one file with two parts:
- **Part A — 输入与资源协议**: Path-Only 原则, 标准启动步骤 (5 steps), PLATFORM_DIR 说明, 项目路径常量, 备选知识查询
- **Part B — 知识检索协议**: Proactive 协议 (knowledge_match.py command template), Reactive 协议 (通用触发条件表), 上下文防溢出策略

Use the spec's Module 2 content as the definitive structure. Fill in details from the actual agent prompts read in Step 1.

- [ ] **Step 3: Verify completeness**

Confirm the file covers all common elements that currently appear in ≥3 agent prompts. Check that no agent-specific content leaked in (e.g., specific file paths like `api_whitelist.md` — those belong in each agent's S3 supplement).

- [ ] **Step 4: Commit**

```bash
git add agents/ascendc-fusion-ops/_shared/resource-and-knowledge.md
git commit -m "feat(prompts): add shared resource and knowledge protocol component"
```

---

### Task 3: Restructure `architect.md` (largest gap — needs S2, S3, S6)

This is the first agent restructure, so it sets the pattern for all subsequent tasks.

**Files:**
- Modify: `agents/ascendc-fusion-ops/architect.md`

- [ ] **Step 1: Read current `architect.md`**

Read `agents/ascendc-fusion-ops/architect.md` in full. Note what exists and what's missing relative to the S1-S7 template.

- [ ] **Step 2: Rewrite to standard template**

Restructure to 7 sections:
- **S1**: Extract role from current content. Add ❌ boundaries (不修改代码, 不修改 spec/design, 不执行编译/测试). Add 调用时机.
- **S2**: Add `Read("agents/ascendc-fusion-ops/_shared/behavior-and-discipline.md")` reference.
- **S3**: Add `Read("agents/ascendc-fusion-ops/_shared/resource-and-knowledge.md")` reference. Note: architect has minimal resource needs (no PLATFORM_DIR knowledge files needed for system change review).
- **S4**: Restructure current review dimensions and output format into workflow steps.
- **S5**: Formalize output format (currently informal). Define JSON structure for `reviews/review_N.json`.
- **S6**: Create full discipline section — HARD-GATE (must Read all changed files before reviewing), Red Flags (scope creep beyond change review), Rationalizations table (at least 3 entries).
- **S7**: Not needed for architect.

- [ ] **Step 3: Verify S1-S6 all present**

Read the rewritten file. Confirm all 6 required sections exist with correct numbering and references.

- [ ] **Step 4: Commit**

```bash
git add agents/ascendc-fusion-ops/architect.md
git commit -m "refactor(prompts): restructure architect.md to standard template"
```

---

### Task 4: Restructure `compile-debugger.md`

**Files:**
- Modify: `agents/ascendc-fusion-ops/compile-debugger.md`

- [ ] **Step 1: Read current file**

Read `agents/ascendc-fusion-ops/compile-debugger.md` in full.

- [ ] **Step 2: Rewrite to standard template**

- **S1**: Compact existing role/boundary into standard format.
- **S2**: Add shared behavior reference.
- **S3**: Replace duplicated resource protocol with shared reference. Keep agent-specific extras (compile error logs, fix_state.md).
- **S4**: Preserve existing diagnostic protocol, decision tree, error classification, phase parameters. This is the core — don't change logic, only restructure headings.
- **S5**: Preserve existing `debug_report.md` format.
- **S6**: Restructure existing HARD-GATE and Red Flags into standard format. Add Rationalizations table if missing.

- [ ] **Step 3: Verify no logic changes in S4**

Diff the S4 workflow content against the original diagnostic protocol. Confirm no steps were lost or reordered.

- [ ] **Step 4: Commit**

```bash
git add agents/ascendc-fusion-ops/compile-debugger.md
git commit -m "refactor(prompts): restructure compile-debugger.md to standard template"
```

---

### Task 5: Restructure `cross-reviewer.md`

**Files:**
- Modify: `agents/ascendc-fusion-ops/cross-reviewer.md`

- [ ] **Step 1: Read current file and rewrite to standard template**

Read `agents/ascendc-fusion-ops/cross-reviewer.md`. Restructure:
- **S1**: Role + boundaries from sections 1.
- **S2**: Shared behavior reference.
- **S3**: Replace section 2 (自助资源协议) with shared reference. Keep agent-specific: knowledge_match.py `--agent cross_reviewer` parameter.
- **S4**: Preserve sections 3-5 (审查方法论, design_review mode, code_review mode) as-is.
- **S5**: Preserve existing JSON output format.
- **S6**: Restructure existing discipline rules and rationalizations table.

- [ ] **Step 2: Commit**

```bash
git add agents/ascendc-fusion-ops/cross-reviewer.md
git commit -m "refactor(prompts): restructure cross-reviewer.md to standard template"
```

---

### Task 6: Restructure `spec-reviewer.md`

**Files:**
- Modify: `agents/ascendc-fusion-ops/spec-reviewer.md`

- [ ] **Step 1: Read current file and rewrite to standard template**

Read `agents/ascendc-fusion-ops/spec-reviewer.md`. Restructure:
- **S1**: Role + boundaries.
- **S2**: Shared behavior reference.
- **S3**: Replace resource/knowledge protocol with shared reference. Keep agent-specific file list (op_structure_guide, pitfalls_dtype, api_whitelist).
- **S4**: Preserve 审查模式 (phase1_lite vs full) and 8-check workflow — this is the core.
- **S5**: Preserve `spec_review.json` output format.
- **S6**: Restructure existing HARD-GATE, Red Flags, Rationalizations.
- **S7**: Add condition: `review_mode == "phase1_lite"` → only Check 3, 7, 8.

- [ ] **Step 2: Commit**

```bash
git add agents/ascendc-fusion-ops/spec-reviewer.md
git commit -m "refactor(prompts): restructure spec-reviewer.md to standard template"
```

---

### Task 7: Restructure `precision-debugger.md`

**Files:**
- Modify: `agents/ascendc-fusion-ops/precision-debugger.md`

- [ ] **Step 1: Read current file and rewrite to standard template**

Read `agents/ascendc-fusion-ops/precision-debugger.md`. Restructure:
- **S1**: Role + boundaries.
- **S2**: Shared behavior reference.
- **S3**: Replace resource/knowledge protocol with shared reference. Keep agent-specific extras (precision_report.json, hardware_spec.md).
- **S4**: Preserve diagnostic protocol, precision error types (6 categories), failure_origin classification — don't change logic.
- **S5**: Preserve `precision_debug_report.md` output format.
- **S6**: Restructure existing HARD-GATE and Red Flags.

- [ ] **Step 2: Commit**

```bash
git add agents/ascendc-fusion-ops/precision-debugger.md
git commit -m "refactor(prompts): restructure precision-debugger.md to standard template"
```

---

### Task 8: Restructure `validator.md`

**Files:**
- Modify: `agents/ascendc-fusion-ops/validator.md`

- [ ] **Step 1: Read current file and rewrite to standard template**

Read `agents/ascendc-fusion-ops/validator.md`. Restructure:
- **S1**: Role + boundaries (不直接修改算子代码, 不修改 spec/design).
- **S2**: Shared behavior reference.
- **S3**: Replace resource/knowledge protocol with shared reference. Keep agent-specific (pitfalls files list, api_whitelist path, 参考算子测试目录).
- **S4**: Preserve 5-phase verification flow and cross-file consistency checks (40+ items) — don't change logic.
- **S5**: Preserve existing validation report output format.
- **S6**: Restructure existing HARD-GATE and constraints.

- [ ] **Step 2: Commit**

```bash
git add agents/ascendc-fusion-ops/validator.md
git commit -m "refactor(prompts): restructure validator.md to standard template"
```

---

### Task 9: Restructure `tester.md` (largest file — 1168 lines)

**Files:**
- Modify: `agents/ascendc-fusion-ops/tester.md`

- [ ] **Step 1: Read current file in full**

Read `agents/ascendc-fusion-ops/tester.md` (1168 lines). This is the largest prompt — identify clearly which parts are: duplicated resource/knowledge protocol (to remove), core workflow (to keep in S4), and output format (to keep in S5).

- [ ] **Step 2: Rewrite to standard template**

- **S1**: Role + boundaries.
- **S2**: Shared behavior reference.
- **S3**: Replace resource/knowledge protocol with shared reference. Keep agent-specific (test method selection references, TTK/cannsim tool paths).
- **S4**: Preserve test method selection, knowledge resources, execution phases (Pre-flight/Post-verify/Provenance), Phase 1-4 workflow. Tighten structure but don't remove steps.
- **S5**: Preserve `precision_report.json` output format.
- **S6**: Restructure constraints into standard HARD-GATE/Red Flags/Rationalizations.

- [ ] **Step 3: Verify line count reduction**

The rewritten file should be significantly shorter than 1168 lines due to removing duplicated protocol sections. If not, something wasn't properly extracted to shared components.

- [ ] **Step 4: Commit**

```bash
git add agents/ascendc-fusion-ops/tester.md
git commit -m "refactor(prompts): restructure tester.md to standard template"
```

---

### Task 10: Restructure `implementer/main.md`

**Files:**
- Modify: `agents/ascendc-fusion-ops/implementer/main.md`

- [ ] **Step 1: Read current file**

Read `agents/ascendc-fusion-ops/implementer/main.md` (786 lines).

- [ ] **Step 2: Rewrite to standard template**

- **S1**: Compact CRITICAL RULES and 职责边界 into standard format. Keep the 4 critical rules as-is (they are implementer-specific HARD-GATEs).
- **S2**: Shared behavior reference.
- **S3**: Replace 自助资源协议 (lines 17-82) and 知识检索协议 (lines 55-82) with shared reference. Keep agent-specific: reading order (api_reference, coding_conventions, etc.), 备选知识查询.
- **S4**: Preserve 单 Task 执行模式 and 执行流程 — this is the core.
- **S5**: Preserve 返回格式.
- **S6**: Move 4 critical rules here as HARD-GATEs. Add Red Flags and Rationalizations.
- **S7**: Preserve existing 条件模块加载 section (platform + pattern modules) exactly as-is.

- [ ] **Step 3: Verify conditional module loading preserved**

Read `agents/ascendc-fusion-ops/implementer/main.md` section S7 and confirm all platform modules (910b, 950-regbase, 950-dag, dual-platform) and pattern modules (norm, loss-dag, index, foreach, activation-membase) are listed with their trigger conditions unchanged.

- [ ] **Step 4: Commit**

```bash
git add agents/ascendc-fusion-ops/implementer/main.md
git commit -m "refactor(prompts): restructure implementer/main.md to standard template"
```

---

### Task 11: Split `dispatch-templates.md` into per-phase files

**Files:**
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/README.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/data-collection.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/phase1-implement.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/phase2-implement.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/review-chain.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/validation.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/testing.md`
- Create: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/precision-debug-loop.md`
- Reference: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md` (original, read first)

- [ ] **Step 1: Read original `dispatch-templates.md` in full**

Read `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md` (889 lines). Map each section to the target file:
- 知识加载策略 → README.md
- 资料搜集模板 (5 templates) → data-collection.md
- Phase 1 单 Task 实现模板 + 编译验证 → phase1-implement.md
- Phase 2 实现模板 + 编译 + gate check → phase2-implement.md
- Spec review + cross-reviewer dispatch → review-chain.md
- Validator dispatch → validation.md
- Tester dispatch + 结果解析 → testing.md
- 精度调试循环 → precision-debug-loop.md

- [ ] **Step 2: Create README.md**

Write the index file as specified in the spec (Module 4.2). Include the 知识加载策略 section from the original file header.

- [ ] **Step 3: Create all 7 template files**

Split the original content into the 7 files. Rules:
- Preserve all template text and variable placeholders exactly
- Each file gets a header explaining which workflow step it serves
- No content should be lost — every line from the original must appear in exactly one target file

- [ ] **Step 4: Verify completeness — diff original vs split**

Concatenate all 7 template files + README.md knowledge strategy section. Compare total line count against original 889 lines. Ensure no templates were dropped.

- [ ] **Step 5: Commit (keep original file for now)**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/
git commit -m "feat(prompts): split dispatch-templates into per-phase files"
```

> Note: original dispatch-templates.md is NOT deleted yet — it stays as rollback safety until Task 13 validates the split.

---

### Task 12: Update CLAUDE.md with behavioral shaping and dispatch references

> **Dependency**: Task 13 (gen_agent_md.py) MUST be completed immediately after this task to keep agent.md in sync with CLAUDE.md. Do not commit other work between Task 12 and Task 13.

**Files:**
- Modify: `teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md`

- [ ] **Step 1: Read current CLAUDE.md**

Read `teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md` in full.

- [ ] **Step 2: Add 调度行为准则 section**

Insert the "调度行为准则" section (from spec Module 4.1) after the "关键规则" section. Content:
- 调度前 (confirm platform, confirm input artifacts exist)
- 调度时 (use dispatch-templates/, Read before dispatch, Path-Only)
- 子 Agent 返回后 (check output, handle FAIL/DEVIATION)
- 错误处理 (analyze error type, max 2 retries)

- [ ] **Step 3: Update dispatch template references**

Change all references from `references/dispatch-templates.md` to `references/dispatch-templates/` directory, and update the "按需加载" instruction to reference `dispatch-templates/README.md` as the index.

- [ ] **Step 4: Commit**

```bash
git add teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md
git commit -m "feat(prompts): add behavioral shaping and update dispatch refs in CLAUDE.md"
```

---

### Task 13: Create `gen_agent_md.py` and generate `agent.md`

**Files:**
- Create: `scripts/fusion_ops/gen_agent_md.py`
- Modify: `teams/ascendc-ascendc-fusion-ops-team/agent.md` (regenerated)

- [ ] **Step 1: Read current CLAUDE.md and agent.md, identify differences**

Read both files. Catalog every difference between them. This becomes the transformation ruleset:
- Lines mentioning `AskUserQuestion` → remove
- "确认后再调用下一个" and similar interactive phrases → remove or replace
- 模型分层表 → remove
- "交互模式" section → replace with 全自动模式 description
- Any other interactive-only content

- [ ] **Step 2: Write `gen_agent_md.py`**

Create a Python script that:
1. Reads CLAUDE.md
2. Applies regex-based transformations (remove/replace patterns from Step 1)
3. Adds a header comment: `<!-- Auto-generated from CLAUDE.md by gen_agent_md.py. Do not edit manually. -->`
4. Writes to agent.md

- [ ] **Step 3: Run the script and verify output**

```bash
python scripts/fusion_ops/gen_agent_md.py
```

Diff the generated agent.md against the current agent.md. Verify the differences are only the expected transformations.

- [ ] **Step 4: Commit**

```bash
git add scripts/fusion_ops/gen_agent_md.py teams/ascendc-ascendc-fusion-ops-team/agent.md
git commit -m "feat(prompts): add gen_agent_md.py for auto-generating agent.md"
```

---

### Task 14: Delete original dispatch-templates.md and final verification

**Files:**
- Delete: `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md`
- Verify: all modified files

- [ ] **Step 1: Verify all agent prompts have S1-S6 structure**

Read each of the 8 restructured agent prompts. For each, confirm:
- S1 (角色与边界) exists
- S2 references `_shared/behavior-and-discipline.md`
- S3 references `_shared/resource-and-knowledge.md`
- S4 (核心工作流程) exists with domain content
- S5 (输出规范) exists
- S6 (纪律体系) exists with HARD-GATE + Red Flags + Rationalizations
- S7 (条件模块加载) exists for: implementer/main.md (platform + pattern modules), spec-reviewer.md (phase1_lite mode). Other agents may omit S7.

- [ ] **Step 2: Verify dispatch-templates/ completeness**

Read `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates/README.md`. Confirm all 7 template files are listed. Spot-check 2-3 template files to confirm variable placeholders are intact.

- [ ] **Step 3: Verify CLAUDE.md references are updated**

Grep CLAUDE.md for any remaining references to the old `dispatch-templates.md` (should be zero).

- [ ] **Step 4: Delete original dispatch-templates.md**

```bash
git rm teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md
```

- [ ] **Step 5: Final commit**

```bash
git commit -m "refactor(prompts): remove original dispatch-templates.md, overhaul complete"
```
