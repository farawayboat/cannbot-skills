# Shared Regbase Branch Design

## Goal

Keep the existing `ops/teams/ops-direct-invoke/` team as the only currently implemented Ascend C team in mainline for this work, and add a new explicit `regbase` workflow branch under it.

At the same time, define a shared `regbase` asset layer that can be reused by both:

- `ops-direct-invoke`
- the future `ascendc-ops-dev-team` described in the outer `README.md`

This shape adds:

- `ascend950 / regbase` as a first-class workflow path
- reference-operator-driven fusion development
- one shared `regbase` knowledge/reference/review/template source
- minimal disturbance to the current `ops-direct-invoke` default path

## Decision

Do not keep `ops/teams/regbase-ops-direct-invoke/` as the final mainline shape.

Instead:

1. Keep `ops/teams/ops-direct-invoke/` as the current implemented team entry.
2. Add a new visible workflow pair under `ops-direct-invoke`:
   - `workflows/regbase-development-guide.md`
   - `workflows/regbase-task-prompts.md`
3. Add one shared skill as the single source of truth:
   - `ops/skills/ascendc-regbase-workflow/`
4. Put `regbase` knowledge, reference-ops, review, and template assets under that shared skill.
5. Reuse the current shared agents:
   - `ops/agents/ascendc-kernel-architect.md`
   - `ops/agents/ascendc-kernel-developer.md`
   - `ops/agents/ascendc-kernel-reviewer.md`
6. Do not add a separate `regbase` subagent family at this stage.
7. Keep `ascendc-ops-dev-team` in this round as spec-only design scope. Its future regbase branch should reuse the same shared skill rather than owning a second copy of the assets.

## Why This Shape

The current shared `ascendc-kernel-*` agents are role-oriented, not explicitly hard-bound to one platform. The real platform differentiation comes from:

- team entry routing
- workflow constraints
- injected local knowledge
- review gates

Because of that, creating a separate team is heavier than needed if the real intent is to:

- extend the current direct-invoke team with a new `regbase` branch
- and let a future custom-op team reuse the same `regbase` references

Putting the shared assets into a dedicated skill keeps one canonical source while preserving team-specific orchestration.

## Current Repo Reality

At the time of this design:

- `ops/teams/ops-direct-invoke/` exists and is the only implemented Ascend C team entry
- `ascendc-ops-dev-team` appears in `README.md` architecture planning, but there is no corresponding `ops/teams/ascendc-ops-dev-team/` directory yet

Therefore this design splits scope into:

- implementation scope now: `ops-direct-invoke` + shared `ascendc-regbase-workflow` skill
- design-only future scope: `ascendc-ops-dev-team` consuming the same shared regbase skill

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
║  │  现有主流程：                      │      │                                  │ ║
║  │  development-guide.md             │      │  未来新增：                       │ ║
║  │  task-prompts.md                  │      │  regbase-development-guide.md    │ ║
║  │                                    │      │  regbase-task-prompts.md         │ ║
║  │  本轮新增：                        │      │                                  │ ║
║  │  regbase-development-guide.md     │      │  与 ops-direct-invoke 的关系：   │ ║
║  │  regbase-task-prompts.md          │      │  - 编排不同                       │ ║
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
║  - 两个 team 都通过各自的 regbase workflow，先加载共享 regbase skill，再调用现有    ║
║    architect / developer / reviewer                                                ║
║                                                                                    ║
╚════════════════════════════════════════════════════════════════════════════════════╝
             │ │ │ │          │ │ │ │          │ │ │ │          │ │ │ │
             ▼ ▼ ▼ ▼          ▼ ▼ ▼ ▼          ▼ ▼ ▼ ▼          ▼ ▼ ▼ ▼
