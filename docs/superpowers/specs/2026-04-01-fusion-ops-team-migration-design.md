# ascendc-ascendc-fusion-ops-team Migration Design

## Overview

Migrate ALL functionality from `ascendc-agent` repository into `opencann-skills` as a new `ascendc-ascendc-fusion-ops-team`, replacing the existing `ascendc-regbase-dev-team` (which was a regbase-only subset). The fusion team supports all three platforms: ascend950/regbase, ascend950/dag, ascend910b/membase.

**Guiding principle**: Minimal changes — copy content as-is, only adjust path references to match the new directory layout.

## Directory Mapping

### Team Core (team-private)

| Source (ascendc-agent) | Target (opencann-skills) |
|---|---|
| `CLAUDE.md` | `teams/ascendc-ascendc-fusion-ops-team/CLAUDE.md` |
| `agent.md` | `teams/ascendc-ascendc-fusion-ops-team/agent.md` |
| `ARCHITECTURE.md` | `teams/ascendc-ascendc-fusion-ops-team/ARCHITECTURE.md` |
| `config.example.yaml` | `teams/ascendc-ascendc-fusion-ops-team/config.example.yaml` |
| `configure.sh` | `teams/ascendc-ascendc-fusion-ops-team/configure.sh` |
| `requirements.txt` | `teams/ascendc-ascendc-fusion-ops-team/requirements.txt` |
| `docs/setup_guide.md` | `teams/ascendc-ascendc-fusion-ops-team/docs/setup_guide.md` |
| `docs/_index.md` | `teams/ascendc-ascendc-fusion-ops-team/docs/_index.md` |
| `docs/operator_catalog.json` | `teams/ascendc-ascendc-fusion-ops-team/data/operator_catalog.json` |
| `docs/dispatch_templates.md` | `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md` |
| `docs/workflows/*.md` (5 files) | `teams/ascendc-ascendc-fusion-ops-team/references/workflows/` |
| `README.md` | `teams/ascendc-ascendc-fusion-ops-team/README.md` |

### Agents (20 prompt files)

| Source | Target |
|---|---|
| `agents/requirements_analyst.md` | `agents/ascendc-fusion-ops/requirements-analyst.md` |
| `agents/designer.md` | `agents/ascendc-fusion-ops/designer.md` |
| `agents/plan_writer.md` | `agents/ascendc-fusion-ops/plan-writer.md` |
| `agents/implementer/main.md` | `agents/ascendc-fusion-ops/implementer/main.md` |
| `agents/implementer/910b.md` | `agents/ascendc-fusion-ops/implementer/910b.md` |
| `agents/implementer/950_regbase.md` | `agents/ascendc-fusion-ops/implementer/950-regbase.md` |
| `agents/implementer/950_dag.md` | `agents/ascendc-fusion-ops/implementer/950-dag.md` |
| `agents/implementer/dual_platform.md` | `agents/ascendc-fusion-ops/implementer/dual-platform.md` |
| `agents/implementer/pattern_*.md` (5 files) | `agents/ascendc-fusion-ops/implementer/pattern-*.md` |
| `agents/validator.md` | `agents/ascendc-fusion-ops/validator.md` |
| `agents/tester.md` | `agents/ascendc-fusion-ops/tester.md` |
| `agents/spec_reviewer.md` | `agents/ascendc-fusion-ops/spec-reviewer.md` |
| `agents/compile_debugger.md` | `agents/ascendc-fusion-ops/compile-debugger.md` |
| `agents/precision_debugger.md` | `agents/ascendc-fusion-ops/precision-debugger.md` |
| `agents/cross_reviewer.md` | `agents/ascendc-fusion-ops/cross-reviewer.md` |
| `agents/architect.md` | `agents/ascendc-fusion-ops/architect.md` |

Note: File names converted from `snake_case` to `kebab-case` to match opencann-skills convention.

### Knowledge Base (shared, 63 files)

| Source | Target |
|---|---|
| `docs/knowledge/950/` | `docs/knowledge/950/` |
| `docs/knowledge/950/regbase/` | `docs/knowledge/950/regbase/` |
| `docs/knowledge/950/dag/` | `docs/knowledge/950/dag/` |
| `docs/knowledge/910b/` | `docs/knowledge/910b/` |
| `docs/knowledge/*.md` (platform-agnostic) | `docs/knowledge/` |
| `docs/knowledge/reference_patterns/` | `docs/knowledge/reference_patterns/` |

