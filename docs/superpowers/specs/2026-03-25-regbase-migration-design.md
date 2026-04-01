# ascendc-agent Regbase Workflow Migration to opencann-skills

## Overview

Migrate the core "new operator development" workflow from the ascendc-agent project into the opencann-skills repository, scoped to the Ascend950 regbase paradigm. The migration is fully self-contained with zero dependencies on existing opencann-skills components and zero modifications to existing files.

### Design Principles

1. **Incremental addition, no modification** - Only add new files/directories, never modify existing components
2. **Self-contained** - Zero runtime dependency on any existing Skill, Agent, or Team in opencann-skills
3. **Single Skill** - All harness capabilities (gate-check, validate-op, knowledge-route, skeleton-gen) consolidated into one Skill: `ascendc-regbase-dev`
4. **No Skill-Subagent nesting** - Subagents hold no Skills; knowledge is routed through the Team layer via Task prompts
5. **Programmatic harness preserved** - Gate checks, structural validation, API whitelist scanning, and knowledge routing remain as Python scripts with deterministic exit codes

### Source and Target

- **Source**: `/mnt/workspace/code/ascendc-agent` (ascendc-agent project)
- **Target**: `/mnt/workspace/code/opencann-skills` (opencann-skills repository)
- **Scope**: New operator development workflow, regbase mode only
- **Excluded**: DAG mode, 910b/membase mode, experiment framework, benchmark tools, log analyzer, external documentation (ascendc_dev_guide, op_dev_tool_guide), glm4-finetune

---

## Component Inventory

### New Components Summary

| Type | Count | Names |
|------|-------|-------|
| Skill | 1 (+ ~28 reference files) | `ascendc-regbase-dev` |
| Agents | 9 (+ 5 implementer references) | Under `agents/regbase/` |
| Team | 1 (+ 6 support files) | `ascendc-regbase-dev-team` |
| Scripts | ~26 files | Under `scripts/regbase_harness/` |
| **Total** | **~76 files** | |

### Impact Matrix

| Component Type | Added | Modified | Deleted |
|---------------|-------|----------|---------|
| Skills | 1 | 0 | 0 |
| Agents | 9 (in 1 new subdirectory) | 0 | 0 |
| Teams | 1 | 0 | 0 |
| Scripts | ~26 files | 0 | 0 |
| Existing AGENTS.md | - | 0 | 0 |
| Existing docs/ | - | 0 | 0 |

---

## Directory Structure

