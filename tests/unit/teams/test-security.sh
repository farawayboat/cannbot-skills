#!/usr/bin/env bash
# =============================================================================
# Test: Team Security (T-SEC-01 to T-SEC-11)
# =============================================================================
# 验证 Team 文件的安全合规性
# error 级别: T-SEC-01 to T-SEC-03 (CI 阻断)
# warning 级别: T-SEC-04 to T-SEC-11 (CI 告警)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Team Security ==="
echo ""
echo "This test validates security compliance for all teams."
echo "Run time: ~10 seconds (no CLI needed)"
echo ""

# Counters
total_teams=0
error_count=0
warning_count=0
pass_count=0

ALL_TEAMS=$(get_all_teams)
total_teams=$(echo "$ALL_TEAMS" | wc -l)

echo "Found $total_teams teams"
echo ""

print_section_header "Test: Team Security (T-SEC-01 to T-SEC-11)"

for team in $ALL_TEAMS; do
    team_file="$SKILLS_DIR/teams/$team/AGENTS.md"

    if [ ! -f "$team_file" ]; then
        print_skip "$team: AGENTS.md not found"
        continue
    fi

    # 调用通用安全检查函数
    if validate_entity_security "$team_file" "team" "T-SEC" "$team"; then
        ((pass_count++)) || true
        # 读取 warning 计数（函数通过全局变量传递）
        ((warning_count += SECURITY_WARNING_COUNT)) || true
    else
        ((error_count++)) || true
        ((warning_count += SECURITY_WARNING_COUNT)) || true
    fi
done

echo ""
echo "========================================"
echo -e " ${BOLD}Team Security Test Summary${NC}"
echo "========================================"
echo ""
echo "  Total teams: $total_teams"
echo -e "  ${GREEN}Passed:${NC}       $pass_count"
echo -e "  ${RED}Errors:${NC}       $error_count"
echo -e "  ${YELLOW}Warnings:${NC}     $warning_count"
echo ""

if [ $error_count -gt 0 ]; then
    print_status_failed
    echo ""
    echo "Please fix the security issues before committing."
    exit 1
else
    print_status_passed
    exit 0
fi