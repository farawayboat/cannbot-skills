# Ops-Direct-Invoke Regbase Inline Branch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `ascend950 / regbase` support to the existing `ops/teams/ops-direct-invoke/` workflow by introducing a shared `ascendc-regbase-dev` skill and wiring an inline regbase branch into the current team workflow files.

**Architecture:** Reuse the current `ops-direct-invoke` team and shared `ascendc-kernel-*` agents. Move the already drafted regbase knowledge, reference-operator, review, and template assets out of the temporary standalone team shell into one shared skill, then patch the current `AGENTS.md`, `development-guide.md`, and `task-prompts.md` so regbase tasks explicitly load that skill instead of silently following the current template-first path.

**Tech Stack:** Git worktree, Bash, Markdown, existing shell-based unit tests, `rg`, `cp`, `git rm`, shared `ops/skills/*`, shared `ops/agents/*`

---

## File Structure

### Existing files to modify

- `ops/teams/ops-direct-invoke/AGENTS.md`
- `ops/teams/ops-direct-invoke/workflows/development-guide.md`
- `ops/teams/ops-direct-invoke/workflows/task-prompts.md`

### New files to create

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
- `tests/unit/teams/test-ops-direct-invoke-regbase.sh`

### Existing drafted files to mine, then delete

- `ops/teams/regbase-ops-direct-invoke/AGENTS.md`
- `ops/teams/regbase-ops-direct-invoke/init.sh`
- `ops/teams/regbase-ops-direct-invoke/quickstart.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/development-guide.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/task-prompts.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/references/knowledge/950_regbase_api_reference.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/references/knowledge/950_regbase_api_sync.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/references/knowledge/950_regbase_api_whitelist.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/references/knowledge/950_regbase_operator_patterns.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/references/knowledge/operator_precision_guide.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/references/reference-ops/catalog.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/references/reference-ops/fusion-selection.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/references/reference-ops/case-notes/README.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/references/review/review-checklist.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/references/review/fusion-review-checklist.md`
- `ops/teams/regbase-ops-direct-invoke/workflows/templates/fusion-design-template.md`
- `tests/unit/teams/test-regbase-ops-direct-invoke.sh`

### Existing source material to reference only

- `/tmp/pr-ops/teams/ascendc-regbase-dev-team/references/workflows/direct_invoke_operator.md`
- `/tmp/pr-ops/teams/ascendc-regbase-dev-team/references/operator_catalog.json`
- `/tmp/pr-ops/teams/ascendc-regbase-dev-team/references/knowledge_notes/*.md`

### Verification targets

- `bash tests/unit/teams/test-ops-direct-invoke-regbase.sh`
- `bash tests/unit/skills/test-structure.sh`
- `bash tests/unit/skills/test-content.sh`
- `bash tests/unit/teams/test-structure.sh`
- `bash tests/unit/teams/test-content.sh`
- `bash tests/unit/agents/test-structure.sh`
- `git diff --check`

### Constraints

- Do not add new workflow files under `ops/teams/ops-direct-invoke/workflows/`
- Do not keep `ops/teams/regbase-ops-direct-invoke/` in the final tree
- `ascend950 / regbase` is the explicit new branch
- `ascend910b / membase` stays compatibility-only in this round
- `operator_catalog.json` must be curated into markdown, not copied wholesale
- Future `ascendc-ops-dev-team` is spec-only; no implementation files for it in this round

## Task 1: Add the Final Inline-Branch Guard Test

**Files:**
- Create: `tests/unit/teams/test-ops-direct-invoke-regbase.sh`
- Test: `tests/unit/teams/test-ops-direct-invoke-regbase.sh`

- [ ] **Step 1: Write the failing guard test for the final shape**

