#!/usr/bin/env bash
# =============================================================================
# Test: Team Structure
# =============================================================================
# Validates structure correctness for all teams.
# Rules tested:
# - T-STR-01: YAML Front Matter format (---wrapped)
# - T-STR-02: description field exists
# - T-STR-03: mode field exists and is "primary"
# - T-STR-04: skills field exists
# - T-STR-05: All skill dependencies exist
# - T-STR-07: description length 1-1024 characters
# - T-STR-08: references quality check (warning)
# - T-STR-09: No Windows-style paths (warning)
# - T-STR-10: All agent dependencies exist (if agents field present)
# - T-STR-11: No circular dependencies in dependency graph
# Note: T-STR-06 is N/A for teams (no name field, only skill/agent have STR-06)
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
cycle_pass=0
cycle_fail=0

# Get all teams dynamically
ALL_TEAMS=$(get_all_teams)
total_teams=$(echo "$ALL_TEAMS" | wc -l)

# ============================================
# Test 1: Team Structure Validation
# ============================================
for team in $ALL_TEAMS; do
    team_file="$SKILLS_DIR/teams/$team/AGENTS.md"

    if [ ! -f "$team_file" ]; then
        print_skip "$team: AGENTS.md not found"
        continue
    fi

    if validate_entity_structure "$team_file" "team" "T-STR" "$team"; then
        ((structure_pass++)) || true
    else
        ((structure_fail++)) || true
    fi
done

# ============================================
# Test 2: Link Validity
# ============================================
for team_path in "$SKILLS_DIR/teams"/*/AGENTS.md; do
    if [ -f "$team_path" ]; then
        if check_file_links "$team_path" "team"; then
            ((link_pass++)) || true
        else
            ((link_fail++)) || true
        fi
    fi
done

# ============================================
# Test 3: Circular Dependency Detection
# ============================================
if validate_all_dependency_cycles; then
    ((cycle_pass++)) || true
else
    ((cycle_fail++)) || true
fi

# ============================================
# Summary
# ============================================
echo -e "  Structure: ${GREEN}$structure_pass passed${NC}, ${RED}$structure_fail failed${NC}"
echo -e "  Links:     ${GREEN}$link_pass passed${NC}, ${RED}$link_fail failed${NC}"
echo -e "  Cycles:    ${GREEN}$cycle_pass passed${NC}, ${RED}$cycle_fail failed${NC}"

if [ $((structure_fail + link_fail + cycle_fail)) -gt 0 ]; then
    print_status_failed
    exit 1
else
    print_status_passed
    exit 0
fi
