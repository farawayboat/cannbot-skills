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

# Compact mode: suppress [PASS] lines, show only [WARN]/[FAIL]
TEST_QUIET=1

# Counters
error_count=0
warning_count=0
pass_count=0

ALL_TEAMS=$(get_all_teams)
total_teams=$(echo "$ALL_TEAMS" | wc -l)

for team in $ALL_TEAMS; do
    team_file="$SKILLS_DIR/teams/$team/AGENTS.md"

    if [ ! -f "$team_file" ]; then
        print_skip "$team: AGENTS.md not found"
        continue
    fi

    if validate_entity_security "$team_file" "team" "T-SEC" "$team"; then
        ((pass_count++)) || true
        ((warning_count += SECURITY_WARNING_COUNT)) || true
    else
        ((error_count++)) || true
        ((warning_count += SECURITY_WARNING_COUNT)) || true
    fi
done

echo -e "  Passed:   ${GREEN}$pass_count${NC}"
echo -e "  Errors:   ${RED}$error_count${NC}"
echo -e "  Warnings: ${YELLOW}$warning_count${NC} ($total_teams total)"

if [ $error_count -gt 0 ]; then
    print_status_failed
    exit 1
else
    print_status_passed
    exit 0
fi