```
opencann-skills/
│
├── agents/
│   ├── regbase/                                    NEW
│   │   ├── ascendc-regbase-req-analyst/
│   │   │   └── ascendc-regbase-req-analyst.md
│   │   ├── ascendc-regbase-op-designer/
│   │   │   └── ascendc-regbase-op-designer.md
│   │   ├── ascendc-regbase-plan-writer/
│   │   │   └── ascendc-regbase-plan-writer.md
│   │   ├── ascendc-regbase-op-implementer/
│   │   │   ├── ascendc-regbase-op-implementer.md
│   │   │   └── references/
│   │   │       ├── 950_regbase.md
│   │   │       ├── pattern_foreach.md
│   │   │       ├── pattern_norm.md
│   │   │       ├── pattern_index.md
│   │   │       └── pattern_loss_dag.md
│   │   ├── ascendc-regbase-op-validator/
│   │   │   └── ascendc-regbase-op-validator.md
│   │   ├── ascendc-regbase-spec-reviewer/
│   │   │   └── ascendc-regbase-spec-reviewer.md
│   │   ├── ascendc-regbase-cross-reviewer/
│   │   │   └── ascendc-regbase-cross-reviewer.md
│   │   ├── ascendc-regbase-compile-debugger/
│   │   │   └── ascendc-regbase-compile-debugger.md
│   │   └── ascendc-regbase-precision-debugger/
│   │       └── ascendc-regbase-precision-debugger.md
│   │
│   └── (existing 8 agents unchanged)
│
├── skills/
│   ├── ascendc-regbase-dev/                        NEW
│   │   ├── SKILL.md
│   │   └── references/
│   │       ├── INDEX.md
│   │       ├── operator_classification.md
│   │       ├── ascendc_programming_guide.md
│   │       ├── process_cards.md
│   │       ├── requirements_question_checklist.md
│   │       ├── hardware_spec.md
│   │       ├── tiling_strategies.md
│   │       ├── tiling_pattern_reduction.md
│   │       ├── tiling_pattern_norm.md
│   │       ├── tiling_pattern_loss.md
│   │       ├── tiling_pattern_interpolation.md
│   │       ├── tiling_pattern_index.md
│   │       ├── tiling_checklist.md
│   │       ├── coding_conventions.md
│   │       ├── op_structure_guide_regbase.md
│   │       ├── api_reference_host.md
│   │       ├── performance_patterns.md
│   │       ├── reduction_optimization.md
│   │       ├── ops_math_build_guide.md
│   │       └── regbase/
│   │           ├── api_reference.md
│   │           ├── api_whitelist.md
│   │           ├── kernel_code_patterns.md
│   │           ├── tiling_manual.md
│   │           ├── pitfalls_api.md
│   │           ├── pitfalls_tiling.md
│   │           ├── pitfalls_dtype.md
│   │           ├── pitfalls_runtime.md
│   │           └── pitfalls_structure.md
│   │
│   └── (existing 17 skills unchanged)
│
├── teams/
│   ├── ascendc-regbase-dev-team/                   NEW
│   │   ├── AGENTS.md
│   │   ├── quickstart.md
│   │   ├── init.sh
│   │   └── references/
│   │       ├── new-operator-workflow.md
│   │       ├── dispatch-templates.md
│   │       ├── error-handling.md
│   │       └── state-management.md
│   │
│   └── (existing 3 teams unchanged)
│
└── scripts/
    ├── regbase_harness/                            NEW
    │   ├── __init__.py
    │   ├── config.py
    │   ├── config.example.yaml
    │   ├── env_check.py
    │   ├── knowledge_match.py
    │   ├── validate_op.py
    │   ├── precision_test.py
    │   ├── gate/
    │   │   ├── __init__.py
    │   │   ├── check.py
    │   │   ├── contracts.py
    │   │   ├── completeness.py
    │   │   ├── cross_stage.py
    │   │   ├── build_verify.py
    │   │   ├── compile_test.py
    │   │   ├── lint_operator.py
    │   │   └── test_integrity.py
    │   ├── generate/
    │   │   ├── __init__.py
    │   │   ├── skeleton.py
    │   │   ├── golden.py
    │   │   ├── smoke_cases.py
    │   │   ├── unit_tests.py
    │   │   ├── test_cases.py
    │   │   ├── expected_inputs.py
    │   │   ├── input_tracer.py
    │   │   └── pipeline.py
    │   └── data/
    │       └── operator_catalog.json
    │
    └── init_dev.py (existing, unchanged)
```

---

## Skill Design: `ascendc-regbase-dev`

### SKILL.md Structure

Single Skill with 4 operational modes, selected by trigger keywords.

| Mode | Trigger Keywords | Script | Return |
|------|-----------------|--------|--------|
| `gate-check` | "gate check", "阶段验证", "门控" | `scripts/regbase_harness/gate/check.py --stage={name}` | exit 0 (PASS) / exit 1 (FAIL) + error details |
| `validate-op` | "验证算子", "结构检查", "跨文件一致性" | `scripts/regbase_harness/validate_op.py {op_path}` | 23-item check report + auto-fix report |
| `knowledge-route` | "知识匹配", "加载知识", before dispatching subagent | `scripts/regbase_harness/knowledge_match.py --spec {spec.json} --platform-dir skills/ascendc-regbase-dev/references/ --agent {name} --top 5` | List of Read() instructions (file paths + line ranges) |
| `skeleton-gen` | "生成骨架", "skeleton", "初始化算子" | `scripts/regbase_harness/generate/pipeline.py --spec {spec.json} --design {design.md}` | Generated file manifest |

