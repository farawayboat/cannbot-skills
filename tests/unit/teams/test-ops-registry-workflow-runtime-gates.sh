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
ARCHITECT="$ROOT_DIR/plugins-official/ops-registry-invoke/agents/ascendc-ops-architect.md"
DEVELOPER="$ROOT_DIR/plugins-official/ops-registry-invoke/agents/ascendc-ops-developer.md"
TESTER="$ROOT_DIR/plugins-official/ops-registry-invoke/agents/ascendc-ops-tester.md"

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

print_section_header "Design review failure repair closure"
assert_file_contains "$PROMPTS" '方案评审修订模式' \
    "design prompt has an explicit review-repair mode"
assert_file_contains "$PROMPTS" '修复闭环账本' \
    "design prompt requires an issue closure ledger"
assert_file_contains "$PROMPTS" '全文搜索' \
    "design prompt requires stale contradictory wording search"
assert_file_contains "$ARCHITECT" '评审修订闭环' \
    "architect agent requires review repair closure"
assert_file_contains "$ARCHITECT" '重新计算 UB 预算' \
    "architect agent requires UB recalculation after repair"

print_section_header "Reduction denominator broadcast design preflight"
assert_file_contains "$PROMPTS" '归约/归一化广播预检' \
    "design prompt requires a reduction normalization broadcast preflight"
assert_file_contains "$PROMPTS" '不得把 LocalTensor 归约结果直接改名为 scalar' \
    "design prompt forbids undocumented LocalTensor-to-scalar transitions"
assert_file_contains "$ARCHITECT" 'LocalTensor 广播优先' \
    "architect agent prefers verified LocalTensor broadcast for row denominators"
assert_file_contains "$ARCHITECT" 'Broadcast / Brcb / BinaryRepeatParams' \
    "architect agent names supported broadcast API candidates"

print_section_header "DataCopyPad tail reduction-width preflight"
assert_file_contains "$PROMPTS" 'DataCopyPad tail 初始化宽度' \
    "design prompt requires DataCopyPad tail initialized-width proof"
assert_file_contains "$PROMPTS" 'ReduceSum count、Broadcast dstShape、Div/Mul count' \
    "design prompt ties reduction and elementwise widths to initialized tail width"
assert_file_contains "$PROMPTS" 'R=8193' \
    "design prompt requires a non-divisible large-R tail example"
assert_file_contains "$ARCHITECT" 'DataCopyPad tail 初始化宽度' \
    "architect agent reviews DataCopyPad tail initialized-width proof"
assert_file_contains "$ARCHITECT" '不得把 DataCopyPad 的 32B 对齐 padding 当作整块 chunk/tile 初始化' \
    "architect agent forbids treating 32B padding as full chunk initialization"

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

print_section_header "CP2 validator failure blocks cleanly"
assert_file_contains "$WORKFLOW" 'CP2 校验器失败闭环' \
    "workflow defines a CP2 validator-failure closure"
assert_file_contains "$WORKFLOW" '最多 2 轮 CP2 校验器修复' \
    "workflow bounds CP2 validator repair loops"
assert_file_contains "$WORKFLOW" '不得停在非 CP 交互提示' \
    "workflow forbids non-CP interactive stalls after CP2 validator failure"
assert_file_contains "$PROMPTS" 'CP2 校验器失败闭环' \
    "task prompts tell the main agent how to handle CP2 validator failure"
assert_file_contains "$ERRORS" 'CP2 校验器连续失败' \
    "error handling records CP2 validator repeated-failure blocking"

print_section_header "CP2 evidence boundary excludes real ST"
assert_file_contains "$WORKFLOW" 'CP2 只要求 `tests/st/results/st_dev_result\.json`' \
    "workflow states CP2 uses development blackbox evidence"
assert_file_contains "$WORKFLOW" '`tests/st/results/st_real_result\.json` 只作为 CP3' \
    "workflow keeps real blackbox result at CP3"
assert_file_contains "$ERRORS" '`st_real_result\.json` 只阻塞 CP3' \
    "error handling does not let real ST evidence block CP2"
assert_file_not_contains "$ERRORS" 'st_dev_result\.json.*st_real_result\.json.*阻塞 CP2/CP3' \
    "error handling does not combine dev and real blackbox results into one CP2/CP3 blocker"