╔═════════════════════════════════════════════════════════════════════════════════════╗
║                               SKILLS（知识能力层）                                  ║
╠═════════════════════════════════════════════════════════════════════════════════════╣
║                                                                                     ║
║  ┌─ regbase 共享层 ──────────────────────────────────────────────────────────────┐  ║
║  │  ascendc-regbase-workflow                                                   │  ║
║  │  作为双 team 共用的权威来源，提供：                                          │  ║
║  │  - regbase knowledge                                                        │  ║
║  │  - reference-ops                                                            │  ║
║  │  - review checklists                                                        │  ║
║  │  - fusion design template                                                   │  ║
║  └──────────────────────────────────────────────────────────────────────────────┘  ║
║                                                                                     ║
║  ┌─ 知识库类 ────────────────────────────────────────────────────────────────────┐  ║
║  │  npu-arch                  NPU 架构知识与芯片映射              [复用]        │  ║
║  │  tiling-design             Tiling 设计方法论                   [复用]        │  ║
║  │  api-best-practices        API 使用最佳实践                    [复用]        │  ║
║  │  ops-precision-standard    算子精度标准                        [复用]        │  ║
║  └──────────────────────────────────────────────────────────────────────────────┘  ║
║                                                                                     ║
║  ┌─ 工程模板类 ──────────────────────────────────────────────────────────────────┐  ║
║  │  registry-invoke-to-direct-invoke  注册算子直调改造模板       [复用]        │  ║
║  │  direct-invoke-template            Kernel直调工程模板         [复用]        │  ║
║  └──────────────────────────────────────────────────────────────────────────────┘  ║
║                                                                                     ║
║  ┌─ 调试与测试类 ────────────────────────────────────────────────────────────────┐  ║
║  │  precision-debug           精度调试与症状速查                 [复用]        │  ║
║  │  runtime-debug             运行时错误码解析                   [复用]        │  ║
║  │  ops-profiling             算子性能采集分析                   [复用]        │  ║
║  └──────────────────────────────────────────────────────────────────────────────┘  ║
║                                                                                     ║
║  ┌─ 工具辅助类 ──────────────────────────────────────────────────────────────────┐  ║
║  │  env-check                 NPU 设备查询与环境验证              [复用]        │  ║
║  │  task-focus                长任务聚焦防迷失                    [复用]        │  ║
║  └──────────────────────────────────────────────────────────────────────────────┘  ║
║                                                                                     ║
║  说明：                                                                            ║
║  - 新增一个共享 skill：`ascendc-regbase-workflow`                                  ║
║  - regbase 专有知识、reference-ops、review、template 都挂在这个 skill 下            ║
║  - 其他现有 skills 继续复用，不重复拷贝 regbase 资产                                ║
║                                                                                     ║
╚═════════════════════════════════════════════════════════════════════════════════════╝
```

## Files To Change

### Existing files to change minimally

- `ops/teams/ops-direct-invoke/AGENTS.md`
- `ops/teams/ops-direct-invoke/quickstart.md`

### Existing files to keep as-is unless a small link or navigation tweak is needed

- `ops/teams/ops-direct-invoke/workflows/development-guide.md`
- `ops/teams/ops-direct-invoke/workflows/task-prompts.md`

### New team files to add now

- `ops/teams/ops-direct-invoke/workflows/regbase-development-guide.md`
- `ops/teams/ops-direct-invoke/workflows/regbase-task-prompts.md`
- `tests/unit/teams/test-ops-direct-invoke-regbase.sh`

### New shared skill files to add now

- `ops/skills/ascendc-regbase-workflow/SKILL.md`
- `ops/skills/ascendc-regbase-workflow/references/knowledge/regbase_api_reference.md`
- `ops/skills/ascendc-regbase-workflow/references/knowledge/regbase_api_sync.md`
- `ops/skills/ascendc-regbase-workflow/references/knowledge/regbase_api_whitelist.md`
- `ops/skills/ascendc-regbase-workflow/references/knowledge/regbase_operator_patterns.md`
- `ops/skills/ascendc-regbase-workflow/references/knowledge/precision_guide.md`
- `ops/skills/ascendc-regbase-workflow/references/reference-ops/catalog.md`
- `ops/skills/ascendc-regbase-workflow/references/reference-ops/fusion-selection.md`
- `ops/skills/ascendc-regbase-workflow/references/reference-ops/case-notes/README.md`
- `ops/skills/ascendc-regbase-workflow/references/review/review-checklist.md`
- `ops/skills/ascendc-regbase-workflow/references/review/fusion-review-checklist.md`
- `ops/skills/ascendc-regbase-workflow/templates/regbase-fusion-design-template.md`

### Future design-only files

These are not created in this round. They are the planned future shape for the `README.md` team node:

- `ops/teams/ascendc-ops-dev-team/AGENTS.md`
- `ops/teams/ascendc-ops-dev-team/quickstart.md`
- `ops/teams/ascendc-ops-dev-team/workflows/regbase-development-guide.md`
- `ops/teams/ascendc-ops-dev-team/workflows/regbase-task-prompts.md`

## New Asset Roles

- `workflows/regbase-development-guide.md`
  `ops-direct-invoke` 的 regbase 分支主入口，负责任务分流、平台约束、知识加载顺序、融合分支进入条件。

- `workflows/regbase-task-prompts.md`
  `ops-direct-invoke` 的 regbase 分支给共享 `architect / developer / reviewer` 的调度说明，明确每一步要先读哪些共享 regbase 资产、输出里必须记录哪些 regbase 约束。

- `ops/skills/ascendc-regbase-workflow/SKILL.md`
  双 team 共用的 regbase skill 入口，负责告诉调用方如何加载 knowledge、reference-ops、review 和模板资产。

- `ops/skills/ascendc-regbase-workflow/references/knowledge/`
  双 team 共用的 regbase 知识卡片目录，放 API 白名单、API 参考、同步约束、实现模式和精度规则。

- `ops/skills/ascendc-regbase-workflow/references/reference-ops/`
  参考算子驱动融合的资料目录，放从旧 `operator_catalog.json` 抽取的精简参考索引、选型规则和案例笔记。

- `ops/skills/ascendc-regbase-workflow/references/review/`
  双 team 共用的 regbase 审查规则目录，区分基础审查和融合附加审查。

- `ops/skills/ascendc-regbase-workflow/templates/regbase-fusion-design-template.md`
  Regbase 融合任务的共享设计模板，约束“参考来源 / 复用边界 / 重写范围 / 输出形态”这些章节。

- `tests/unit/teams/test-ops-direct-invoke-regbase.sh`
  针对现有 `ops-direct-invoke` 新增 regbase 分支的红队护栏测试，确保入口、知识、reference-ops、review 资产和工作流契约不回退。

## Routing Rules

The existing `ops-direct-invoke` path remains the current default path.

The new `regbase` branch should be entered explicitly when:

- the user specifies `ascend950 / regbase`
- the task is reference-operator-driven fusion for a regbase target
- the task needs the shared `regbase` knowledge and review layer

`910b / membase` remains only as compatibility context in the new branch. It should not get a duplicated local API card set in this phase.

The future `ascendc-ops-dev-team` should follow the same branch-entry rule, but keep its own team-level orchestration because its engineering form is not the same as direct-invoke single-project work.

## Knowledge Scope

Keep only `regbase`-specific local knowledge in the shared skill:

- `regbase_api_reference.md`
- `regbase_api_sync.md`
- `regbase_api_whitelist.md`
- `regbase_operator_patterns.md`
- `precision_guide.md`

Do not copy a second local `910b` API card set into the shared skill for now. Reuse existing shared skills and the current team’s default path for `membase` support.

## Reference-Operator Source Policy

Do not carry the legacy full `operator_catalog.json` into the shared skill as-is.

Instead:

- extract only the verified, regbase-relevant subset into `ops/skills/ascendc-regbase-workflow/references/reference-ops/catalog.md`
- keep the catalog human-readable and reviewable in markdown
- treat the old JSON as migration source material, not as a runtime asset
- add new entries only after the reference operator has been validated for reuse

## Expected Benefit

This shape keeps the mainline layout simpler:

- one implemented direct-invoke team
- one future custom-op team that can reuse the same regbase source
- one set of shared role agents
- one shared `regbase` skill carrying knowledge and fusion assets

It also reduces the risk of drift between two teams that would otherwise end up duplicating the same regbase references in different locations.