Create `tests/unit/teams/test-ops-direct-invoke-regbase.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
source "$ROOT_DIR/tests/lib/test-helpers.sh"

TEAM_DIR="$ROOT_DIR/ops/teams/ops-direct-invoke"
SKILL_DIR="$ROOT_DIR/ops/skills/ascendc-regbase-dev"
TEAM_FILE="$TEAM_DIR/AGENTS.md"
DEV_GUIDE="$TEAM_DIR/workflows/development-guide.md"
TASK_PROMPTS="$TEAM_DIR/workflows/task-prompts.md"

FAILED=0

require_file() {
    local path="$1"
    local label="$2"
    if [ -f "$path" ]; then
        print_pass "$label"
    else
        print_fail "$label"
        FAILED=1
    fi
}

require_pattern() {
    local path="$1"
    local pattern="$2"
    local label="$3"
    if grep -Fq -- "$pattern" "$path"; then
        print_pass "$label"
    else
        print_fail "$label"
        FAILED=1
    fi
}

reject_path() {
    local path="$1"
    local label="$2"
    if [ -e "$path" ]; then
        print_fail "$label"
        FAILED=1
    else
        print_pass "$label"
    fi
}

echo "=== Test: Ops Direct Invoke Regbase Inline Branch ==="
echo ""

print_section_header "Shared Skill"
require_file "$SKILL_DIR/SKILL.md" "regbase skill exists"
require_file "$SKILL_DIR/references/knowledge/regbase_api_reference.md" "regbase_api_reference exists"
require_file "$SKILL_DIR/references/knowledge/regbase_api_sync.md" "regbase_api_sync exists"
require_file "$SKILL_DIR/references/knowledge/regbase_api_whitelist.md" "regbase_api_whitelist exists"
require_file "$SKILL_DIR/references/knowledge/regbase_operator_patterns.md" "regbase_operator_patterns exists"
require_file "$SKILL_DIR/references/knowledge/precision_guide.md" "precision_guide exists"
require_file "$SKILL_DIR/references/reference-ops/catalog.md" "reference-ops catalog exists"
require_file "$SKILL_DIR/references/reference-ops/fusion-selection.md" "fusion-selection exists"
require_file "$SKILL_DIR/references/review/review-checklist.md" "review-checklist exists"
require_file "$SKILL_DIR/references/review/fusion-review-checklist.md" "fusion-review-checklist exists"
require_file "$SKILL_DIR/templates/regbase-fusion-design-template.md" "regbase fusion template exists"

print_section_header "Team Wiring"
require_pattern "$TEAM_FILE" "ascend950 / regbase" "AGENTS mentions ascend950 / regbase"
require_pattern "$TEAM_FILE" "/ascendc-regbase-dev" "AGENTS loads the shared regbase skill"
require_pattern "$DEV_GUIDE" "## 0. 平台分流与 Regbase 分支" "development-guide has regbase branch section"
require_pattern "$DEV_GUIDE" "/ascendc-regbase-dev" "development-guide references the shared regbase skill"
require_pattern "$TASK_PROMPTS" "/ascendc-regbase-dev/references/knowledge/" "task-prompts load regbase knowledge"
require_pattern "$TASK_PROMPTS" "/ascendc-regbase-dev/references/review/review-checklist.md" "task-prompts load regbase review checklist"

print_section_header "Obsolete Shell Removed"
reject_path "$ROOT_DIR/ops/teams/regbase-ops-direct-invoke" "standalone regbase team shell removed"
reject_path "$ROOT_DIR/tests/unit/teams/test-regbase-ops-direct-invoke.sh" "old standalone team test removed"

echo ""
if [ "$FAILED" -ne 0 ]; then
    print_status_failed
    exit 1
fi
print_status_passed
```

- [ ] **Step 2: Run the new guard and confirm it fails on the current branch**

Run:

```bash
bash tests/unit/teams/test-ops-direct-invoke-regbase.sh
```

Expected:

- FAIL because `ops/skills/ascendc-regbase-dev/` does not exist yet
- FAIL because `ops-direct-invoke` files do not yet reference the shared regbase skill
- FAIL because `ops/teams/regbase-ops-direct-invoke/` still exists

- [ ] **Step 3: Commit the red guard**

Run:

```bash
git add tests/unit/teams/test-ops-direct-invoke-regbase.sh
git commit -m "test: add ops-direct-invoke regbase guard"
```

## Task 2: Add the Shared `ascendc-regbase-dev` Skill

**Files:**
- Create: `ops/skills/ascendc-regbase-dev/SKILL.md`
- Create: `ops/skills/ascendc-regbase-dev/references/knowledge/*.md`
- Create: `ops/skills/ascendc-regbase-dev/references/reference-ops/*`
- Create: `ops/skills/ascendc-regbase-dev/references/review/*`
- Create: `ops/skills/ascendc-regbase-dev/templates/regbase-fusion-design-template.md`
- Test: `tests/unit/skills/test-structure.sh`
- Test: `tests/unit/skills/test-content.sh`

