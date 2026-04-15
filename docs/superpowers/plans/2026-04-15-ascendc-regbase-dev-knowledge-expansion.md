# Ascendc-Regbase-Dev Knowledge Expansion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expand `ops/skills/ascendc-regbase-dev/` into a deeper standalone knowledge library with layered knowledge directories, index documents for agentic RAG, richer regbase and general Ascend C content, and preserved internal wikilink navigation.

**Architecture:** Keep `ascendc-regbase-dev` as a single shared skill, but reorganize its references subtree into `api`, `patterns`, `pitfalls`, and `dev-experience`. Move current regbase cards into the new layout, curate and rewrite high-quality material from `master`, and add one global index plus one index per first-level subtree so both humans and agents have stable retrieval entry points.

**Tech Stack:** Git worktree, Markdown, shell-based repo tests, `rg`, `find`, existing `ops/skills/*` source materials, generic skill/team structure-content tests

---

## File Structure

### Existing files to modify

- `ops/skills/ascendc-regbase-dev/SKILL.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/precision_guide.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_reference.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_sync.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_whitelist.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_operator_patterns.md`
- `ops/skills/ascendc-regbase-dev/references/reference-ops/catalog.md`
- `ops/skills/ascendc-regbase-dev/references/reference-ops/fusion-selection.md`
- `ops/skills/ascendc-regbase-dev/references/review/review-checklist.md`
- `ops/skills/ascendc-regbase-dev/references/review/fusion-review-checklist.md`
- `ops/skills/ascendc-regbase-dev/templates/regbase-fusion-design-template.md`

### New directories to create

- `ops/skills/ascendc-regbase-dev/references/knowledge/api/`
- `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/`
- `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/`
- `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/`

### New index files to create

- `ops/skills/ascendc-regbase-dev/references/index.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/index.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/api/index.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/index.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/index.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/index.md`
- `ops/skills/ascendc-regbase-dev/references/reference-ops/index.md`
- `ops/skills/ascendc-regbase-dev/references/review/index.md`
- `ops/skills/ascendc-regbase-dev/templates/index.md`

### New knowledge documents to create

- `ops/skills/ascendc-regbase-dev/references/knowledge/api/datacopy_best_practices.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/api/pipeline_and_buffer.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/api/arithmetic_and_reduce.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/api/precision_and_runtime.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/tiling_patterns.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/reduction_patterns.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/broadcast_patterns.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/kernel_design_patterns.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/common_traps.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/symptom_to_cause.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/api_misuse.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/precision_failures.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/regbase_vs_membase_confusions.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/dev_workflow_playbook.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/design_to_impl_playbook.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/precision_debug_playbook.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/fusion_task_playbook.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/review_and_fix_playbook.md`

### Existing files to move or rehome

- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_reference.md` -> `ops/skills/ascendc-regbase-dev/references/knowledge/api/regbase_api_reference.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_sync.md` -> `ops/skills/ascendc-regbase-dev/references/knowledge/api/regbase_api_sync.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_whitelist.md` -> `ops/skills/ascendc-regbase-dev/references/knowledge/api/regbase_api_whitelist.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_operator_patterns.md` -> `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/regbase_operator_patterns.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/precision_guide.md` -> `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/precision_guide.md` or retained as a linked source from `pitfalls/index.md`

### Source files to mine from current master

- `/mnt/workspace/code/opensource_skill/skills/ascendc-api-best-practices/references/api-datacopy.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-api-best-practices/references/api-buffer.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-api-best-practices/references/api-pipeline.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-api-best-practices/references/api-arithmetic.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-api-best-practices/references/api-reduce.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-api-best-practices/references/api-reduce-pattern.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-api-best-practices/references/api-precision.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-api-best-practices/references/api-host-runtime.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-api-best-practices/references/api-restrictions.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-api-best-practices/references/api-repeat-limits.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-tiling-design/references/reduction/*.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-tiling-design/references/elewise/*.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-tiling-design/references/broadcast/*.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-tiling-design/references/index-tracking/*.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-kernel-develop-workflow/references/coding-standards.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-kernel-develop-workflow/references/api-semantic-verification.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-kernel-develop-workflow/references/phase1-design.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-kernel-develop-workflow/references/phase2-implementation.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-kernel-develop-workflow/references/phase3-testing.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-precision-debug/references/common-traps.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-precision-debug/references/best-practices.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-precision-debug/references/binary-search-debug.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-precision-debug/references/diagnosis-workflow.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-precision-debug/references/data-comparison.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-precision-debug/references/case-studies.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-precision-verify/references/precision_methodology.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-precision-verify/references/debug_patterns.md`
- `/mnt/workspace/code/opensource_skill/docs/CANNBot算子生成工程实践.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-task-focus/references/best-practices.md`
- `/mnt/workspace/code/opensource_skill/skills/ascendc-task-focus/references/workflow.md`

### Verification targets

- `bash tests/unit/skills/test-structure.sh`
- `bash tests/unit/skills/test-content.sh`
- `bash tests/unit/teams/test-ops-direct-invoke-regbase.sh`
- `git diff --check`

### Constraints

- Keep `ascendc-regbase-dev` standalone; no final external links to source documents
- Preserve and improve internal markdown links and `[[wikilink]]` navigation
- Add one global index plus one index per first-level subtree
- Prefer high-quality curated rewrites over mechanical bulk copies
- Keep membase notes as compatibility context only; do not turn this into a full membase library

## Task 1: Create the New Knowledge Skeleton and Index System

**Files:**
- Create: `ops/skills/ascendc-regbase-dev/references/index.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/index.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/api/index.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/index.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/index.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/index.md`
- Create: `ops/skills/ascendc-regbase-dev/references/reference-ops/index.md`
- Create: `ops/skills/ascendc-regbase-dev/references/review/index.md`
- Create: `ops/skills/ascendc-regbase-dev/templates/index.md`
- Test: `bash tests/unit/skills/test-structure.sh`

- [ ] **Step 1: Create the four new knowledge directories**

Run:

```bash
mkdir -p \
  ops/skills/ascendc-regbase-dev/references/knowledge/api \
  ops/skills/ascendc-regbase-dev/references/knowledge/patterns \
  ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls \
  ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience
```

- [ ] **Step 2: Write the global index**

Create `ops/skills/ascendc-regbase-dev/references/index.md` with:

```md
# Ascend C Regbase Knowledge Index

This is the top-level retrieval entry for `ascendc-regbase-dev`.

## By Task Stage

- Design: [[knowledge/patterns/index]], [[knowledge/api/index]]
- Walkthrough: [[knowledge/patterns/index]], [[review/index]]
- Implementation: [[knowledge/api/index]], [[knowledge/patterns/index]]
- Review: [[review/index]], [[knowledge/pitfalls/index]]
- Repair: [[knowledge/pitfalls/index]], [[knowledge/dev-experience/review_and_fix_playbook]]
- Debugging: [[knowledge/pitfalls/index]], [[knowledge/dev-experience/precision_debug_playbook]]

## By Knowledge Type

- API: [[knowledge/api/index]]
- Patterns: [[knowledge/patterns/index]]
- Pitfalls: [[knowledge/pitfalls/index]]
- Development Experience: [[knowledge/dev-experience/index]]
- Reference Operators: [[reference-ops/index]]
- Review Checklists: [[review/index]]
- Templates: [[../templates/index]]

## By Platform Context

- Regbase-first path: [[knowledge/api/regbase_api_reference]], [[knowledge/patterns/regbase_operator_patterns]]
- Membase compatibility context: [[knowledge/pitfalls/regbase_vs_membase_confusions]], [[knowledge/api/precision_and_runtime]]

## Common Questions

- API uncertainty: [[knowledge/api/index]]
- Precision failures: [[knowledge/pitfalls/precision_failures]]
- Sync issues: [[knowledge/api/regbase_api_sync]], [[knowledge/pitfalls/symptom_to_cause]]
- Fusion reference mismatch: [[reference-ops/catalog]], [[reference-ops/fusion-selection]]
- Regbase vs membase confusion: [[knowledge/pitfalls/regbase_vs_membase_confusions]]
```

- [ ] **Step 3: Write local subtree indexes**

Create:

- `ops/skills/ascendc-regbase-dev/references/knowledge/index.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/api/index.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/index.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/index.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/index.md`
- `ops/skills/ascendc-regbase-dev/references/reference-ops/index.md`
- `ops/skills/ascendc-regbase-dev/references/review/index.md`
- `ops/skills/ascendc-regbase-dev/templates/index.md`

Each index must contain:

- a one-sentence description of the subtree
- a flat document list
- “when to read this” bullets
- related-document wikilinks

- [ ] **Step 4: Update `SKILL.md` to point to the new indexes**

Update `ops/skills/ascendc-regbase-dev/SKILL.md` so the usage order points to:

- `references/index.md`
- `references/knowledge/index.md`
- `references/reference-ops/index.md`
- `references/review/index.md`
- `templates/index.md`

Keep the current branch semantics intact.

- [ ] **Step 5: Run structure validation**

Run:

```bash
bash tests/unit/skills/test-structure.sh
```

Expected:

- PASS
- new directories and index files do not break skill structure or link validity

- [ ] **Step 6: Commit**

Run:

```bash
git add \
  ops/skills/ascendc-regbase-dev/SKILL.md \
  ops/skills/ascendc-regbase-dev/references/index.md \
  ops/skills/ascendc-regbase-dev/references/knowledge \
  ops/skills/ascendc-regbase-dev/references/reference-ops/index.md \
  ops/skills/ascendc-regbase-dev/references/review/index.md \
  ops/skills/ascendc-regbase-dev/templates/index.md
git commit -m "docs: add regbase knowledge indexes"
```

## Task 2: Rehome Existing Regbase Documents Into the New Layout

**Files:**
- Modify/move: `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_reference.md`
- Modify/move: `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_sync.md`
- Modify/move: `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_whitelist.md`
- Modify/move: `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_operator_patterns.md`
- Modify/move: `ops/skills/ascendc-regbase-dev/references/knowledge/precision_guide.md`
- Modify: all new indexes that reference these files
- Test: `bash tests/unit/skills/test-content.sh`

- [ ] **Step 1: Move regbase API cards into `knowledge/api/`**

Run:

```bash
mv ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_reference.md \
   ops/skills/ascendc-regbase-dev/references/knowledge/api/regbase_api_reference.md
mv ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_sync.md \
   ops/skills/ascendc-regbase-dev/references/knowledge/api/regbase_api_sync.md
mv ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_whitelist.md \
   ops/skills/ascendc-regbase-dev/references/knowledge/api/regbase_api_whitelist.md
```

- [ ] **Step 2: Move the regbase pattern card into `knowledge/patterns/`**

Run:

```bash
mv ops/skills/ascendc-regbase-dev/references/knowledge/regbase_operator_patterns.md \
   ops/skills/ascendc-regbase-dev/references/knowledge/patterns/regbase_operator_patterns.md
```

- [ ] **Step 3: Rehome `precision_guide.md`**

Choose one stable final location and update references consistently. Recommended:

```bash
mv ops/skills/ascendc-regbase-dev/references/knowledge/precision_guide.md \
   ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/precision_guide.md
```

Then update all links under `ascendc-regbase-dev` that point to the old path.

- [ ] **Step 4: Update all local links and wikilinks**

Run:

```bash
rg -n "regbase_api_reference|regbase_api_sync|regbase_api_whitelist|regbase_operator_patterns|precision_guide" \
  ops/skills/ascendc-regbase-dev
```

Update every stale path so links resolve to the new directory structure.

- [ ] **Step 5: Refresh indexes to reflect moved files**

Ensure:

- `references/knowledge/api/index.md` lists the three regbase API cards
- `references/knowledge/patterns/index.md` lists `regbase_operator_patterns.md`
- `references/knowledge/pitfalls/index.md` includes `precision_guide.md` or an explicit equivalent
- `references/index.md` points to the new locations

- [ ] **Step 6: Run content validation**

Run:

```bash
bash tests/unit/skills/test-content.sh
```

Expected:

- PASS
- link checks remain green after the moves

- [ ] **Step 7: Commit**

Run:

```bash
git add ops/skills/ascendc-regbase-dev
git commit -m "docs: reorganize regbase knowledge layout"
```

## Task 3: Add the Curated API Library

**Files:**
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/api/datacopy_best_practices.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/api/pipeline_and_buffer.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/api/arithmetic_and_reduce.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/api/precision_and_runtime.md`
- Modify: `ops/skills/ascendc-regbase-dev/references/knowledge/api/index.md`
- Test: `bash tests/unit/skills/test-content.sh`

- [ ] **Step 1: Write `datacopy_best_practices.md`**

Curate from:

- `api-datacopy.md`
- `api-restrictions.md`

Include:

- `DataCopy` vs `DataCopyPad`
- alignment rules
- non-aligned transfer pitfalls
- copy-in / copy-out consistency
- related wikilinks to `[[pipeline_and_buffer]]` and `[[../pitfalls/api_misuse]]`

- [ ] **Step 2: Write `pipeline_and_buffer.md`**

Curate from:

- `api-buffer.md`
- `api-pipeline.md`

Include:

- queue / buffer management
- synchronization points
- common pipeline invariants
- regbase compatibility notes where relevant

- [ ] **Step 3: Write `arithmetic_and_reduce.md`**

Curate from:

- `api-arithmetic.md`
- `api-reduce.md`
- `api-reduce-pattern.md`

Include:

- arithmetic API decision hints
- reduction API constraints
- reduction-related stability concerns
- links to `[[../patterns/reduction_patterns]]`

- [ ] **Step 4: Write `precision_and_runtime.md`**

Curate from:

- `api-precision.md`
- `api-host-runtime.md`
- `api-repeat-limits.md`

Include:

- precision-sensitive API guidance
- host runtime and device capability notes
- repeat limits and scaling constraints
- membase compatibility context without pretending this file is a full membase manual

- [ ] **Step 5: Update the API index**

Ensure `knowledge/api/index.md` contains all seven API files with retrieval-oriented descriptions and wikilinks.

- [ ] **Step 6: Run content validation**

Run:

```bash
bash tests/unit/skills/test-content.sh
```

Expected:

- PASS
- all links under `knowledge/api/` resolve

- [ ] **Step 7: Commit**

Run:

```bash
git add \
  ops/skills/ascendc-regbase-dev/references/knowledge/api \
  ops/skills/ascendc-regbase-dev/references/index.md \
  ops/skills/ascendc-regbase-dev/references/knowledge/index.md
git commit -m "docs: expand regbase api knowledge pack"
```

## Task 4: Add the Pattern Library

**Files:**
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/tiling_patterns.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/reduction_patterns.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/broadcast_patterns.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/kernel_design_patterns.md`
- Modify: `ops/skills/ascendc-regbase-dev/references/knowledge/patterns/index.md`
- Test: `bash tests/unit/skills/test-content.sh`

- [ ] **Step 1: Write `tiling_patterns.md`**

Curate from tiling design sources for:

- elewise tiling
- general tiling heuristics
- regbase-relevant partitioning reminders

- [ ] **Step 2: Write `reduction_patterns.md`**

Curate from reduction sources for:

- full-load vs split patterns
- multi-pass reduction decisions
- index-tracking implications when relevant

- [ ] **Step 3: Write `broadcast_patterns.md`**

Curate from broadcast and index-tracking sources for:

- broadcast forms
- shape/layout assumptions
- pattern selection boundaries

- [ ] **Step 4: Write `kernel_design_patterns.md`**

Curate from workflow references for:

- design-phase API semantic verification
- implementation-phase pattern translation
- testing-phase design expectations

- [ ] **Step 5: Update the patterns index**

Ensure `knowledge/patterns/index.md` lists:

- `regbase_operator_patterns.md`
- `tiling_patterns.md`
- `reduction_patterns.md`
- `broadcast_patterns.md`
- `kernel_design_patterns.md`

- [ ] **Step 6: Run content validation**

Run:

```bash
bash tests/unit/skills/test-content.sh
```

Expected:

- PASS

- [ ] **Step 7: Commit**

Run:

```bash
git add ops/skills/ascendc-regbase-dev/references/knowledge/patterns
git commit -m "docs: add regbase pattern library"
```

## Task 5: Add the Pitfalls Library

**Files:**
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/common_traps.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/symptom_to_cause.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/api_misuse.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/precision_failures.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/regbase_vs_membase_confusions.md`
- Modify: `ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls/index.md`
- Test: `bash tests/unit/skills/test-content.sh`

- [ ] **Step 1: Write `common_traps.md`**

Curate from:

- `common-traps.md`
- `best-practices.md`

Focus on the highest-frequency failures that repeatedly appear in operator work.

- [ ] **Step 2: Write `symptom_to_cause.md`**

Curate from:

- `binary-search-debug.md`
- `diagnosis-workflow.md`

Organize as:

- symptom
- likely causes
- first checks
- related docs

- [ ] **Step 3: Write `api_misuse.md`**

Curate from:

- API restrictions
- repeat-limit notes
- common API misuse examples

- [ ] **Step 4: Write `precision_failures.md`**

Curate from:

- `precision_methodology.md`
- `debug_patterns.md`
- `data-comparison.md`
- `case-studies.md`

- [ ] **Step 5: Write `regbase_vs_membase_confusions.md`**

Synthesize:

- regbase-vs-membase confusion points from current regbase cards
- selected traps from API and pattern sources
- clear “what belongs where” guidance

- [ ] **Step 6: Update the pitfalls index**

Ensure `knowledge/pitfalls/index.md` provides:

- direct entry by symptom
- direct entry by mistake type
- links to `precision_guide.md` and related docs

- [ ] **Step 7: Run content validation**

Run:

```bash
bash tests/unit/skills/test-content.sh
```

Expected:

- PASS

- [ ] **Step 8: Commit**

Run:

```bash
git add ops/skills/ascendc-regbase-dev/references/knowledge/pitfalls
git commit -m "docs: add regbase pitfalls library"
```

## Task 6: Add the Development Experience Library

**Files:**
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/dev_workflow_playbook.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/design_to_impl_playbook.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/precision_debug_playbook.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/fusion_task_playbook.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/review_and_fix_playbook.md`
- Modify: `ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience/index.md`
- Test: `bash tests/unit/skills/test-content.sh`

- [ ] **Step 1: Write `dev_workflow_playbook.md`**

Curate from:

- `CANNBot算子生成工程实践.md`
- `ascendc-task-focus` workflow material

Focus on end-to-end working style for regbase direct-invoke development.

- [ ] **Step 2: Write `design_to_impl_playbook.md`**

Curate from:

- workflow phase docs
- engineering-practice notes

Focus on turning accepted design into stable implementation work.

- [ ] **Step 3: Write `precision_debug_playbook.md`**

Curate from:

- precision debug best practices
- diagnosis workflow

Focus on operational debugging loops rather than pure theory.

- [ ] **Step 4: Write `fusion_task_playbook.md`**

Curate from:

- current regbase reference-ops guidance
- existing regbase branch behavior

Focus on how to proceed when references are strong, weak, or absent.

- [ ] **Step 5: Write `review_and_fix_playbook.md`**

Curate from:

- review/fix habits from workflow and debugging sources

Focus on how to respond to findings without regressing branch semantics.

- [ ] **Step 6: Update the dev-experience index**

Ensure `knowledge/dev-experience/index.md` supports retrieval by:

- workflow phase
- debugging phase
- fusion phase
- review/fix phase

- [ ] **Step 7: Run content validation**

Run:

```bash
bash tests/unit/skills/test-content.sh
```

Expected:

- PASS

- [ ] **Step 8: Commit**

Run:

```bash
git add ops/skills/ascendc-regbase-dev/references/knowledge/dev-experience
git commit -m "docs: add regbase development experience library"
```

## Task 7: Refresh Reference-Ops, Review, and Templates for the Expanded Library

**Files:**
- Modify: `ops/skills/ascendc-regbase-dev/references/reference-ops/catalog.md`
- Modify: `ops/skills/ascendc-regbase-dev/references/reference-ops/fusion-selection.md`
- Modify: `ops/skills/ascendc-regbase-dev/references/review/review-checklist.md`
- Modify: `ops/skills/ascendc-regbase-dev/references/review/fusion-review-checklist.md`
- Modify: `ops/skills/ascendc-regbase-dev/templates/regbase-fusion-design-template.md`
- Modify: local index files in `reference-ops/`, `review/`, and `templates/`
- Test: `bash tests/unit/skills/test-content.sh`

- [ ] **Step 1: Update `reference-ops/index.md`**

Add retrieval-oriented descriptions for:

- `catalog.md`
- `fusion-selection.md`
- `case-notes/README.md`

- [ ] **Step 2: Update `review/index.md`**

Add local entry points for:

- `review-checklist.md`
- `fusion-review-checklist.md`

Include short “when to read” guidance.

- [ ] **Step 3: Update `templates/index.md`**

Add a template entry for `regbase-fusion-design-template.md` and explain when it should be used.

- [ ] **Step 4: Refresh cross-links**

Ensure:

- review docs link back to relevant API/pitfall/pattern docs
- reference-ops docs link to pattern and dev-experience playbooks
- template links point to the local reference-ops and review indexes

- [ ] **Step 5: Run content validation**

Run:

```bash
bash tests/unit/skills/test-content.sh
```

Expected:

- PASS

- [ ] **Step 6: Commit**

Run:

```bash
git add \
  ops/skills/ascendc-regbase-dev/references/reference-ops \
  ops/skills/ascendc-regbase-dev/references/review \
  ops/skills/ascendc-regbase-dev/templates
git commit -m "docs: refresh regbase review and reference indexes"
```

## Task 8: Final Link Sweep and Verification

**Files:**
- Modify: any remaining stale links under `ops/skills/ascendc-regbase-dev/`
- Test: `bash tests/unit/skills/test-structure.sh`
- Test: `bash tests/unit/skills/test-content.sh`
- Test: `bash tests/unit/teams/test-ops-direct-invoke-regbase.sh`
- Test: `git diff --check`

- [ ] **Step 1: Sweep for stale paths**

Run:

```bash
rg -n "references/knowledge/|ops/teams/ops-direct-invoke|910b_membase_|\\[\\[.*\\]\\]" \
  ops/skills/ascendc-regbase-dev
```

Update any stale paths or broken wikilinks.

- [ ] **Step 2: Run the full verification set**

Run:

```bash
bash tests/unit/skills/test-structure.sh
bash tests/unit/skills/test-content.sh
bash tests/unit/teams/test-ops-direct-invoke-regbase.sh
git diff --check
```

Expected:

- all commands PASS

- [ ] **Step 3: Commit**

Run:

```bash
git add ops/skills/ascendc-regbase-dev
git commit -m "docs: finalize regbase knowledge expansion"
```

## Self-Review

Spec coverage:

- directory expansion is covered by Task 1 and Task 2
- API expansion is covered by Task 3
- patterns expansion is covered by Task 4
- pitfalls expansion is covered by Task 5
- dev-experience expansion is covered by Task 6
- index and link integrity are covered by Task 1, Task 7, and Task 8

Placeholder scan:

- no TODO/TBD placeholders remain in tasks
- all tasks include exact file paths and verification commands

Type consistency:

- directory names and filenames match the approved design
- moved files and new indexes are referenced consistently across tasks

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-04-15-ascendc-regbase-dev-knowledge-expansion.md`. Two execution options:

1. Subagent-Driven (recommended) - I dispatch a fresh subagent per task, review between tasks, fast iteration
2. Inline Execution - Execute tasks in this session using executing-plans, batch execution with checkpoints

Which approach?
