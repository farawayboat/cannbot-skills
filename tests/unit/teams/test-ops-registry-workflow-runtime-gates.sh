#!/usr/bin/env bash
# =============================================================================
# Test: ops-registry-invoke runtime gates
# =============================================================================
# Guards the workflow against two real E2E failure modes:
# - generic implementation/TDD flow creates tests before CP1 approval
# - a main-agent fallback self-authors subagent/skill provenance when the
#   required runtime capability is unavailable
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

ROOT_DIR="$(cd "$SCRIPT_DIR/../../.." && pwd)"
WORKFLOW="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/SKILL.md"
PROMPTS="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/resources/task-prompts.md"
ERRORS="$ROOT_DIR/plugins-official/ops-registry-invoke/workflow/resources/error-handling.md"
TEAM_AGENTS="$ROOT_DIR/plugins-official/ops-registry-invoke/AGENTS.md"

echo "=== Test: ops-registry-invoke runtime gates ==="
echo ""

fail_count=0

assert_file_contains() {
    local file="$1"
    local pattern="$2"
    local name="$3"

    if rg -q "$pattern" "$file"; then
        print_pass "$name"
    else
        print_fail "$name"
        echo "    Missing pattern: $pattern"
        echo "    File: $file"
        ((fail_count++)) || true
    fi
}

assert_file_not_contains() {
    local file="$1"
    local pattern="$2"
    local name="$3"

    if rg -q "$pattern" "$file"; then
        print_fail "$name"
        echo "    Forbidden pattern: $pattern"
        echo "    File: $file"
        ((fail_count++)) || true
    else
        print_pass "$name"
    fi
}

print_section_header "CP gate precedence over generic TDD"
assert_file_contains "$TEAM_AGENTS" '若通用 TDD 或实现流程与 CP1/CP2/CP3 门禁冲突' \
    "team AGENTS declares workflow gate precedence"
assert_file_contains "$WORKFLOW" '通用 TDD/实现技能不得覆盖本 workflow 阶段门禁' \
    "workflow declares TDD cannot override CP gates"
assert_file_contains "$WORKFLOW" 'CP1 通过前禁止创建 `operators/\{operator_name\}/tests/`' \
    "workflow forbids pre-CP1 test artifacts"

print_section_header "CP-only interactive stops"
assert_file_not_contains "$WORKFLOW" '阶段内用户确认' \
    "workflow does not ask for non-CP stage-internal approval"
assert_file_not_contains "$WORKFLOW" '需求分析已完成，是否批准进入方案设计阶段' \
    "workflow does not stop after 1.2 requirements analysis"
assert_file_contains "$WORKFLOW" '1\.2 完成后主 Agent 自动进入 1\.3 方案设计' \
    "workflow tells the main agent to continue from requirements into design"

print_section_header "Unavailable subagent/skill capability blocks provenance"
assert_file_contains "$PROMPTS" '无法调用 `ascendc-ops-tester` 或 `ascendc-st-design` 时' \
    "blackbox prompt blocks when tester/ST skill unavailable"
assert_file_contains "$PROMPTS" '不得在主会话自行生成 `invoked_by=ascendc-ops-tester` 的 provenance' \
    "blackbox prompt forbids self-authored tester provenance"
assert_file_contains "$PROMPTS" '无法调用 `ascendc-whitebox-design` 时' \
    "whitebox prompt blocks when whitebox skill unavailable"
assert_file_contains "$ERRORS" '运行时能力缺失' \
    "error handling classifies runtime capability gaps"
assert_file_contains "$ERRORS" '禁止通过手写 provenance、手写 evidence_index 或 Markdown 报告数字绕过' \
    "error handling forbids evidence bypass"

print_section_header "Validator command is wired into CP gates"
assert_file_contains "$WORKFLOW" 'validate-workflow-state\.py --stage cp2' \
    "workflow requires validator command before CP2"
assert_file_contains "$WORKFLOW" 'validate-workflow-state\.py --stage cp3' \
    "workflow requires validator command before CP3"
assert_file_contains "$PROMPTS" 'validate-workflow-state\.py --stage cp3' \
    "merge prompt requires validator before CP3"

print_section_header "Blackbox semantic coverage is a CP2 gate"
assert_file_contains "$WORKFLOW" '黑盒语义覆盖' \
    "workflow names blackbox semantic coverage as a CP2 requirement"
assert_file_contains "$PROMPTS" 'L0 至少 5 条、L1 至少 20 条、L2 至少 4 条' \
    "blackbox prompt declares minimum semantic coverage floors"
assert_file_contains "$PROMPTS" 'nan/inf' \
    "blackbox prompt requires special float values"
assert_file_contains "$WORKFLOW" 'max-rank' \
    "workflow requires max-rank boundary coverage"
assert_file_contains "$PROMPTS" 'max-rank' \
    "blackbox prompt requires max-rank boundary coverage"
assert_file_contains "$WORKFLOW" '可执行 case_id 证据' \
    "workflow requires executable blackbox case-id evidence"
assert_file_contains "$PROMPTS" '可执行 case_id 证据' \
    "blackbox prompt requires executable case-id evidence"
assert_file_contains "$ERRORS" '可执行 case_id 证据' \
    "error handling rejects metadata-only blackbox results"

echo ""
echo "========================================"
echo -e " ${BOLD}ops-registry runtime gate summary${NC}"
echo "========================================"
echo ""
echo -e "  ${RED}Failed:${NC} $fail_count"
echo ""

if [ "$fail_count" -gt 0 ]; then
    print_status_failed
    exit 1
fi

print_status_passed
