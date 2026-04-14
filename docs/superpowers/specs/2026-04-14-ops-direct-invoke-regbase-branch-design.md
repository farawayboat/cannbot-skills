# Inline Regbase Branch Design

## Goal

Keep the existing `ops/teams/ops-direct-invoke/` workflow files as the only implemented Ascend C direct-invoke workflow entry in mainline, and add a `regbase` branch **inside those existing workflow files** instead of introducing a new workflow pair.

At the same time, add one shared skill that carries the `regbase` knowledge, reference-operator fusion rules, review checklists, and template assets:

- `ops/skills/ascendc-regbase-dev/`

This shape should support:

- `ascend950 / regbase` as an explicit development path
- reference-operator-driven fusion development
- one shared `regbase` asset source
- minimal disturbance to the current `ops-direct-invoke` default path

## Decision

Do not keep `ops/teams/regbase-ops-direct-invoke/` as the final mainline shape.

Do not add new workflow files such as:

- `regbase-development-guide.md`
- `regbase-task-prompts.md`

Instead:

1. Keep `ops/teams/ops-direct-invoke/` as the current implemented team entry.
2. Add one shared skill as the single source of truth:
   - `ops/skills/ascendc-regbase-dev/`
3. Put `regbase` knowledge, reference-ops, review, and template assets under that skill.
4. Modify the existing `ops-direct-invoke` team files to add an inline `regbase` branch:
   - `AGENTS.md`
   - `workflows/development-guide.md`
   - `workflows/task-prompts.md`
5. Reuse the current shared agents:
   - `ops/agents/ascendc-kernel-architect.md`
   - `ops/agents/ascendc-kernel-developer.md`
   - `ops/agents/ascendc-kernel-reviewer.md`
6. Do not add a separate `regbase` subagent family at this stage.
7. Keep `ascendc-ops-dev-team` in this round as spec-only design scope. Its future regbase support should also reuse `ascendc-regbase-dev`, but be grafted into its own existing workflow files instead of owning a second copy of the assets.

## Why This Shape

The current shared `ascendc-kernel-*` agents are role-oriented, not explicitly hard-bound to one platform. The real platform differentiation comes from:

- team entry routing
- workflow constraints
- injected local knowledge
- review gates

Because of that, the cleanest shape is:

- shared `regbase` assets live in one skill
- existing team workflow files decide when to use them

This avoids two common failure modes:

- duplicating the same `regbase` references in multiple teams
- adding a skill that exists on disk but is never actually pulled into the execution path

## Current Repo Reality

At the time of this design:

- `ops/teams/ops-direct-invoke/` exists and is the only implemented Ascend C team entry
- `ascendc-ops-dev-team` appears in `README.md` architecture planning, but there is no corresponding `ops/teams/ascendc-ops-dev-team/` directory yet
- the existing `ops-direct-invoke` workflow does not explicitly mention `membase`, but its current template and coding guidance are effectively template-first and membase-biased

Therefore this design splits scope into:

- implementation scope now: `ops-direct-invoke` + shared `ascendc-regbase-dev` skill
- design-only future scope: `ascendc-ops-dev-team` consuming the same shared regbase skill through its own workflow branch

## README-Level Architecture Change

This diagram is based on the outer `README.md` "Ascend C 算子开发" section and highlights only the parts that should change.

