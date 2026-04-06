#!/usr/bin/env bash
# =============================================================================
# Test: Agent Security (A-SEC-01 to A-SEC-11)
# =============================================================================
# 验证 Agent 文件的安全合规性
# error 级别: A-SEC-01 to A-SEC-03 (CI 阻断)
# warning 级别: A-SEC-04 to A-SEC-11 (CI 告警)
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

ALL_AGENTS=$(get_all_agents)
total_agents=$(echo "$ALL_AGENTS" | wc -l)

for agent in $ALL_AGENTS; do
    agent_file="$SKILLS_DIR/agents/$agent/AGENT.md"

    if [ ! -f "$agent_file" ]; then
        print_skip "$agent: AGENT.md not found"
        continue
    fi

    if validate_entity_security "$agent_file" "agent" "A-SEC" "$agent"; then
        ((pass_count++)) || true
        ((warning_count += SECURITY_WARNING_COUNT)) || true
    else
        ((error_count++)) || true
        ((warning_count += SECURITY_WARNING_COUNT)) || true
    fi
done

echo -e "  Passed:   ${GREEN}$pass_count${NC}"
echo -e "  Errors:   ${RED}$error_count${NC}"
echo -e "  Warnings: ${YELLOW}$warning_count${NC} ($total_agents total)"

if [ $error_count -gt 0 ]; then
    print_status_failed
    exit 1
else
    print_status_passed
    exit 0
fi
