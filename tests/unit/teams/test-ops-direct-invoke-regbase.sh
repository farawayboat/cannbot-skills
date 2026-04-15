#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../../.." && pwd)"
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

require_exact_line() {
    local path="$1"
    local line="$2"
    local label="$3"
    if grep -Fxq -- "$line" "$path"; then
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
require_file "$SKILL_DIR/references/index.md" "global regbase index exists"
require_file "$SKILL_DIR/references/knowledge/index.md" "knowledge index exists"
require_file "$SKILL_DIR/references/knowledge/api/index.md" "api index exists"
require_file "$SKILL_DIR/references/knowledge/patterns/index.md" "patterns index exists"
require_file "$SKILL_DIR/references/knowledge/pitfalls/index.md" "pitfalls index exists"
require_file "$SKILL_DIR/references/knowledge/dev-experience/index.md" "dev-experience index exists"
require_file "$SKILL_DIR/references/knowledge/dev-experience/process_memory_cards.md" "process_memory_cards exists"
require_file "$SKILL_DIR/references/knowledge/dev-experience/requirements_analysis_patterns.md" "requirements_analysis_patterns exists"
require_file "$SKILL_DIR/references/knowledge/dev-experience/regbase_programming_notes.md" "regbase_programming_notes exists"
require_file "$SKILL_DIR/references/knowledge/dev-experience/regbase_build_notes.md" "regbase_build_notes exists"
require_file "$SKILL_DIR/references/knowledge/dev-experience/complexity_and_route_selection.md" "complexity_and_route_selection exists"
require_file "$SKILL_DIR/references/knowledge/dev-experience/working_vs_failed_950_cases.md" "working_vs_failed_950_cases exists"
require_file "$SKILL_DIR/references/knowledge/dev-experience/regbase_performance_practices.md" "regbase_performance_practices exists"
require_file "$SKILL_DIR/references/knowledge/dev-experience/tiling_review_notes.md" "tiling_review_notes exists"
require_file "$SKILL_DIR/references/knowledge/dev-experience/small_channel_transpose_notes.md" "small_channel_transpose_notes exists"
require_file "$SKILL_DIR/references/knowledge/api/regbase_api_reference.md" "regbase_api_reference exists"
require_file "$SKILL_DIR/references/knowledge/api/regbase_api_sync.md" "regbase_api_sync exists"
require_file "$SKILL_DIR/references/knowledge/api/regbase_api_whitelist.md" "regbase_api_whitelist exists"
require_file "$SKILL_DIR/references/knowledge/patterns/regbase_operator_patterns.md" "regbase_operator_patterns exists"
require_file "$SKILL_DIR/references/knowledge/pitfalls/precision_guide.md" "precision_guide exists"
require_file "$SKILL_DIR/references/reference-ops/open_source_operator_table.md" "open source operator table exists"
require_file "$SKILL_DIR/references/templates/regbase-fusion-design-template.md" "regbase fusion template exists"
reject_path "$SKILL_DIR/references/reference-ops/index.md" "reference-ops index removed"
reject_path "$SKILL_DIR/references/reference-ops/catalog.md" "reference-ops catalog removed"
reject_path "$SKILL_DIR/references/reference-ops/fusion-selection.md" "fusion-selection removed"
reject_path "$SKILL_DIR/references/reference-ops/case-notes" "reference-ops case-notes removed"
reject_path "$SKILL_DIR/references/review" "review subtree removed"
reject_path "$SKILL_DIR/references/knowledge/dev-experience/dev_workflow_playbook.md" "old dev_workflow_playbook removed"
reject_path "$SKILL_DIR/references/knowledge/dev-experience/design_to_impl_playbook.md" "old design_to_impl_playbook removed"
reject_path "$SKILL_DIR/references/knowledge/dev-experience/precision_debug_playbook.md" "old precision_debug_playbook removed"
reject_path "$SKILL_DIR/references/knowledge/dev-experience/fusion_task_playbook.md" "old fusion_task_playbook removed"
reject_path "$SKILL_DIR/references/knowledge/dev-experience/review_and_fix_playbook.md" "old review_and_fix_playbook removed"

if [ -f "$SKILL_DIR/references/reference-ops/open_source_operator_table.md" ]; then
    require_pattern "$SKILL_DIR/references/reference-ops/open_source_operator_table.md" "| Operator | Basic Type | Code Path |" "operator table exposes code path column"
fi

print_section_header "Team Wiring"
require_file "$TEAM_FILE" "AGENTS.md exists"
require_file "$DEV_GUIDE" "development-guide.md exists"
require_file "$TASK_PROMPTS" "task-prompts.md exists"

if [ -f "$TEAM_FILE" ]; then
    require_exact_line "$TEAM_FILE" "- 用户明确指定 \`ascend950 / regbase\` 时，进入 \`regbase\` 分支。" "AGENTS routes ascend950 / regbase into regbase branch"
    require_exact_line "$TEAM_FILE" "- 进入 \`regbase\` 分支后，MasterAgent 在 Step 2 / Step 3 / Step 4 前先加载 \`/ascendc-regbase-dev\` skill。" "AGENTS loads the shared regbase skill before Step 2 / Step 3 / Step 4"
    require_exact_line "$TEAM_FILE" "- 只有进入 \`regbase\` 分支的任务才应用上述额外逻辑。" "AGENTS scopes extra wiring to regbase tasks only"
fi

if [ -f "$DEV_GUIDE" ]; then
    require_exact_line "$DEV_GUIDE" "## 0. 平台分流与 Regbase 分支" "development-guide has regbase branch section"
    require_pattern "$DEV_GUIDE" "/ascendc-regbase-dev" "development-guide references the shared regbase skill"
    require_exact_line "$DEV_GUIDE" "- 只有 \`regbase\` 任务需要满足上述额外要求" "development-guide scopes extra requirements to regbase tasks only"
fi

if [ -f "$TASK_PROMPTS" ]; then
    require_pattern "$TASK_PROMPTS" "/ascendc-regbase-dev/references/knowledge/" "task-prompts load regbase knowledge"
    require_pattern "$TASK_PROMPTS" "/ascendc-regbase-dev/references/reference-ops/open_source_operator_table.md" "task-prompts load regbase operator table"
fi

print_section_header "Obsolete Shell Removed"
reject_path "$ROOT_DIR/ops/teams/regbase-ops-direct-invoke" "standalone regbase team shell removed"
reject_path "$ROOT_DIR/tests/unit/teams/test-regbase-ops-direct-invoke.sh" "old standalone team test removed"

echo ""
if [ "$FAILED" -ne 0 ]; then
    print_status_failed
    exit 1
fi
print_status_passed
