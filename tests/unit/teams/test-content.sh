#!/usr/bin/env bash
# =============================================================================
# Test: Team Content
# =============================================================================
# Validates content quality for all teams.
# Rules tested:
# - T-CON-01: directory naming format ^[a-z0-9]+(-[a-z0-9]+)*$
# - T-CON-02: description contains trigger keywords
# - T-CON-03: has core principles section
# - T-CON-04: init.sh exists (info level, non-blocking)
# - T-CON-05: quickstart.md exists (info level, non-blocking)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

# Compact mode: suppress [PASS] lines, show only [WARN]/[FAIL]
TEST_QUIET=1

# Counters
pass_count=0
fail_count=0

# Get all teams dynamically
ALL_TEAMS=$(get_all_teams)
total_teams=$(echo "$ALL_TEAMS" | wc -l)

# ============================================
# Validate all teams content
# ============================================
for team in $ALL_TEAMS; do
    team_file="$SKILLS_DIR/teams/$team/AGENTS.md"

    if [ ! -f "$team_file" ]; then
        print_skip "$team: AGENTS.md not found"
        continue
    fi

    if validate_entity_content "$team_file" "team" "T-CON" "$team"; then
        ((pass_count++)) || true
    else
        ((fail_count++)) || true
    fi
done

# ============================================
# Summary
# ============================================
echo -e "  Passed: ${GREEN}$pass_count${NC}, Failed: ${RED}$fail_count${NC} ($total_teams total)"

if [ $fail_count -gt 0 ]; then
    print_status_failed
    exit 1
else
    print_status_passed
    exit 0
fi
