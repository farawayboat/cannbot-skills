#!/usr/bin/env bash
# =============================================================================
# Test: Skill Security (S-SEC-01 to S-SEC-11)
# =============================================================================
# 验证 Skill 文件的安全合规性
# error 级别: S-SEC-01 to S-SEC-03 (CI 阻断)
# warning 级别: S-SEC-04 to S-SEC-11 (CI 告警)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Skill Security ==="
echo ""
echo "This test validates security compliance for all skills."
echo "Run time: ~15 seconds (no CLI needed)"
echo ""

# Counters
total_skills=0
error_count=0
warning_count=0
pass_count=0

ALL_SKILLS=$(get_all_skills)
total_skills=$(echo "$ALL_SKILLS" | wc -l)

echo "Found $total_skills skills"
echo ""

print_section_header "Test: Skill Security (S-SEC-01 to S-SEC-11)"

for skill in $ALL_SKILLS; do
    skill_file="$SKILLS_DIR/skills/$skill/SKILL.md"

    if [ ! -f "$skill_file" ]; then
        print_skip "$skill: SKILL.md not found"
        continue
    fi

    # 调用通用安全检查函数
    if validate_entity_security "$skill_file" "skill" "S-SEC" "$skill"; then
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
echo -e " ${BOLD}Skill Security Test Summary${NC}"
echo "========================================"
echo ""
echo "  Total skills: $total_skills"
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