```text
╔════════════════════════════════════════════════════════════════════════════════════╗
║                                TEAMS（应用编排层）                                ║
╠════════════════════════════════════════════════════════════════════════════════════╣
║                                                                                    ║
║  ┌────────────────────────────────────┐      ┌──────────────────────────────────┐ ║
║  │  ops-direct-invoke                 │      │  ascendc-ops-dev-team ⬆         │ ║
║  │  Kernel 直调开发流程               │      │  自定义算子开发流程              │ ║
║  │                                    │      │  README 规划节点，本轮只做设计   │ ║
║  │  现有 workflow 文件：              │      │                                  │ ║
║  │  development-guide.md             │      │  未来形态：                       │ ║
║  │  task-prompts.md                  │      │  在其现有 workflow 中内联         │ ║
║  │                                    │      │  regbase 分支，而不是新起一套     │ ║
║  │  本轮改动：                        │      │  独立 workflow 文件               │ ║
║  │  在现有 workflow 中插入           │      │                                  │ ║
║  │  regbase branch                   │      │  与 ops-direct-invoke 的关系：   │ ║
║  │                                    │      │  - 编排不同                       │ ║
║  │                                    │      │  - 共享同一套 regbase skill      │ ║
║  └──────────────────┬─────────────────┘      └──────────────────┬───────────────┘ ║
║                     │                                           │                 ║
╚═════════════════════╪═══════════════════════════════════════════╪═════════════════╝
                      │                                           │
                      │ 复用共享角色                              │ 复用共享角色
                      ▼                                           ▼
╔════════════════════════════════════════════════════════════════════════════════════╗
║                               AGENTS（角色执行层）                                 ║
╠════════════════════════════════════════════════════════════════════════════════════╣
║                                                                                    ║
║  ┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐        ║
║  │ architect    │   │ developer ⬆ │   │ reviewer     │   │ tester ⬆     │        ║
║  │ 方案设计      │   │ 代码开发      │   │ 代码检视      │   │ 代码测试      │        ║
║  │ [复用]        │   │ [复用]        │   │ [复用]        │   │ [不作为本次重点]│       ║
║  └──────────────┘   └──────────────┘   └──────────────┘   └──────────────┘        ║
║                                                                                    ║
║  说明：                                                                            ║
║  - 不新增 regbase 专用 agents                                                      ║
║  - team 在现有 workflow 中识别 regbase 条件，再加载共享 regbase skill              ║
║  - 然后继续调用现有 architect / developer / reviewer                               ║
║                                                                                    ║
╚════════════════════════════════════════════════════════════════════════════════════╝
             │ │ │ │          │ │ │ │          │ │ │ │          │ │ │ │
             ▼ ▼ ▼ ▼          ▼ ▼ ▼ ▼          ▼ ▼ ▼ ▼          ▼ ▼ ▼ ▼
╔═════════════════════════════════════════════════════════════════════════════════════╗
║                               SKILLS（知识能力层）                                  ║
╠═════════════════════════════════════════════════════════════════════════════════════╣
║                                                                                     ║
║  ┌─ regbase 共享层 ──────────────────────────────────────────────────────────────┐  ║
║  │  ascendc-regbase-dev                                                        │  ║
║  │  作为双 team 共用的权威来源，提供：                                          │  ║
║  │  - regbase knowledge                                                        │  ║
║  │  - reference-ops                                                            │  ║
║  │  - review checklists                                                        │  ║
║  │  - fusion design template                                                   │  ║
║  └──────────────────────────────────────────────────────────────────────────────┘  ║
║                                                                                     ║
║  ┌─ 其他现有 skills ────────────────────────────────────────────────────────────┐  ║
║  │  npu-arch / tiling-design / api-best-practices / precision-debug / ...      │  ║
║  │  继续保留并复用，不重复拷贝 regbase 资产                                      │  ║
║  └──────────────────────────────────────────────────────────────────────────────┘  ║
║                                                                                     ║
╚═════════════════════════════════════════════════════════════════════════════════════╝
```

## Files To Change

### Existing files to change now

- `ops/teams/ops-direct-invoke/AGENTS.md`
- `ops/teams/ops-direct-invoke/workflows/development-guide.md`
- `ops/teams/ops-direct-invoke/workflows/task-prompts.md`

### Existing files to keep as-is unless a small navigation note is later needed

- `ops/teams/ops-direct-invoke/quickstart.md`

### New shared skill files to add now

- `ops/skills/ascendc-regbase-dev/SKILL.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_reference.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_sync.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_whitelist.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_operator_patterns.md`
- `ops/skills/ascendc-regbase-dev/references/knowledge/precision_guide.md`
- `ops/skills/ascendc-regbase-dev/references/reference-ops/catalog.md`
- `ops/skills/ascendc-regbase-dev/references/reference-ops/fusion-selection.md`
- `ops/skills/ascendc-regbase-dev/references/reference-ops/case-notes/README.md`
- `ops/skills/ascendc-regbase-dev/references/review/review-checklist.md`
- `ops/skills/ascendc-regbase-dev/references/review/fusion-review-checklist.md`
- `ops/skills/ascendc-regbase-dev/templates/regbase-fusion-design-template.md`

### New tests to add now

- `tests/unit/teams/test-ops-direct-invoke-regbase.sh`

### Future design-only scope

These are not created in this round. They describe how the planned `README.md` team should evolve later:

- `ascendc-ops-dev-team` should also reuse `/ascendc-regbase-dev`
- it should add a regbase branch inside its own future workflow files
- it should not own a second copy of the regbase assets

## New Asset Roles

- `ops/skills/ascendc-regbase-dev/SKILL.md`
  Shared regbase skill entry. Tells the caller how to load the knowledge notes, reference-operator rules, review checklists, and template assets.

- `ops/skills/ascendc-regbase-dev/references/knowledge/`
  Shared regbase knowledge notes. Holds API whitelist, API reference, sync rules, implementation patterns, and precision guidance.

- `ops/skills/ascendc-regbase-dev/references/reference-ops/`
  Shared reference-operator fusion materials. Holds the curated catalog, selection rules, and case notes.

- `ops/skills/ascendc-regbase-dev/references/review/`
  Shared regbase review rules. Separates the basic regbase checklist from the extra fusion checklist.

