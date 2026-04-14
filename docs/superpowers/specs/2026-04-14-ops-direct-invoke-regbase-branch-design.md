# Ops-Direct-Invoke Regbase Branch Design

## Goal

Keep the existing `ops/teams/ops-direct-invoke/` team as the only Ascend C direct-invoke team in mainline, and add a new explicit `regbase` workflow branch under it.

This avoids introducing a separate new team while still adding:

- `ascend950 / regbase` as a first-class workflow path
- reference-operator-driven fusion development
- a team-owned `regbase` knowledge layer
- minimal disturbance to the current `ops-direct-invoke` default path

## Decision

Do not keep `ops/teams/regbase-ops-direct-invoke/` as the final mainline shape.

Instead:

1. Keep `ops/teams/ops-direct-invoke/` as the team entry.
2. Add a new visible workflow pair:
   - `workflows/regbase-development-guide.md`
   - `workflows/regbase-task-prompts.md`
3. Add `regbase`-specific knowledge, reference-ops, review, and template assets under the existing team.
4. Reuse the current shared agents:
   - `ops/agents/ascendc-kernel-architect.md`
   - `ops/agents/ascendc-kernel-developer.md`
   - `ops/agents/ascendc-kernel-reviewer.md`
5. Do not add a separate `regbase` subagent family at this stage.

## Why This Shape

The current shared `ascendc-kernel-*` agents are role-oriented, not explicitly hard-bound to one platform. The real platform differentiation comes from:

- team entry routing
- workflow constraints
- injected local knowledge
- review gates

Because of that, creating a separate team is heavier than needed if the real intent is to extend the current direct-invoke team with a new `regbase` branch.

## README-Level Architecture Change

This diagram is based on the outer `README.md` "Ascend C 算子开发" section and highlights only the parts that should change.

