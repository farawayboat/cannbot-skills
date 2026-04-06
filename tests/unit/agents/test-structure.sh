#!/usr/bin/env bash
# =============================================================================
# Test: Agent Structure
# =============================================================================
# Validates structure correctness for all agents.
# Rules tested:
# - A-STR-01: YAML Front Matter format
# - A-STR-02: name/description/mode fields exist
# - A-STR-03: mode is primary or subagent
# - A-STR-04: YAML skill dependencies exist
# - A-STR-05: All referenced files/links exist
# - A-STR-06: name length 1-64 characters
# - A-STR-07: name format ^[a-z0-9]+(-[a-z0-9]+)*$
# - A-STR-08: description length 1-1024 characters
# - A-STR-09: No Windows-style paths (warning)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

# Compact mode: suppress [PASS] lines, show only [WARN]/[FAIL]
TEST_QUIET=1

# Counters
structure_pass=0
structure_fail=0
link_pass=0
link_fail=0

# Get all agents dynamically
ALL_AGENTS=$(get_all_agents)
total_agents=$(echo "$ALL_AGENTS" | wc -l)

# ============================================
# Test 1: Agent Structure Validation
# ============================================
for agent in $ALL_AGENTS; do
    agent_file="$SKILLS_DIR/agents/$agent/AGENT.md"

    if [ ! -f "$agent_file" ]; then
        print_skip "$agent: AGENT.md not found"
        continue
    fi

    if validate_entity_structure "$agent_file" "agent" "A-STR" "$agent"; then
        ((structure_pass++)) || true
    else
        ((structure_fail++)) || true
    fi
done

# ============================================
# Test 2: Link Validity
# ============================================
for agent_path in "$SKILLS_DIR/agents"/*/AGENT.md; do
    if [ -f "$agent_path" ]; then
        if check_file_links "$agent_path" "agent"; then
            ((link_pass++)) || true
        else
            ((link_fail++)) || true
        fi
    fi
done

# ============================================
# Summary
# ============================================
echo -e "  Structure: ${GREEN}$structure_pass passed${NC}, ${RED}$structure_fail failed${NC} ($total_agents total)"
echo -e "  Links:     ${GREEN}$link_pass passed${NC}, ${RED}$link_fail failed${NC}"

if [ $((structure_fail + link_fail)) -gt 0 ]; then
    print_status_failed
    exit 1
else
    print_status_passed
    exit 0
fi