- `ops/skills/ascendc-regbase-dev/templates/regbase-fusion-design-template.md`
  Shared template for regbase fusion design. Constrains sections such as reference source, reuse boundary, rewrite scope, and output shape.

- `tests/unit/teams/test-ops-direct-invoke-regbase.sh`
  Team guard test that ensures the current `ops-direct-invoke` workflow actually references the regbase branch and the shared skill correctly.

## Team Integration Design

### `ops/teams/ops-direct-invoke/AGENTS.md`

Add a lightweight routing rule without changing the existing Step numbering:

- if the user explicitly asks for `ascend950 / regbase`, enter the `regbase` branch
- if the task is reference-operator-driven fusion, also enter the `regbase` branch
- in that branch, load `/ascendc-regbase-dev` before delegating Step 2 / Step 3 / Step 4
- otherwise keep the current default path unchanged

This change belongs in the team entry layer, not in a new workflow file.

### `ops/teams/ops-direct-invoke/workflows/development-guide.md`

Add a new front section such as `## 0. 平台分流与 Regbase 分支`, covering:

1. branch entry conditions
2. knowledge load order
3. relationship between the existing default template path and the new regbase branch
4. scope boundary: `ascend950 / regbase` first, `910b / membase` compatibility only, still direct-invoke-only

Important constraint:

- existing rules like `/ascendc-direct-invoke-template`, `TPipe + TQue<VECIN/VECOUT>`, and `DataCopyPad` remain as the current default-template path
- when the regbase branch conflicts with the default-template guidance, the regbase branch should prefer `/ascendc-regbase-dev`

### `ops/teams/ops-direct-invoke/workflows/task-prompts.md`

Do not rewrite the entire prompt set. Add conditional branch text into the current Step 2 / Step 3 / Step 4 prompts.

For Step 2:

- when target is `ascend950 / regbase`, read `/ascendc-regbase-dev/references/knowledge/`
- for fusion tasks, also read `/ascendc-regbase-dev/references/reference-ops/`
- the design output must record platform choice, regbase reason, reference source, and reuse boundary

For Step 3:

- when target is `ascend950 / regbase`, use `/ascendc-regbase-dev` API whitelist and patterns as the primary implementation reference
- `/ascendc-direct-invoke-template` remains a project skeleton reference, not the sole implementation truth
- for fusion tasks, record what is reused vs. rewritten

For Step 4:

- when target is `ascend950 / regbase`, read `/ascendc-regbase-dev/references/review/review-checklist.md`
- for fusion tasks, also read `fusion-review-checklist.md`
- the review output must state whether the code actually followed regbase guidance or incorrectly fell back to the default template path

## Knowledge Scope

Keep only `regbase`-specific local knowledge in the shared skill:

- `regbase_api_reference.md`
- `regbase_api_sync.md`
- `regbase_api_whitelist.md`
- `regbase_operator_patterns.md`
- `precision_guide.md`

Do not copy a second local `910b` API card set into the shared skill for now. Reuse existing shared skills and current team knowledge for `membase` compatibility.

## Reference-Operator Source Policy

Do not carry the legacy full `operator_catalog.json` into the shared skill as-is.

Instead:

- extract only the verified, regbase-relevant subset into `ops/skills/ascendc-regbase-dev/references/reference-ops/catalog.md`
- keep the catalog human-readable and reviewable in markdown
- treat the old JSON as migration source material, not as a runtime asset
- add new entries only after the reference operator has been validated for reuse

## Migration Mapping

### Migrate directly or with light renaming

- legacy `950_regbase_*` knowledge notes
  -> `ops/skills/ascendc-regbase-dev/references/knowledge/regbase_*`
- legacy `operator_precision_guide.md`
  -> `ops/skills/ascendc-regbase-dev/references/knowledge/precision_guide.md`
- current drafted `reference-ops/`
  -> `ops/skills/ascendc-regbase-dev/references/reference-ops/`
- current drafted `review/`
  -> `ops/skills/ascendc-regbase-dev/references/review/`
- current drafted `fusion-design-template.md`
  -> `ops/skills/ascendc-regbase-dev/templates/regbase-fusion-design-template.md`

### Extract, do not copy whole

- legacy `operator_catalog.json`
  -> curated markdown `catalog.md`

### Do not migrate

- separate `ops/teams/regbase-ops-direct-invoke/` shell
- separate `ascendc-regbase-dev-*` agent family
- duplicated local `910b` API card set

## Expected Benefit

This shape keeps the mainline layout simpler:

- one implemented direct-invoke team
- one shared `ascendc-regbase-dev` skill carrying the regbase assets
- one existing workflow path extended with an inline regbase branch
- one future custom-op team that can reuse the same source later

It also reduces the risk of drift between:

- “knowledge exists but workflow never uses it”
- “two teams each maintain their own regbase copy”