Structure preserved exactly.

### CANN Official Documentation (shared)

| Source | Target |
|---|---|
| `docs/ascendc_dev_guide/` (34 files) | `docs/ascendc_dev_guide/` |
| `docs/op_dev_tool_guide/` (68 files) | `docs/op_dev_tool_guide/` |

### Skills (9 skills, override existing)

| Source (.claude/skills/) | Target (skills/) |
|---|---|
| `ascendc-whitebox-design/` | `skills/ascendc-whitebox-design/` |
| `cannsim/` | `skills/cannsim/` (replaces `cann-simulator`) |
| `compile/` | `skills/ascendc-compile/` |
| `ttk/` | `skills/ascendc-ttk/` |
| `perf-tuning/` | `skills/ascendc-perf-tuning/` (replaces `cann-profiling-onboard`) |
| `precision-verify-and-debug/` | `skills/ascendc-precision-verify/` (replaces `ascendc-precision-debug`) |
| `gitcode/` | `skills/gitcode/` |
| `log-analyze/` | `skills/ascendc-log-analyze/` |
| `skill-creator/` | `skills/skill-creator/` |

Skills not in ascendc-agent but to keep in opencann-skills: `ascendc-code-review`, `ascendc-custom-op-template`, `ascendc-docs-search`, `ascendc-docs-write`, `ascendc-kernel-launch-template`, `ascendc-st-design`, `ascendc-tiling-design`, `ascendc-precision-standard`, `ascendc-api-best-practices`, `ascendc-env-check`, `ascendc-npu-arch`, `ascendc-performance-analysis`, `ascendc-runtime-debug`, `ascendc-task-focus`, `ascendc-ut-develop`, `session-archive`.

Skills replaced by ascendc-agent equivalents (delete after migration): `cann-simulator` (replaced by `cannsim`), `cann-profiling-onboard` (replaced by `ascendc-perf-tuning`), `ascendc-precision-debug` (replaced by `ascendc-precision-verify`).

### Scripts (all, no "harness")

| Source | Target |
|---|---|
| `scripts/config.py` | `scripts/fusion_ops/config.py` |
| `scripts/env_check.py` | `scripts/fusion_ops/env_check.py` |
| `scripts/knowledge_match.py` | `scripts/fusion_ops/knowledge_match.py` |
| `scripts/validate_op.py` | `scripts/fusion_ops/validate_op.py` |
| `scripts/precision_test.py` | `scripts/fusion_ops/precision_test.py` |
| `scripts/gate/` | `scripts/fusion_ops/gate/` |
| `scripts/generate/` | `scripts/fusion_ops/generate/` |
| `scripts/benchmark_compare/` | `scripts/fusion_ops/benchmark_compare/` |
| `scripts/experiment/` | `scripts/fusion_ops/experiment/` |
| `scripts/log_analyzer/` | `scripts/fusion_ops/log_analyzer/` |
| `scripts/maintenance/` | `scripts/fusion_ops/maintenance/` |
| `scripts/common/` | `scripts/fusion_ops/common/` |
| `scripts/data/` | Not migrated (duplicate of `docs/operator_catalog.json`; use `teams/ascendc-ascendc-fusion-ops-team/data/operator_catalog.json` as authoritative) |

### Tests

| Source | Target |
|---|---|
| `tests/` | `tests/fusion_ops/` |

## Deletions (replaced by fusion-ops)

| Path | Reason |
|---|---|
| `teams/ascendc-regbase-dev-team/` | Replaced by `teams/ascendc-ascendc-fusion-ops-team/` |
| `agents/regbase/` | Replaced by `agents/ascendc-fusion-ops/` |
| `skills/ascendc-regbase-dev/` | Knowledge moved to `docs/knowledge/`, skill functions covered by fusion skills |
| `scripts/regbase_harness/` | Replaced by `scripts/fusion_ops/` |
| `skills/cann-simulator/` | Replaced by `skills/cannsim/` |
| `skills/cann-profiling-onboard/` | Replaced by `skills/ascendc-perf-tuning/` |
| `skills/ascendc-precision-debug/` | Replaced by `skills/ascendc-precision-verify/` |

## Path Reference Updates

All files copied from ascendc-agent contain internal path references that must be updated. The mapping:

