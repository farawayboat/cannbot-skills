# Notes → Skills Migration Design (v2: Dual-Mode)

**Date**: 2026-04-10
**Scope**: PR branch `pr/ascendc-fusion-ops` only (master unaffected)
**Goal**: Replace `docs/knowledge/notes/` with references to existing `skills/*/references/`, while preserving the ability to switch back to a full notes-based knowledge repo via config.

---

## Decision Summary

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Knowledge mode | **Dual-mode**: `skills` (default) / `repo` (opt-in) | PR lightweight; future knowledge repo supported |
| Config mechanism | `config.yaml` `knowledge.mode` field | Consistent with existing config pattern (design_mode, context.length) |
| docs/knowledge/ | **Delete from PR** | Notes content replaced by skills; irreplaceable files move to `references/` |
| Knowledge toolchain | **Keep** scripts/fusion_ops/knowledge/ | Required for `repo` mode; dormant in `skills` mode |
| API signatures | **Not kept**; use SDK headers (`$ASCEND_HOME_PATH/include/`) | Skills have usage guides, not signatures; Rule 15 already requires header Grep |
| Workflow knowledge injection | **Sub-agent self-read** in skills mode; **MasterAgent search_knowledge.py** in repo mode | Conditional per mode |

---

## Part 1: Config Schema

New field in `config.yaml`:

```yaml
knowledge:
  mode: skills       # "skills" | "repo"
  repo_path: ""      # Required when mode=repo. Path to knowledge repo (contains notes/ + knowledge_index.json)
```

MasterAgent reads this at session start, sets `knowledge_mode`. All downstream behavior branches on this value.

---

## Part 2: Deletion List (from PR branch only)

| Directory/File | Files | ~Lines | Reason |
|----------------|-------|--------|--------|
| `docs/knowledge/notes/api/` | 407 | 11K | Replaced by `skills/ascendc-api-best-practices/references/` + SDK headers |
| `docs/knowledge/notes/hardware/` | 25 | 3K | Replaced by `skills/ascendc-npu-arch/references/` |
| `docs/knowledge/notes/pitfalls/` | 36 | 2K | Replaced by `skills/ascendc-precision-debug/references/` |
| `docs/knowledge/notes/knowledge_cards/` | 25 | 3K | Replaced by `skills/ascendc-tiling-design/references/` + `skills/ascendc-kernel-develop-workflow/references/` |
| `docs/knowledge/notes/guides/` | 3 | 1K | Replaced by `skills/ascendc-custom-op-template/references/` |
| `docs/knowledge/notes/MOC.md` | 1 | 501 | Index file, not needed in skills mode |
| `docs/knowledge/knowledge_index.json` | 1 | 8K | Search index, not needed in skills mode |
| `docs/knowledge/INDEX.md` | 1 | 50 | Routing table |
| `docs/knowledge/VERIFICATION.md` | 1 | 30 | Verification info |

**Total deleted: ~500 files, ~29K lines**

**Kept (NOT deleted):**
- `scripts/fusion_ops/knowledge/` — full toolchain (search_knowledge.py, reflux.py, build_index.py, etc.) — needed for repo mode
- `tests/fusion_ops/test_search_knowledge.py` — tests for above

---

## Part 3: Irreplaceable Files → `references/`

| Source | Target | Reason |
|--------|--------|--------|
| `notes/api_reference/950/` (4 files) | `references/api_reference/950/` | API whitelist + signature reference |
| `notes/api_reference/910b/` (4 files) | `references/api_reference/910b/` | API whitelist + signature reference |
| `notes/conventions/` (8 files) | `references/conventions/` | op_structure_guide, coding_conventions (workflow direct path refs) |
| `notes/operator_cards/` (2 files) | `references/operator_cards/` | Operator templates (on-demand read) |
| `notes/process/` (3 files) | `references/process/` | process_cards (context recovery) |

**Total migrated: 21 files** (used in both modes)

---

## Part 4: Knowledge Source Mapping (Skills Mode)

