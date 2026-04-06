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

# Compact mode: suppress [PASS] lines, show only [WARN]/[FAIL]
TEST_QUIET=1

# Counters
error_count=0
warning_count=0
pass_count=0

ALL_SKILLS=$(get_all_skills)
total_skills=$(echo "$ALL_SKILLS" | wc -l)

for skill in $ALL_SKILLS; do
    skill_file="$SKILLS_DIR/skills/$skill/SKILL.md"

    if [ ! -f "$skill_file" ]; then
        print_skip "$skill: SKILL.md not found"
        continue
    fi

    if validate_entity_security "$skill_file" "skill" "S-SEC" "$skill"; then
        ((pass_count++)) || true
        ((warning_count += SECURITY_WARNING_COUNT)) || true
    else
        ((error_count++)) || true
        ((warning_count += SECURITY_WARNING_COUNT)) || true
    fi
done

echo -e "  Passed:  ${GREEN}$pass_count${NC}"
echo -e "  Errors:  ${RED}$error_count${NC}"
echo -e "  Warnings: ${YELLOW}$warning_count${NC} ($total_skills total)"

if [ $error_count -gt 0 ]; then
    print_status_failed
    exit 1
else
    print_status_passed
    exit 0
fi