```text
╔════════════════════════════════════════════════════════════════════════════════════╗
║                                TEAMS（应用编排层）                                ║
╠════════════════════════════════════════════════════════════════════════════════════╣
║                                                                                    ║
║  ┌──────────────────────────────────────────────────────────────────────────────┐  ║
║  │  ops-direct-invoke                                                          │  ║
║  │  Kernel 直调开发流程                                                        │  ║
║  │                                                                              │  ║
║  │  现有主流程：development-guide.md / task-prompts.md        [保持不动]       │  ║
║  │  新增分支：regbase-development-guide.md                    [新增入口]       │  ║
║  │            regbase-task-prompts.md                         [新增调度]       │  ║
║  │                                                                              │  ║
║  │  team 内新增资产：                                                         │  ║
║  │    workflows/references/regbase/knowledge/                [regbase知识]   │  ║
║  │    workflows/references/regbase/reference-ops/            [参考算子索引]  │  ║
║  │    workflows/references/regbase/review/                   [审查规则]      │  ║
║  │    workflows/templates/regbase-fusion-design-template.md  [融合设计模板]  │  ║
║  └───────────────┬───────────────────────────────┬────────────────────────────┘  ║
║                  │                               │                               ║
║                  │ 现有默认直调路径               │ 新增 regbase / fusion 路径    ║
║                  │                               │                               ║
║  ┌───────────────▼──────────────┐    ┌──────────▼────────────────────────────┐    ║
║  │  ops-direct-invoke 现有入口    │    │  ops-direct-invoke regbase 分支入口   │    ║
║  │  继续走现有 membase/模板逻辑   │    │  默认 950/regbase，910b 仅兼容说明    │    ║
║  └──────────────────────────────┘    └──────────────────────────────────────┘    ║
║                                                                                    ║
║  ┌─────────────────────────────┐                                                  ║
║  │  ascendc-ops-dev-team ⬆     │                                                  ║
║  │  自定义算子开发流程           │                                                  ║
║  │  [不动]                      │                                                  ║
║  └─────────────────────────────┘                                                  ║
║                                                                                    ║
╚════════════════════════════════════════════════════════════════════════════════════╝
                         │                                      │
                         │ 复用，不新增角色                      │
                         ▼                                      ▼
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
║  - 通过 ops-direct-invoke 的 regbase workflow，把 team 内 knowledge/reference-ops ║
║    先注入，再调用现有 architect / developer / reviewer                             ║
║                                                                                    ║
╚════════════════════════════════════════════════════════════════════════════════════╝
             │ │ │ │          │ │ │ │          │ │ │ │          │ │ │ │
             ▼ ▼ ▼ ▼          ▼ ▼ ▼ ▼          ▼ ▼ ▼ ▼          ▼ ▼ ▼ ▼
╔═════════════════════════════════════════════════════════════════════════════════════╗
║                               SKILLS（知识能力层）                                  ║
╠═════════════════════════════════════════════════════════════════════════════════════╣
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
║  - 不新增共享 skills                                                                ║
║  - regbase 专有知识不放进 ops/skills/                                               ║
║  - 作为 ops-direct-invoke team 内 references/regbase/ 资产维护                      ║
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

### New files to add

- `ops/teams/ops-direct-invoke/workflows/regbase-development-guide.md`
- `ops/teams/ops-direct-invoke/workflows/regbase-task-prompts.md`
- `ops/teams/ops-direct-invoke/workflows/references/regbase/knowledge/regbase_api_reference.md`
- `ops/teams/ops-direct-invoke/workflows/references/regbase/knowledge/regbase_api_sync.md`
- `ops/teams/ops-direct-invoke/workflows/references/regbase/knowledge/regbase_api_whitelist.md`
- `ops/teams/ops-direct-invoke/workflows/references/regbase/knowledge/regbase_operator_patterns.md`
- `ops/teams/ops-direct-invoke/workflows/references/regbase/knowledge/precision_guide.md`
- `ops/teams/ops-direct-invoke/workflows/references/regbase/reference-ops/catalog.md`
- `ops/teams/ops-direct-invoke/workflows/references/regbase/reference-ops/fusion-selection.md`
- `ops/teams/ops-direct-invoke/workflows/references/regbase/reference-ops/case-notes/README.md`
- `ops/teams/ops-direct-invoke/workflows/references/regbase/review/review-checklist.md`
- `ops/teams/ops-direct-invoke/workflows/references/regbase/review/fusion-review-checklist.md`
- `ops/teams/ops-direct-invoke/workflows/templates/regbase-fusion-design-template.md`
- `tests/unit/teams/test-ops-direct-invoke-regbase.sh`

## New Asset Roles

- `workflows/regbase-development-guide.md`
  Regbase 分支的主入口，负责任务分流、平台约束、知识加载顺序、融合分支进入条件。

- `workflows/regbase-task-prompts.md`
  Regbase 分支给共享 `architect / developer / reviewer` 的调度说明，明确每一步要先读哪些本地知识、输出里必须记录哪些 regbase 约束。

- `workflows/references/regbase/knowledge/`
  Team 自带的 regbase 知识卡片目录，放 API 白名单、API 参考、同步约束、实现模式和精度规则。

- `workflows/references/regbase/reference-ops/`
  参考算子驱动融合的资料目录，放参考算子索引、选型规则和案例笔记。

- `workflows/references/regbase/review/`
  Regbase 分支专用审查规则目录，区分基础审查和融合附加审查。

- `workflows/templates/regbase-fusion-design-template.md`
  Regbase 融合任务的设计模板，约束“参考来源 / 复用边界 / 重写范围 / direct-invoke 输出”这些章节。

- `tests/unit/teams/test-ops-direct-invoke-regbase.sh`
  针对现有 `ops-direct-invoke` 新增 regbase 分支的红队护栏测试，确保入口、知识、reference-ops、review 资产和工作流契约不回退。

## Routing Rules

The existing `ops-direct-invoke` path remains the current default path.

The new `regbase` branch should be entered explicitly when:

- the user specifies `ascend950 / regbase`
- the task is reference-operator-driven fusion for a regbase target
- the task needs the team-owned `regbase` knowledge and review layer

`910b / membase` remains only as compatibility context in the new branch. It should not get a duplicated local API card set in this phase.

## Knowledge Scope

Keep only `regbase`-specific local knowledge in this new branch:

- `regbase_api_reference.md`
- `regbase_api_sync.md`
- `regbase_api_whitelist.md`
- `regbase_operator_patterns.md`
- `precision_guide.md`

Do not copy a second local `910b` API card set into this new branch for now. Reuse existing shared skills and the current team’s default path for `membase` support.

## Expected Benefit

This shape keeps the mainline layout simpler:

- one direct-invoke team
- one additional explicit `regbase` branch
- one set of shared role agents
- one new local `regbase` knowledge and fusion layer

It also reduces the risk of drift between two parallel teams that would otherwise share the same execution roles.