### Knowledge Base (references/)

Self-contained knowledge library migrated from `ascendc-agent/docs/knowledge/`. Contains platform-independent files at root level and regbase-specific files under `regbase/` subdirectory.

**Source mapping**:
- `references/*.md` (root) ← `ascendc-agent/docs/knowledge/` (platform-independent) + `ascendc-agent/docs/knowledge/950/` (platform-level)
- `references/regbase/` ← `ascendc-agent/docs/knowledge/950/regbase/`

**Excluded from migration**:
- `ascendc-agent/docs/knowledge/950/dag/` (out of scope)
- `ascendc-agent/docs/knowledge/910b/` (out of scope)
- `ascendc-agent/docs/ascendc_dev_guide/` (external documentation)
- `ascendc-agent/docs/op_dev_tool_guide/` (external documentation)

---

## Agent Design: `agents/regbase/`

### Common Agent Format

Every agent follows the opencann-skills convention:

```yaml
---
name: ascendc-regbase-{role}
description: {role description}
mode: subagent
permission:
  edit: allow
  bash: allow
# No skills field - agents do not hold any Skills
---

{prompt content migrated from ascendc-agent}
```

### Agent Roster

| # | Agent Name | Source | Model | Core Responsibility | Output |
|---|-----------|--------|-------|-------------------|--------|
| 1 | ascendc-regbase-req-analyst | requirements_analyst.md | Sonnet | Mode A: ambiguity detection; Mode C: spec generation | spec.json, questions.json |
| 2 | ascendc-regbase-op-designer | designer.md | Opus | Architecture design, tiling strategy, memory layout | design.md |
| 3 | ascendc-regbase-plan-writer | plan_writer.md | Opus | Implementation plan decomposition into Phase 1/2 tasks | implementation_plan.md |
| 4 | ascendc-regbase-op-implementer | implementer/main.md + sub-modules | Opus | Per-task code generation (Phase 1: Host, Phase 2: Kernel) | Source code in ops-* repo |
| 5 | ascendc-regbase-op-validator | validator.md | Sonnet | 5-stage structural validation, 23 cross-file checks | validation_report.md |
| 6 | ascendc-regbase-spec-reviewer | spec_reviewer.md | Sonnet | 8-point compliance review + phase1_lite mode | spec_review.json |
| 7 | ascendc-regbase-cross-reviewer | cross_reviewer.md | Sonnet | design_review / code_review dual mode | cross_review_*.json |
| 8 | ascendc-regbase-compile-debugger | compile_debugger.md | Opus | Compilation error decision tree, max 10 rounds | debug_report.md, fix_state.md |
| 9 | ascendc-regbase-precision-debugger | precision_debugger.md | Opus | Precision diagnosis, lightweight summary feedback, max 10 rounds | precision_fix_summary.json |

### Knowledge Reference Protocol

All agents use the same knowledge path convention embedded in their prompts:

```
PLATFORM_DIR = skills/ascendc-regbase-dev/references/

Immediate read: spec.json, design.md, op_issues.json,
                {PLATFORM_DIR}/regbase/api_whitelist.md
On-demand Grep: {PLATFORM_DIR}/regbase/pitfalls_*.md
```

Knowledge is NOT injected via Skill mechanism. Instead:
1. Team calls `ascendc-regbase-dev` (mode=knowledge-route) → gets file path list
2. Team writes paths into Subagent's Task prompt
3. Subagent reads files via Read() tool (results are compressible by the system)

### Implementer Special Structure

The implementer agent has a `references/` subdirectory containing platform-specific code generation rules:

