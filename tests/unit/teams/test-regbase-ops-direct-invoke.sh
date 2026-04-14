#!/usr/bin/env bash
# =============================================================================
# Test: Regbase Ops Direct Invoke Team Guard
# =============================================================================
# Regression guard for the future team path:
#   ops/teams/regbase-ops-direct-invoke
#
# Verifies:
# - required team files exist
# - identity / scope strings point at the new regbase team path
# - legacy top-level old-branch path references are absent from the new team
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

TEAM_DIR="ops/teams/regbase-ops-direct-invoke"
TEAM_FILE="$TEAM_DIR/AGENTS.md"
REQUIRED_FILES=(
    "AGENTS.md"
    "init.sh"
    "quickstart.md"
    "workflows/development-guide.md"
    "workflows/task-prompts.md"
)

AGENT_CONTRACT_PATTERNS=(
    "# CANNBot"
    "description: Ascend C 算子开发工具 CANNBot，管理 regbase 算子直调的完整开发流程（环境→设计→开发→测试→验收）。"
    "Ascend C regbase 算子直调开发工具 CANNBot，接收用户算子开发需求，按阶段调度 Subagent，管理完整开发流程。"
    "在开始设计、实现、编译、调试前，先确认目标平台与 kernel_mode。"
    "ops/teams/regbase-ops-direct-invoke"
)

LEGACY_PATTERNS=(
    "ops/teams/ops-direct-invoke"
    "skills/teams/ops-direct-invoke"
    "teams/ops-direct-invoke"
)

pass_count=0
fail_count=0

check_file_exists() {
    local file="$1"
    local label="$2"

    if [ -f "$file" ]; then
        print_pass "$label"
        ((pass_count++)) || true
    else
        print_fail "$label"
        echo "  File not found: $file"
        ((fail_count++)) || true
    fi
}

check_file_contains() {
    local file="$1"
    local pattern="$2"
    local label="$3"

    if grep -Fq "$pattern" "$file"; then
        print_pass "$label"
        ((pass_count++)) || true
    else
        print_fail "$label"
        echo "  Missing pattern: $pattern"
        echo "  File: $file"
        ((fail_count++)) || true
    fi
}

check_file_not_contains() {
    local file="$1"
    local pattern="$2"
    local label="$3"

    if grep -Fq "$pattern" "$file"; then
        print_fail "$label"
        echo "  Unexpected pattern: $pattern"
        echo "  File: $file"
        ((fail_count++)) || true
    else
        print_pass "$label"
        ((pass_count++)) || true
    fi
}

scan_forbidden_legacy_paths() {
    local root="$1"
    local found=0

    while IFS= read -r file; do
        for pattern in "${LEGACY_PATTERNS[@]}"; do
            if grep -Fq "$pattern" "$file"; then
                print_fail "$file excludes '$pattern'"
                echo "  Unexpected pattern: $pattern"
                echo "  File: $file"
                ((fail_count++)) || true
                found=1
            fi
        done
    done < <(find "$root" -type f \( -name '*.md' -o -name '*.sh' \) | sort)

    if [ "$found" -eq 0 ]; then
        print_pass "legacy path scan clean"
        ((pass_count++)) || true
    fi
}

echo "=== Test: Regbase Ops Direct Invoke Team Guard ==="
echo ""
echo "Target team path: $TEAM_DIR"
echo ""

print_section_header "Required Files"

if [ -d "$TEAM_DIR" ]; then
    for relative_file in "${REQUIRED_FILES[@]}"; do
        check_file_exists "$TEAM_DIR/$relative_file" "$relative_file exists"
    done

    scan_forbidden_legacy_paths "$TEAM_DIR"
else
    print_fail "team directory exists"
    echo "  Directory not found: $TEAM_DIR"
    ((fail_count++)) || true
fi

echo ""

if [ -f "$TEAM_FILE" ]; then
    print_section_header "Identity / Scope Strings"
    for pattern in "${AGENT_CONTRACT_PATTERNS[@]}"; do
        check_file_contains "$TEAM_FILE" "$pattern" "AGENTS.md contract contains '$pattern'"
    done
fi

echo ""
echo "========================================"
echo -e " ${BOLD}Regbase Ops Direct Invoke Team Guard${NC}"
echo "========================================"
echo ""
echo "  Team path: $TEAM_DIR"
echo "  Passed:    $pass_count"
echo "  Failed:    $fail_count"
echo ""

if [ "$fail_count" -gt 0 ]; then
    print_status_failed
    exit 1
fi

print_status_passed
exit 0
