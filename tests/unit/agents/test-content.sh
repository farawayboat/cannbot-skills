#!/usr/bin/env bash
# =============================================================================
# Test: Agent Content
# =============================================================================
# Validates content quality for all agents.
# Rules tested:
# - A-CON-01: name matches directory name
# - A-CON-02: description contains trigger keywords
# - A-CON-04: has core responsibilities section
# - A-CON-05: content length warning (recommended < 500 lines)
# - A-CON-06: Has responsibility boundary (### 负责 / ### 不负责)
# - A-CON-07: Agent belongs to defined category (architect/developer/tester/reviewer)
# - A-CON-08: Declared skill dependencies are referenced in document (warning)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

# Compact mode: suppress [PASS] lines, show only [WARN]/[FAIL]
TEST_QUIET=1

# Counters
pass_count=0
fail_count=0

# Get all agents dynamically
ALL_AGENTS=$(get_all_agents)
total_agents=$(echo "$ALL_AGENTS" | wc -l)

# ============================================
# Validate all agents content
# ============================================
for agent in $ALL_AGENTS; do
    agent_file="$SKILLS_DIR/agents/$agent/AGENT.md"

    if [ ! -f "$agent_file" ]; then
        print_skip "$agent: AGENT.md not found"
        continue
    fi

    if validate_entity_content "$agent_file" "agent" "A-CON" "$agent"; then
        ((pass_count++)) || true
    else
        ((fail_count++)) || true
    fi
done

# ============================================
# Summary
# ============================================
echo -e "  Passed: ${GREEN}$pass_count${NC}, Failed: ${RED}$fail_count${NC} ($total_agents total)"

if [ $fail_count -gt 0 ]; then
    print_status_failed
    exit 1
else
    print_status_passed
    exit 0
fi