```
agents/regbase/ascendc-regbase-op-implementer/
├── ascendc-regbase-op-implementer.md
└── references/
    ├── 950_regbase.md          Regbase kernel generation rules
    ├── pattern_foreach.md      Elementwise pattern specialization
    ├── pattern_norm.md         Normalization pattern
    ├── pattern_index.md        Index/scatter pattern
    └── pattern_loss_dag.md     Loss pattern
```

---

## Team Design: `ascendc-regbase-dev-team`

### AGENTS.md Configuration

```yaml
---
name: ascendc-regbase-dev-team
description: Self-contained Ascend950 regbase operator development team with programmatic gate controls
mode: primary
skills:
  - ascendc-regbase-dev
permission:
  external_directory: allow
---
```

### 5-Stage Workflow with 6 Programmatic Gates

#### Stage 1: Requirements → spec.json

| Step | Action | Actor |
|------|--------|-------|
| 1.1 | Environment check (CANN, repos) | Team (bash) |
| 1.2 | Ambiguity detection | Subagent: regbase-req-analyst (mode=ambiguity) |
| 1.3 | User confirmation | Team (display questions.json, wait) |
| 1.4 | Spec generation | Subagent: regbase-req-analyst (mode=spec) |
| **Gate** | `gate-check --stage=post_spec` | **Skill (programmatic, exit 0/1)** |

#### Stage 2: Design → design.md

| Step | Action | Actor |
|------|--------|-------|
| 2.1 | Knowledge routing | Skill: ascendc-regbase-dev (mode=knowledge-route) |
| 2.2 | Operator design | Subagent: regbase-op-designer (with knowledge paths) |
| **Gate** | `gate-check --stage=post_design` | **Skill (programmatic)** |
| 2.3 | Design cross-review | Subagent: regbase-cross-reviewer (mode=design_review) |
| 2.4 | Skeleton generation | Skill: ascendc-regbase-dev (mode=skeleton-gen) |
| 2.5 | Implementation planning | Subagent: regbase-plan-writer |
| **Gate** | `gate-check --stage=post_plan` | **Skill (programmatic)** |

#### Stage 3: Implementation → code

| Step | Action | Actor |
|------|--------|-------|
| 3.1a | Phase 1 (Host + skeleton): per-task loop | Skill knowledge-route → Subagent regbase-op-implementer |
| 3.1a | Compilation | Team (bash build.sh) |
| 3.1a | On failure: debug loop (max 10) | Subagent: regbase-compile-debugger |
| **Gate** | `gate-check --stage=post_compile` | **Skill (programmatic)** |
| 3.1a-r | Phase 1 skeleton review | Subagent: regbase-spec-reviewer (phase1_lite) |
| 3.1b | Phase 2 (Kernel): per-task loop | Same pattern as 3.1a |
| 3.1b | Structural validation (23 checks) | Skill: ascendc-regbase-dev (mode=validate-op) |
| **Gate** | `gate-check --stage=post_implement` | **Skill (programmatic)** |
| 3.2 | Spec compliance review (8 checks) | Subagent: regbase-spec-reviewer (full) |
| 3.3 | Code cross-review | Subagent: regbase-cross-reviewer (mode=code_review) |

#### Stage 4: Verification → precision report

| Step | Action | Actor |
|------|--------|-------|
| 4.1 | Static validation | Subagent: regbase-op-validator |
| 4.2 | Compilation | Team (bash) |
| 4.3 | Unit tests | Team (bash) |
| 4.4 | Smoke tests (TTK) | Team (bash) |
| **Gate** | `gate-check --stage=pre_test` | **Skill (programmatic)** |
| 4.5 | Precision test | Team (precision_test.py) |
| 4.6 | Precision debug loop (max 10) | Subagent: regbase-precision-debugger → Team reads 20-line summary → compile + regression |

#### Stage 5: Summary

| Step | Action | Actor |
|------|--------|-------|
| 5.1 | Artifact manifest + build commands + next steps | Team |

