#!/usr/bin/env bash
# =============================================================================
# Test: Agent Structure
# =============================================================================
# Validates structure correctness for all agents.
# Rules tested:
# - A-STR-01: YAML Front Matter format
# - A-STR-02: name/description/mode fields exist
# - A-STR-03: mode is 'primary' or 'subagent'
# - A-STR-04: All links point to existing files
# - A-STR-05: All skill dependencies exist
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Agent Structure ==="
echo ""
echo "This test validates structure for all agents."
echo "Run time: ~15 seconds (no CLI needed)"
echo ""

# Counters
total_agents=0
pass_count=0
fail_count=0

# Get all agents dynamically
ALL_AGENTS=$(get_all_agents)
total_agents=$(echo "$ALL_AGENTS" | wc -l)

echo "Found $total_agents agents"
echo ""

# ============================================
# Test 1: Agent Structure Validation
# ============================================
print_section_header "Test: Agent Structure (A-STR-01 to A-STR-05)"

for agent in $ALL_AGENTS; do
    agent_file="$SKILLS_DIR/agents/$agent/AGENT.md"
    
    if [ ! -f "$agent_file" ]; then
        print_skip "$agent: AGENT.md not found"
        continue
    fi
    
    if validate_agent_structure "$agent_file"; then
        ((pass_count++)) || true
    else
        ((fail_count++)) || true
    fi
done

echo ""

# ============================================
# Test 2: Link Validity
# ============================================
print_section_header "Test: Link Validity (A-STR-04)"

for agent_path in "$SKILLS_DIR/agents"/*/AGENT.md; do
    if [ -f "$agent_path" ]; then
        if check_file_links "$agent_path" "agent"; then
            ((pass_count++)) || true
        else
            ((fail_count++)) || true
        fi
    fi
done

echo ""

# ============================================
# Summary
# ============================================
echo "========================================"
echo -e " ${BOLD}Agent Structure Test Summary${NC}"
echo "========================================"
echo ""
echo "  Total agents: $total_agents"
echo -e "  ${GREEN}Passed:${NC}       $pass_count"
echo -e "  ${RED}Failed:${NC}       $fail_count"
echo ""

if [ $fail_count -gt 0 ]; then
    print_status_failed
    echo ""
    echo "Please fix the failed structure checks."
    exit 1
else
    print_status_passed
    exit 0
fi