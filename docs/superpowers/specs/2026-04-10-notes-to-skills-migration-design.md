# Notes → Skills Migration Design

**Date**: 2026-04-10
**Scope**: PR branch `pr/ascendc-fusion-ops` only (master unaffected)
**Goal**: Replace self-built `docs/knowledge/notes/` system with references to existing `skills/*/references/`, reducing PR file count by ~76% and eliminating the knowledge toolchain.

---

## Decision Summary

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Knowledge retrieval mechanism | **Remove** search_knowledge.py | Skills references are pre-organized by topic; no need for index-based search |
| docs/knowledge/ directory | **Delete entirely** from PR | Irreplaceable files move to `references/` |
| Workflow knowledge injection | **Sub-agent self-read** | Workflows provide skill directory paths; sub-agents Read as needed |
| API whitelist/reference | **Keep** (move to references/) | Authoritative for API existence verification; no skill equivalent |

---

## Part 1: Deletion List

| Directory/File | Files | ~Lines | Replaced By |
|----------------|-------|--------|-------------|
| `docs/knowledge/notes/api/` | 407 | 11K | `skills/ascendc-api-best-practices/references/` |
| `docs/knowledge/notes/hardware/` | 25 | 3K | `skills/ascendc-npu-arch/references/` |
| `docs/knowledge/notes/pitfalls/` | 36 | 2K | `skills/ascendc-precision-debug/references/` |
| `docs/knowledge/notes/knowledge_cards/` | 25 | 3K | `skills/ascendc-tiling-design/references/` + `skills/ascendc-kernel-develop-workflow/references/` |
| `docs/knowledge/notes/guides/` | 3 | 1K | `skills/ascendc-custom-op-template/references/` |
| `docs/knowledge/notes/MOC.md` | 1 | 501 | N/A (index file) |
| `docs/knowledge/knowledge_index.json` | 1 | 8K | N/A (search index) |
| `docs/knowledge/INDEX.md` | 1 | 50 | N/A |
| `docs/knowledge/VERIFICATION.md` | 1 | 30 | N/A |
| `scripts/fusion_ops/knowledge/` | 11 | 3K | N/A (toolchain) |
| `tests/fusion_ops/test_search_knowledge.py` | 1 | 200 | N/A |

**Total deleted: ~512 files, ~32K lines**

## Part 2: Irreplaceable Files → `references/`

| Source | Target | Reason |
|--------|--------|--------|
| `notes/api_reference/950/` (4 files) | `references/api_reference/950/` | API whitelist + signature reference |
| `notes/api_reference/910b/` (4 files) | `references/api_reference/910b/` | API whitelist + signature reference |
| `notes/conventions/` (8 files) | `references/conventions/` | op_structure_guide, coding_conventions (directly path-referenced by workflows) |
| `notes/operator_cards/` (2 files) | `references/operator_cards/` | Operator templates (read on-demand) |
| `notes/process/` (3 files) | `references/process/` | process_cards (context recovery) |

**Total migrated: 21 files**

## Part 3: Notes Category → Skills Path Mapping

| Former Notes Category | Replacement Skill Path | Usage Phase |
|-----------------------|----------------------|-------------|
| `notes/api/` (407 API signatures) | `skills/ascendc-api-best-practices/references/` | Implementation: API selection |
| `notes/hardware/` (25 hardware specs) | `skills/ascendc-npu-arch/references/` | Design: hardware constraints |
| `notes/pitfalls/` (36 known traps) | `skills/ascendc-precision-debug/references/` | Debug: trap diagnosis |
| `notes/knowledge_cards/` (25 patterns) | `skills/ascendc-tiling-design/references/` + `skills/ascendc-kernel-develop-workflow/references/` | Design: tiling strategy |
| `notes/guides/` (3 programming guides) | `skills/ascendc-custom-op-template/references/` | Implementation: build guidance |

## Part 4: CLAUDE.md Changes

| Section | Change |
|---------|--------|
| Project resources table | Remove knowledge index/cards rows; add skills reference rows |
| Environment detection §4 | Remove "check pending knowledge" |
| Knowledge path conventions | Delete entire section (search_knowledge.py templates); replace with skills path convention |
| Knowledge reflux | Delete entire section (reflux.py no longer exists) |
| Dispatch protocol - knowledge injection | Change from "MasterAgent calls search_knowledge.py" to "sub-agents self-read relevant skill references" |
| Dispatch behavior - injection timing | Simplify to skill path list per phase |
| Rule 2 (active injection) | Change to "sub-agents self-load skill references" |
| Rule 10 (code judgment needs docs) | Keep; change source to skill + api_reference |
| Rule 11 (no hardcoded domain knowledge) | Keep; change source to api_whitelist |
| Rule 14 (knowledge already injected) | Delete (sub-agents read themselves) |
| Rule 16 (reflux after debug) | Delete (no reflux mechanism) |

## Part 5: Workflow File Changes

All three workflow files (`new_operator.md`, `kernel_direct_invoke.md`, `modify_operator.md`):
- Replace all `search_knowledge.py` call templates with skill directory path references
- Knowledge injection templates → "Read `skills/{skill}/references/` as needed"
- Remove knowledge reflux steps at end of workflows

## Part 6: Agent Prompt Changes

| Agent | Change |
|-------|--------|
| `compile-debugger.md` | Update `api_whitelist.md` path to `references/api_reference/` |
| All agents | Remove knowledge self-load protocol sections; replace with skill references |

## Part 7: Expected PR Impact

| Metric | Current PR | After Migration |
|--------|-----------|-----------------|
| File count | 637 | ~150 (-76%) |
| Total lines | 76K | ~40K (-47%) |
| docs/knowledge/ | 521 files | 0 (deleted) |
| Knowledge toolchain | 12 files | 0 |