### Team Responsibility Boundary

**Team does**: Call Skills (programmatic), dispatch Subagents (LLM), execute bash (compile/test), route decisions based on Subagent output, manage output/{op}/ state

**Team does NOT**: Write code, design operators, debug errors, modify source files, bypass gates

### State Management: output/{op}/

```
output/{op}/
├── spec.json                      Step 1.4 (immutable after gate)
├── questions.json                 Step 1.2
├── design.md                      Step 2.2 (immutable after gate)
├── cross_review_design.json       Step 2.3
├── implementation_plan.md         Step 2.5
├── spec_review_phase1.json        Step 3.1a-review
├── spec_review.json               Step 3.2
├── cross_review_code.json         Step 3.3
├── validation_report.md           Step 4.1
├── precision_report.json          Step 4.5
├── precision_fix_summary.json     Step 4.6 (lightweight, 20 lines)
├── op_issues.json                 Accumulated across all agents (shared read/write)
└── fix_state.md                   Compilation debug loop state
```

### Error Recovery Strategy

**Compilation errors**:
1. Round 1: Re-dispatch implementer with error log
2. Round 2+: Dispatch compile-debugger with error log + fix_state.md
3. Fast escalation: API not in whitelist → Grep confirm → write op_issues.json (blocking) → stop
4. Repeated pattern: Same fix 2 consecutive rounds → escalate to user
5. Hard limit: 10 rounds

**Precision errors**:
1. Each round: precision-debugger outputs precision_fix_summary.json (20 lines)
2. Team reads ONLY the summary (not the full report) to prevent context bloat
3. Escalation flags: `escalate=true` → stop and report to user; `failure_origin=design_error` → stop
4. Hard limit: 10 rounds

---

## Python Toolchain: `scripts/regbase_harness/`

### File Inventory

| File | Source | Purpose |
|------|--------|---------|
| `config.py` | ascendc-agent/scripts/config.py | Load config.yaml, expose workspace paths |
| `config.example.yaml` | ascendc-agent/config.example.yaml | Configuration template |
| `env_check.py` | ascendc-agent/scripts/env_check.py | Pre-flight CANN/repos validation |
| `knowledge_match.py` | ascendc-agent/scripts/knowledge_match.py | Keyword extraction → @keywords matching → Top-N |
| `validate_op.py` | ascendc-agent/scripts/validate_op.py | 23-item cross-file consistency checks |
| `precision_test.py` | ascendc-agent/scripts/precision_test.py | Unified TTK/cannsim precision test runner |
| `gate/check.py` | ascendc-agent/scripts/gate/check.py | 6 gate entry points |
| `gate/contracts.py` | ascendc-agent/scripts/gate/contracts.py | Schema validation |
| `gate/completeness.py` | ascendc-agent/scripts/gate/completeness.py | Content completeness checks |
| `gate/cross_stage.py` | ascendc-agent/scripts/gate/cross_stage.py | Cross-stage consistency |
| `gate/build_verify.py` | ascendc-agent/scripts/gate/build_verify.py | Build artifact (.o) verification |
| `gate/lint_operator.py` | ascendc-agent/scripts/gate/lint_operator.py | Operator linting |
| `gate/test_integrity.py` | ascendc-agent/scripts/gate/test_integrity.py | Test result integrity |
| `generate/skeleton.py` | ascendc-agent/scripts/generate/skeleton.py | Operator skeleton generation |
| `generate/golden.py` | ascendc-agent/scripts/generate/golden.py | Python golden reference |
| `generate/smoke_cases.py` | ascendc-agent/scripts/generate/smoke_cases.py | Smoke test case generation |
| `generate/unit_tests.py` | ascendc-agent/scripts/generate/unit_tests.py | UT code generation |
| `gate/compile_test.py` | ascendc-agent/scripts/gate/compile_test.py | Compilation test execution |
| `generate/pipeline.py` | ascendc-agent/scripts/generate/pipeline.py | Orchestrate: skeleton → golden → smoke → UT |
| `generate/test_cases.py` | ascendc-agent/scripts/generate/test_cases.py | Comprehensive test case CSV generation |
| `generate/expected_inputs.py` | ascendc-agent/scripts/generate/expected_inputs.py | Expected input range computation |
| `generate/input_tracer.py` | ascendc-agent/scripts/generate/input_tracer.py | Input shape extraction from op definitions |
| `data/operator_catalog.json` | ascendc-agent/scripts/data/operator_catalog.json | 702 operator metadata |