| Former Notes Category | Replacement Skill Path | Usage Phase |
|-----------------------|----------------------|-------------|
| `notes/api/` (407 API signatures) | `skills/ascendc-api-best-practices/references/` + SDK headers | Implementation |
| `notes/hardware/` (25 specs) | `skills/ascendc-npu-arch/references/` | Design |
| `notes/pitfalls/` (36 traps) | `skills/ascendc-precision-debug/references/` | Debug |
| `notes/knowledge_cards/` (25 patterns) | `skills/ascendc-tiling-design/references/` + `skills/ascendc-kernel-develop-workflow/references/` | Design |
| `notes/guides/` (3 guides) | `skills/ascendc-custom-op-template/references/` | Implementation |

---

## Part 5: CLAUDE.md Changes

| Section | Change |
|---------|--------|
| **项目资源表** | Remove knowledge index/cards rows; add skills + references/ rows |
| **环境检测** | New: read `knowledge.mode` from config.yaml; mode=repo → check repo_path reachable; Remove §4 pending knowledge check |
| **New section: 知识源配置** | Explain dual-mode, config.yaml schema, mode switching |
| **知识库路径约定** | Replace with conditional: skills mode (skill paths) / repo mode (search_knowledge.py template) |
| **知识回流** | Keep but prefix with "**仅 repo 模式**" |
| **调度协议 - 知识注入** | Conditional: skills → sub-agent self-read; repo → MasterAgent search_knowledge.py injection |
| **调度行为 - 知识注入时机** | Conditional per mode, skill paths for skills mode, search queries for repo mode |
| **Rule 2** | Conditional: skills → "sub-agents self-load skill references"; repo → "MasterAgent active injection via search_knowledge.py" |
| **Rule 10** | Keep; change source to "skill references + api_reference + SDK headers" |
| **Rule 11** | Keep; change source to `references/api_reference/{platform}/api_whitelist*.md` |
| **Rule 14** | Conditional: skills → delete; repo → keep |
| **Rule 16** | Conditional: skills → N/A; repo → keep reflux requirement |
| **模式流程表** | Update process_cards.md path to `references/process/` |
| **调试 Step 2.5** | Conditional injection per mode |

---

## Part 6: Workflow File Changes

All three workflows (`new_operator.md`, `kernel_direct_invoke.md`, `modify_operator.md`):

**Path replacements** (both modes):
- `docs/knowledge/notes/conventions/` → `teams/ascendc-fusion-ops-team/references/conventions/`
- `docs/knowledge/notes/api_reference/` → `teams/ascendc-fusion-ops-team/references/api_reference/`
- `docs/knowledge/notes/operator_cards/` → `teams/ascendc-fusion-ops-team/references/operator_cards/`

**Conditional knowledge injection points:**
```
如果 knowledge_mode == "skills"：
  子 Agent 自行 Read skills/{skill}/references/ 下相关文件
如果 knowledge_mode == "repo"：
  python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "..." --platform "{PLATFORM}" --budget N \
    --index-path {repo_path}/knowledge_index.json \
    --notes-base {repo_path}
```

**Knowledge reflux steps**: Keep but wrap with "仅 knowledge_mode == repo 时执行"

---

## Part 7: Agent Prompt Changes

| Agent | Change |
|-------|--------|
| All agents | Replace PLATFORM_DIR block with knowledge source mapping (skill paths + references/ paths) |
| All agents | Keep search_knowledge references but mark "仅 repo 模式" |
| compile-debugger.md | Update api_whitelist path → `references/api_reference/` |
| designer.md | Update operator_cards path → `references/operator_cards/` |
| tester.md | Update pitfalls path → `skills/ascendc-precision-debug/references/` |
| knowledge.md | Keep (needed for repo mode), mark dormant in skills mode |

---

## Part 8: Expected PR Impact

| Metric | Current PR | After Migration |
|--------|-----------|-----------------|
| File count | 637 | ~160 (-75%) |
| Total lines | 76K | ~44K (-42%) |
| docs/knowledge/ | 521 files | 0 (deleted) |
| Knowledge toolchain | 12 files | 12 files (kept) |
| Mode switching | N/A | Change 1 line in config.yaml |