print_section_header "Real ST environment bootstrap"
assert_file_contains "$PROMPTS" 'Real ST 环境自举' \
    "test execution prompt requires real ST environment bootstrap"
assert_file_contains "$PROMPTS" 'ASCEND_HOME_PATH.*ascend-toolkit/latest' \
    "test execution prompt requires normalizing parent CANN roots"
assert_file_contains "$PROMPTS" 'OP_API_INCLUDE_DIR.*build/autogen' \
    "test execution prompt wires generated op_api include directory"
assert_file_contains "$PROMPTS" 'OP_API_LIBRARY.*build/op_host/libcust_opapi\.so' \
    "test execution prompt wires generated op_api shared library"
assert_file_contains "$TESTER" 'Real ST 环境自举' \
    "tester agent requires real ST environment bootstrap"
assert_file_contains "$ERRORS" 'Real ST 环境自举' \
    "error handling documents real ST environment bootstrap before blocking"

print_section_header "Scope-safe current package install"
assert_file_contains "$PROMPTS" '禁止执行 `build/scripts/install\.sh --help`' \
    "test execution prompt forbids install.sh --help because it can emit external custom OPP paths"
assert_file_contains "$PROMPTS" '算子目录内隔离安装' \
    "test execution prompt requires operator-local isolated package install evidence"
assert_file_contains "$TESTER" '禁止执行 `build/scripts/install\.sh --help`' \
    "tester agent forbids install.sh --help during real ST bootstrap"
assert_file_contains "$ERRORS" '安装脚本 help/空参数污染' \
    "error handling classifies install script help/no-arg path leakage"

print_section_header "Iteration acceptance failures feed repair iterations"
assert_file_contains "$WORKFLOW" '迭代一验收失败.*进入迭代二修复输入' \
    "workflow routes iter1 acceptance failures into iter2 repair input"
assert_file_contains "$WORKFLOW" '迭代二验收失败.*进入迭代三修复输入' \
    "workflow routes iter2 acceptance failures into iter3 repair input"
assert_file_not_contains "$WORKFLOW" '禁止进入迭代二.*汇报用户决策' \
    "workflow no longer stops before iter2 on ordinary iter1 acceptance failure"
assert_file_not_contains "$WORKFLOW" '禁止进入迭代三.*汇报用户决策' \
    "workflow no longer stops before iter3 on ordinary iter2 acceptance failure"

print_section_header "External same-name implementation isolation"
assert_file_contains "$TEAM_AGENTS" '禁止外部同名实现搜索' \
    "team AGENTS forbids external same-name implementation search"
assert_file_contains "$WORKFLOW" '同名实现隔离是硬门禁' \
    "workflow treats same-name isolation as a hard gate"
assert_file_contains "$PROMPTS" 'scope_violation' \
    "task prompts require a scope_violation blocking issue"
assert_file_contains "$ARCHITECT" '同名隔离' \
    "architect agent has same-name isolation rules"
assert_file_contains "$DEVELOPER" '同名隔离' \
    "developer agent has same-name isolation rules"
assert_file_contains "$TESTER" '作用域安全' \
    "tester agent has scope safety rules"
assert_file_contains "$ERRORS" '同名污染立即阻断' \
    "error handling blocks same-name contamination"

print_section_header "Runtime debug log path hygiene"
assert_file_contains "$WORKFLOW" '运行时调试日志安全' \
    "workflow defines runtime debug log hygiene"
assert_file_contains "$WORKFLOW" 'ASCEND_SLOG_PRINT_TO_STDOUT=1' \
    "workflow forbids verbose slog stdout in same-name isolation runs"
assert_file_contains "$WORKFLOW" 'ASCEND_GLOBAL_LOG_LEVEL=0' \
    "workflow forbids global debug logging in same-name isolation runs"
assert_file_contains "$PROMPTS" '不得 grep 或搜索 `/home/developer/ascend`' \
    "task prompts forbid grepping system Ascend logs by operator identity"
assert_file_contains "$ERRORS" '运行时详细日志污染' \
    "error handling classifies verbose runtime log contamination"
assert_file_contains "$DEVELOPER" '运行时调试日志安全' \
    "developer agent has runtime debug log hygiene"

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