### Migration Modifications

| File | Change |
|------|--------|
| `config.py` | Default knowledge path → `skills/ascendc-regbase-dev/references/`; `PROJECT_ROOT` recalculated to resolve to opencann-skills root (2 levels up from `scripts/regbase_harness/`) |
| `knowledge_match.py` | Default `--platform-dir` → `skills/ascendc-regbase-dev/references/` |
| `validate_op.py` | api_whitelist search path → `skills/ascendc-regbase-dev/references/regbase/` |
| All imports | Rewrite `from scripts.config import cfg` → relative import `from .config import cfg`; `from scripts.gate.xxx` → `from .gate.xxx`; etc. The source uses absolute imports rooted at `scripts.`, all must be converted to relative imports within the `regbase_harness` package. Note: directory uses hyphen (`regbase_harness`) but internal imports use only relative paths (`.config`, `.gate.xxx`), so the hyphen does not affect Python imports. |

### Excluded from Migration

| Component | Reason |
|-----------|--------|
| `scripts/experiment/` | Evaluation framework, not core workflow |
| `scripts/benchmark_compare/` | Comparison tool, independent feature |
| `scripts/log_analyzer/` | Log analysis, can be added later |
| `scripts/maintenance/` | Repository maintenance scripts |
| `scripts/common/` | Utility module (analysis_models.py); verified no core scripts import from it |
| `data/tiling_index.json` | Does not exist in source; operator_catalog.json is sufficient |
| `agents/architect.md` | Protected-path reviewer; responsibility covered by opencann-skills' own governance |
| `agents/tester.md` | TTK/cannsim test execution; responsibility absorbed by Team direct execution + precision_test.py |
| Knowledge: `hook_interface.md` | Hook system config, not relevant to regbase operator development |
| Knowledge: `aclnn_manual_install.md` | Installation guide, not development knowledge |
| Knowledge: `performance_patterns_shared.md` | Shared perf patterns; `performance_patterns.md` (950-specific) is migrated instead |
| Knowledge: `950/api_reference_sync.md` | Sync API reference; can be added later if needed |

---

## Migration Phases

### Phase 0: Python Toolchain

**Goal**: Set up `scripts/regbase_harness/` directory with working Python tools.

| Task | Description |
|------|-------------|
| 0.1 | Create `scripts/regbase_harness/` directory structure |
| 0.2 | Copy Python files from ascendc-agent/scripts/ |
| 0.3 | Adjust import paths and default config paths |
| 0.4 | **Acceptance**: Each script runs `--help` successfully |

### Phase 1: Skill + Knowledge Base

**Goal**: Create `skills/ascendc-regbase-dev/` with SKILL.md and complete knowledge library.

| Task | Description |
|------|-------------|
| 1.1 | Create `skills/ascendc-regbase-dev/` directory |
| 1.2 | Write SKILL.md (4 modes) |
| 1.3 | Copy knowledge files from ascendc-agent/docs/knowledge/ to references/ |
| 1.4 | **Acceptance**: `knowledge_match.py` with new path returns correct matches |

### Phase 2: 9 Agents

**Goal**: Create `agents/regbase/` with all 9 agents in opencann-skills format.