- [ ] **Step 1: Create the skill directory layout**

Run:

```bash
mkdir -p \
  ops/skills/ascendc-regbase-dev/references/knowledge \
  ops/skills/ascendc-regbase-dev/references/reference-ops/case-notes \
  ops/skills/ascendc-regbase-dev/references/review \
  ops/skills/ascendc-regbase-dev/templates
```

- [ ] **Step 2: Write `SKILL.md`**

Create `ops/skills/ascendc-regbase-dev/SKILL.md`:

```md
---
name: ascendc-regbase-dev
description: Ascend C regbase 开发知识与融合资产，服务于 ascend950/regbase 场景下的设计、实现、审查与参考算子融合。触发：用户提及 “ascend950”“regbase”“参考算子融合”“regbase 设计”“regbase 开发”“regbase 审查” 时使用。
---

# Ascend C Regbase Development

用于在现有 team workflow 已判定进入 regbase 分支后，提供统一的知识、参考算子、审查规则和模板资产。

## 使用顺序

1. 先读 `references/knowledge/`
2. 如任务是参考算子驱动融合，再读 `references/reference-ops/`
3. 审查时读 `references/review/`
4. 需要整理融合设计时，使用 `templates/regbase-fusion-design-template.md`

## 资产范围

- `references/knowledge/`：regbase API 与实现模式
- `references/reference-ops/`：精简参考算子索引与融合选型规则
- `references/review/`：regbase 审查清单
- `templates/`：融合设计模板
```

- [ ] **Step 3: Copy and rename the drafted regbase knowledge assets**

Run:

```bash
cp ops/teams/regbase-ops-direct-invoke/workflows/references/knowledge/950_regbase_api_reference.md \
  ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_reference.md
cp ops/teams/regbase-ops-direct-invoke/workflows/references/knowledge/950_regbase_api_sync.md \
  ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_sync.md
cp ops/teams/regbase-ops-direct-invoke/workflows/references/knowledge/950_regbase_api_whitelist.md \
  ops/skills/ascendc-regbase-dev/references/knowledge/regbase_api_whitelist.md
cp ops/teams/regbase-ops-direct-invoke/workflows/references/knowledge/950_regbase_operator_patterns.md \
  ops/skills/ascendc-regbase-dev/references/knowledge/regbase_operator_patterns.md
cp ops/teams/regbase-ops-direct-invoke/workflows/references/knowledge/operator_precision_guide.md \
  ops/skills/ascendc-regbase-dev/references/knowledge/precision_guide.md
cp ops/teams/regbase-ops-direct-invoke/workflows/references/reference-ops/catalog.md \
  ops/skills/ascendc-regbase-dev/references/reference-ops/catalog.md
cp ops/teams/regbase-ops-direct-invoke/workflows/references/reference-ops/fusion-selection.md \
  ops/skills/ascendc-regbase-dev/references/reference-ops/fusion-selection.md
cp ops/teams/regbase-ops-direct-invoke/workflows/references/reference-ops/case-notes/README.md \
  ops/skills/ascendc-regbase-dev/references/reference-ops/case-notes/README.md
cp ops/teams/regbase-ops-direct-invoke/workflows/references/review/review-checklist.md \
  ops/skills/ascendc-regbase-dev/references/review/review-checklist.md
cp ops/teams/regbase-ops-direct-invoke/workflows/references/review/fusion-review-checklist.md \
  ops/skills/ascendc-regbase-dev/references/review/fusion-review-checklist.md
cp ops/teams/regbase-ops-direct-invoke/workflows/templates/fusion-design-template.md \
  ops/skills/ascendc-regbase-dev/templates/regbase-fusion-design-template.md
```

- [ ] **Step 4: Curate the reference-operator catalog header so it clearly states the markdown catalog is extracted, not generated at runtime**

Edit `ops/skills/ascendc-regbase-dev/references/reference-ops/catalog.md` so the top section includes this exact paragraph:

```md
This catalog is a curated markdown subset extracted from the legacy `operator_catalog.json`. It is maintained as a human-reviewed reference list rather than a generated runtime asset.
```

- [ ] **Step 5: Run skill-level structure and content tests**

Run:

```bash
bash tests/unit/skills/test-structure.sh
bash tests/unit/skills/test-content.sh
```

Expected:

- both PASS

- [ ] **Step 6: Re-run the new team guard and confirm it still fails because upper workflow wiring and cleanup are not done yet**

Run:

```bash
bash tests/unit/teams/test-ops-direct-invoke-regbase.sh
```

Expected:

- FAIL because `ops-direct-invoke` does not yet reference `/ascendc-regbase-dev`
- FAIL because `ops/teams/regbase-ops-direct-invoke/` still exists

- [ ] **Step 7: Commit the shared skill**

Run:

```bash
git add ops/skills/ascendc-regbase-dev
git commit -m "feat: add shared regbase skill"
```

## Task 3: Add Regbase Routing to `ops-direct-invoke/AGENTS.md`

**Files:**
- Modify: `ops/teams/ops-direct-invoke/AGENTS.md`
- Test: `tests/unit/teams/test-ops-direct-invoke-regbase.sh`

- [ ] **Step 1: Insert a routing section without changing the existing Step 1-7 numbering**

Add this section to `ops/teams/ops-direct-invoke/AGENTS.md` above `## Task Layer`:

```md
## 平台分流

在保持现有 Step 1-7 主流程不变的前提下，增加以下分流规则：

- 用户明确指定 `ascend950 / regbase` 时，进入 `regbase` 分支。
- 任务属于参考算子驱动融合时，也进入 `regbase` 分支。
- 进入 `regbase` 分支后，MasterAgent 在 Step 2 / Step 3 / Step 4 前先加载 `/ascendc-regbase-dev`。
- `ascend910b / membase` 仍保留为兼容上下文，但不是这条分支的默认目标。
- 其他任务保持当前默认路径不变。
```

- [ ] **Step 2: Run the guard test and confirm the AGENTS-side checks now pass**

Run:

```bash
bash tests/unit/teams/test-ops-direct-invoke-regbase.sh
```

Expected:

- the `AGENTS.md` checks pass
- the script still FAILS because `development-guide.md`, `task-prompts.md`, and old-shell cleanup are not finished

- [ ] **Step 3: Commit the team routing change**

Run:

```bash
git add ops/teams/ops-direct-invoke/AGENTS.md
git commit -m "feat: route regbase branch in ops-direct-invoke"
```

## Task 4: Inline the Regbase Branch into the Existing Workflow Files

**Files:**
- Modify: `ops/teams/ops-direct-invoke/workflows/development-guide.md`
- Modify: `ops/teams/ops-direct-invoke/workflows/task-prompts.md`
- Test: `tests/unit/teams/test-ops-direct-invoke-regbase.sh`
- Test: `tests/unit/teams/test-structure.sh`
- Test: `tests/unit/teams/test-content.sh`

- [ ] **Step 1: Add the front section to `development-guide.md`**

Insert this section near the top of `ops/teams/ops-direct-invoke/workflows/development-guide.md`, before the current coding rules:

```md
## 0. 平台分流与 Regbase 分支

### 0.1 进入条件

满足任一条件时，进入 `regbase` 分支：

- 用户明确指定 `ascend950 / regbase`
- 任务是参考算子驱动融合

### 0.2 知识优先级

进入 `regbase` 分支后，按以下顺序读取：

1. `/ascendc-regbase-dev/references/knowledge/`
2. `/ascendc-regbase-dev/references/reference-ops/`（仅融合任务）
3. `/ascendc-regbase-dev/references/review/`（审查阶段）

### 0.3 与默认模板路径的关系

- 现有 `/ascendc-direct-invoke-template`、`TPipe + TQue<VECIN/VECOUT>`、`DataCopyPad` 规则继续作为当前默认模板路径的优先参考
- 当 `regbase` 分支与默认模板路径发生冲突时，以 `/ascendc-regbase-dev` 的知识与模式为先

### 0.4 范围边界

- `ascend950 / regbase` 是新增主路径
- `ascend910b / membase` 只保留兼容说明
- 全流程仍然只支持 direct-invoke，不回退到完整算子包
```

- [ ] **Step 2: Add conditional regbase text to Step 2 / Step 3 / Step 4 in `task-prompts.md`**

Add these snippets to the corresponding sections in `ops/teams/ops-direct-invoke/workflows/task-prompts.md`:

```md
### Regbase 条件补充

当目标是 `ascend950 / regbase` 时：

- 先读取 `/ascendc-regbase-dev/references/knowledge/`
- 若任务是参考算子驱动融合，再读取 `/ascendc-regbase-dev/references/reference-ops/`
- 输出中必须记录：目标平台、为什么走 regbase、参考来源、复用边界
```

```md
### Regbase 条件补充

当目标是 `ascend950 / regbase` 时：

- 以 `/ascendc-regbase-dev` 的 API whitelist 和 patterns 为主
- `/ascendc-direct-invoke-template` 只作为工程骨架参考，不自动等同于实现范式真源
- 若任务是融合任务，先记录哪些部分复用、哪些部分重写
```

```md
### Regbase 条件补充

当目标是 `ascend950 / regbase` 时：

- 额外读取 `/ascendc-regbase-dev/references/review/review-checklist.md`
- 若任务是融合任务，再读取 `fusion-review-checklist.md`
- 审查结论必须明确：是否按 regbase 知识执行，是否错误回退到了默认模板思路
```

- [ ] **Step 3: Run the team-level tests**

Run:

```bash
bash tests/unit/teams/test-ops-direct-invoke-regbase.sh
bash tests/unit/teams/test-structure.sh
bash tests/unit/teams/test-content.sh
```

Expected:

- `test-structure.sh` PASS
- `test-content.sh` PASS
- `test-ops-direct-invoke-regbase.sh` still FAIL only on the obsolete standalone team shell and old team test still being present

- [ ] **Step 4: Commit the inline workflow branch**

Run:

```bash
git add \
  ops/teams/ops-direct-invoke/workflows/development-guide.md \
  ops/teams/ops-direct-invoke/workflows/task-prompts.md
git commit -m "feat: inline regbase branch into ops-direct-invoke"
```

## Task 5: Remove the Obsolete Standalone Team Shell and Run Final Verification

**Files:**
- Delete: `ops/teams/regbase-ops-direct-invoke/**`
- Delete: `tests/unit/teams/test-regbase-ops-direct-invoke.sh`
- Test: `tests/unit/teams/test-ops-direct-invoke-regbase.sh`
- Test: `tests/unit/skills/test-structure.sh`
- Test: `tests/unit/skills/test-content.sh`
- Test: `tests/unit/teams/test-structure.sh`
- Test: `tests/unit/teams/test-content.sh`
- Test: `tests/unit/agents/test-structure.sh`

- [ ] **Step 1: Remove the obsolete standalone team shell and old guard**

Run:

```bash
git rm -r ops/teams/regbase-ops-direct-invoke
git rm tests/unit/teams/test-regbase-ops-direct-invoke.sh
```

- [ ] **Step 2: Run the full verification suite**

Run:

```bash
bash tests/unit/teams/test-ops-direct-invoke-regbase.sh
bash tests/unit/skills/test-structure.sh
bash tests/unit/skills/test-content.sh
bash tests/unit/teams/test-structure.sh
bash tests/unit/teams/test-content.sh
bash tests/unit/agents/test-structure.sh
git diff --check
```

Expected:

- all tests PASS
- `git diff --check` exits cleanly

- [ ] **Step 3: Commit the cleanup and final integration**

Run:

```bash
git add \
  ops/teams/ops-direct-invoke/AGENTS.md \
  ops/teams/ops-direct-invoke/workflows/development-guide.md \
  ops/teams/ops-direct-invoke/workflows/task-prompts.md \
  ops/skills/ascendc-regbase-dev \
  tests/unit/teams/test-ops-direct-invoke-regbase.sh
git commit -m "refactor: replace standalone regbase team with inline branch"
```

## Self-Review

### Spec coverage

- shared `ascendc-regbase-dev` skill: covered by Task 2
- inline regbase branch in existing `ops-direct-invoke` files: covered by Tasks 3 and 4
- curated reference-operator catalog: covered by Task 2 Step 4
- obsolete standalone team removal: covered by Task 5
- future `ascendc-ops-dev-team` remains design-only: no implementation task added, intentionally

### Placeholder scan

- no `TODO` or `TBD`
- all file paths are exact
- all verification commands are explicit

### Consistency check

- skill name is consistently `ascendc-regbase-dev`
- final team guard is consistently `tests/unit/teams/test-ops-direct-invoke-regbase.sh`
- workflow integration always targets the existing `AGENTS.md`, `development-guide.md`, and `task-prompts.md`