| Old path pattern | New path pattern |
|---|---|
| `agents/requirements_analyst.md` | `agents/ascendc-fusion-ops/requirements-analyst.md` |
| `agents/designer.md` | `agents/ascendc-fusion-ops/designer.md` |
| `agents/implementer/main.md` | `agents/ascendc-fusion-ops/implementer/main.md` |
| `agents/*.md` (general) | `agents/ascendc-fusion-ops/*.md` |
| `docs/knowledge/` | `docs/knowledge/` (unchanged) |
| `docs/dispatch_templates.md` | `teams/ascendc-ascendc-fusion-ops-team/references/dispatch-templates.md` |
| `docs/workflows/` | `teams/ascendc-ascendc-fusion-ops-team/references/workflows/` |
| `docs/operator_catalog.json` | `teams/ascendc-ascendc-fusion-ops-team/data/operator_catalog.json` |
| `docs/setup_guide.md` | `teams/ascendc-ascendc-fusion-ops-team/docs/setup_guide.md` |
| `scripts/config.py` | `scripts/fusion_ops/config.py` |
| `scripts/knowledge_match.py` | `scripts/fusion_ops/knowledge_match.py` |
| `scripts/validate_op.py` | `scripts/fusion_ops/validate_op.py` |
| `scripts/precision_test.py` | `scripts/fusion_ops/precision_test.py` |
| `scripts/gate/` | `scripts/fusion_ops/gate/` |
| `scripts/generate/` | `scripts/fusion_ops/generate/` |
| `scripts/experiment/` | `scripts/fusion_ops/experiment/` |
| `scripts/benchmark_compare/` | `scripts/fusion_ops/benchmark_compare/` |
| `scripts/log_analyzer/` | `scripts/fusion_ops/log_analyzer/` |
| `scripts/maintenance/` | `scripts/fusion_ops/maintenance/` |
| `scripts/common/` | `scripts/fusion_ops/common/` |
| `.claude/skills/cannsim/` | `skills/cannsim/` |
| `.claude/skills/compile/` | `skills/ascendc-compile/` |
| `.claude/skills/ttk/` | `skills/ascendc-ttk/` |
| `.claude/skills/perf-tuning/` | `skills/ascendc-perf-tuning/` |
| `.claude/skills/precision-verify-and-debug/` | `skills/ascendc-precision-verify/` |
| `.claude/skills/gitcode/` | `skills/gitcode/` |
| `.claude/skills/log-analyze/` | `skills/ascendc-log-analyze/` |
| `.claude/skills/ascendc-whitebox-design/` | `skills/ascendc-whitebox-design/` |
| `.claude/skills/skill-creator/` | `skills/skill-creator/` |

Files requiring path updates:
1. `CLAUDE.md` — references agents, scripts, docs, skills, workflows
2. `agent.md` — same as CLAUDE.md
3. `dispatch_templates.md` — references agents, scripts, knowledge
4. All 20 agent prompt files — reference knowledge paths, scripts, other agents
5. Python scripts — `config.py` reads config.yaml, other scripts import from `scripts.*`
6. Skill SKILL.md files — reference their own scripts/ and references/
7. Workflow files — reference agents and scripts
8. **Existing opencann-skills files** — root `AGENTS.md` and root `CLAUDE.md` (if exists) reference regbase paths that must be updated to fusion-ops
9. Test files — `tests/` contain path references to `scripts/` that need updating (e.g., `Path(__file__).resolve().parent.parent` patterns)

Note: `docs/knowledge/reference_patterns/` contains C++ `.h` files (code references), not markdown. Copy as-is, no path updates needed.

## Not Migrated

| Item | Reason |
|---|---|
| `output/` | Generated runtime artifacts |
| `logs/` | Generated logs |
| `note/` | Developer notes |
| `extra-info/` | Legacy data dumps |
| `glm4-finetune/` | GLM4 fine-tuning (separate concern) |
| `docs/superpowers/` | Historical design docs from ascendc-agent |
| `.git/` | Version control |
| `config.yaml` | Active config (user-specific, not tracked) |

## Quickstart

New `quickstart.md` will follow the same pattern as regbase-dev-team's updated quickstart: user actions only, standard input template, agent handles config automatically. Template expanded to cover all 3 platforms (regbase/dag/membase).

## Init Script

New `init.sh` adapted from ascendc-agent's `configure.sh` + existing regbase init.sh patterns.
