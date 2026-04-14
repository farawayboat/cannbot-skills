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
DEV_GUIDE_FILE="$TEAM_DIR/workflows/development-guide.md"
TASK_PROMPTS_FILE="$TEAM_DIR/workflows/task-prompts.md"
REQUIRED_FILES=(
    "AGENTS.md"
    "init.sh"
    "quickstart.md"
    "workflows/development-guide.md"
    "workflows/task-prompts.md"
    "workflows/references/review/fusion-review-checklist.md"
    "workflows/templates/fusion-design-template.md"
    "workflows/references/reference-ops/case-notes/README.md"
)

AGENTS_CONTRACT_LINES=(
    "mode: primary"
    "# Regbase Ops Direct Invoke"
    "## 核心原则"
    "### 身份"
    "### 职责"
    "- 默认平台为 \`ascend950 / regbase\`"
    "- 保留 \`ascend910b / membase\`"
    "- 支持参考算子驱动的融合开发"
    "- 普通直调算子：读取 \`workflows/development-guide.md\`"
    "- 参考算子融合：先读取 \`workflows/references/reference-ops/\`"
    "- 审查规则：读取 \`workflows/references/review/review-checklist.md\`"
    "- 融合附加审查：读取 \`workflows/references/review/fusion-review-checklist.md\`"
)

DEV_GUIDE_CONTRACT_LINES=(
    "1. 任务分类"
    "2. 平台与 kernel_mode 确认"
    "3. team-owned knowledge 加载"
    "4. 若存在参考算子，执行参考实现抽取与融合边界分析"
    "5. 调用共享 architect / developer / reviewer"
    "6. 结论与知识回流"
    "- 输出仍是 direct-invoke 单工程"
    "- 不回退到完整算子包"
    "- 不默认支持 DAG 路径"
    "- 不引用旧 \`teams/\`、\`agents/\`、\`scripts/\` 顶层路径"
)

TASK_PROMPTS_CONTRACT_LINES=(
    "## Step 2：设计"
    "- 先读 \`references/knowledge/\`"
    "- 若任务带参考算子，再读 \`references/reference-ops/\`"
    "- 输出中必须记录平台、kernel_mode、融合边界"
    "## Step 3：开发"
    "- 保持 regbase-first"
    "- 若是融合任务，先确认哪些部分复用、哪些部分重写"
    "- 输出仍落在 \`ops/{operator_name}/\`"
    "## Step 4：审查"
    "- 基础审查读 \`review-checklist.md\`"
    "- 融合任务额外读 \`fusion-review-checklist.md\`"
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

check_exact_line() {
    local file="$1"
    local line="$2"
    local label="$3"

    if grep -Fxq -- "$line" "$file"; then
        print_pass "$label"
        ((pass_count++)) || true
    else
        print_fail "$label"
        echo "  Missing exact line: $line"
        echo "  File: $file"
        ((fail_count++)) || true
    fi
}

scan_forbidden_legacy_paths() {
    local root="$1"
    local found=0

    while IFS= read -r file; do
        for pattern in "${LEGACY_PATTERNS[@]}"; do
            if grep -IFq "$pattern" "$file"; then
                print_fail "$file excludes '$pattern'"
                echo "  Unexpected pattern: $pattern"
                echo "  File: $file"
                ((fail_count++)) || true
                found=1
            fi
        done
    done < <(find "$root" -type f | sort)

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
    for line in "${AGENTS_CONTRACT_LINES[@]}"; do
        check_exact_line "$TEAM_FILE" "$line" "AGENTS.md exact line '$line'"
    done
fi

echo ""

if [ -f "$DEV_GUIDE_FILE" ]; then
    print_section_header "Development Guide Contract"
    for line in "${DEV_GUIDE_CONTRACT_LINES[@]}"; do
        check_exact_line "$DEV_GUIDE_FILE" "$line" "development-guide.md exact line '$line'"
    done
fi

echo ""

if [ -f "$TASK_PROMPTS_FILE" ]; then
    print_section_header "Task Prompts Contract"
    for line in "${TASK_PROMPTS_CONTRACT_LINES[@]}"; do
        check_exact_line "$TASK_PROMPTS_FILE" "$line" "task-prompts.md exact line '$line'"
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