| Task | Description |
|------|-------------|
| 2.1 | Create `agents/regbase/` directory |
| 2.2 | Migrate each agent prompt, adapt YAML frontmatter (mode: subagent, no skills) |
| 2.3 | Update all knowledge paths to `skills/ascendc-regbase-dev/references/` |
| 2.4 | Copy implementer's references/ sub-modules |
| 2.5 | **Acceptance**: Each agent dispatched independently behaves correctly |

### Phase 3: Team + Integration

**Goal**: Create `teams/ascendc-regbase-dev-team/` and validate end-to-end.

| Task | Description |
|------|-------------|
| 3.1 | Create `teams/ascendc-regbase-dev-team/` directory |
| 3.2 | Write AGENTS.md (5-stage workflow with 6 gates) |
| 3.3 | Write references/ (dispatch templates, error handling, state management) |
| 3.4 | Write quickstart.md + init.sh |
| 3.5 | **Acceptance**: End-to-end test with `add` operator passes all gates |

### Phase Dependencies

```
Phase 0 ──► Phase 1 ──► Phase 2 ──► Phase 3
(scripts)   (skill)     (agents)    (team)
```

- Phase 1 depends on Phase 0: SKILL.md references scripts/regbase_harness/ paths
- Phase 2 depends on Phase 1: Agent prompts reference skills/ascendc-regbase-dev/references/
- Phase 3 depends on Phase 2: Team dispatches agents/regbase/ agents

---

## Architectural Decisions

### AD-1: Self-Contained Over Reuse

**Decision**: The regbase migration does not depend on any existing opencann-skills component.

**Rationale**: Maximizes portability and isolation. Knowledge duplication with existing Skills (e.g., ascendc-tiling-design, ascendc-npu-arch) is accepted as the cost of independence. Future unification is possible but out of scope.

### AD-2: Single Skill Over Multiple

**Decision**: All harness capabilities consolidated into one Skill (`ascendc-regbase-dev`) with 4 modes.

**Rationale**: Minimizes new Skill count. The 4 modes (gate-check, validate-op, knowledge-route, skeleton-gen) are all called by the same Team and share the same knowledge base, so splitting them provides no decoupling benefit.

### AD-3: No Skill-Subagent Nesting

**Decision**: Subagents hold zero Skills. Knowledge flows through Task prompts, not Skill injection.

**Rationale**: Per the analysis in skill-vs-subagent.md, nesting Skills inside Subagents creates a double black box (Team can't see what Skills the Subagent loaded) and context pollution (Skill content persists in isolated Subagent context). The chosen pattern: Team calls knowledge-route Skill → gets file paths → writes paths into Task prompt → Subagent reads via Read() tool (compressible).

### AD-4: Programmatic Gates Are Non-Negotiable

**Decision**: All 6 gates remain as Python scripts with deterministic exit codes. No gate logic is implemented as Prompt instructions.

**Rationale**: This is the core harness advantage of ascendc-agent. Gate scripts (contracts.py, completeness.py, cross_stage.py, build_verify.py, lint_operator.py, test_integrity.py) produce exit code 0/1 that the LLM cannot forge. Converting these to Prompt-based checks would defeat the purpose of the migration.

### AD-5: Coexistence With Existing ops-dev-team

**Decision**: `ascendc-regbase-dev-team` coexists alongside `ascendc-ops-dev-team`. Users choose based on use case.

**Rationale**:
- `ops-dev-team`: Human-in-the-loop, iterative development, flexible workflow
- `regbase-dev-team`: Programmatic gates, automated validation, production-grade pipeline
- No overlap in agents dispatched (different agent sets)

---

## Success Criteria

1. All 6 gate checks execute as Python scripts with deterministic exit codes
2. `validate_op.py` performs 23 cross-file consistency checks against the new knowledge base location
3. `knowledge_match.py` correctly routes knowledge from `skills/ascendc-regbase-dev/references/`
4. No existing opencann-skills file is modified
5. End-to-end test: simple operator (add) completes all 5 stages through `ascendc-regbase-dev-team`
