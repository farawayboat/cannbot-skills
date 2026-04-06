#!/usr/bin/env bash
# =============================================================================
# Test: Skill Structure
# =============================================================================
# Validates structure correctness for all skills.
# Rules tested:
# - S-STR-01: YAML Front Matter format (---wrapped)
# - S-STR-02: name field exists
# - S-STR-03: description field exists
# - S-STR-04: YAML skill dependencies exist (if present)
# - S-STR-05: All referenced files/links exist
# - S-STR-06: name length 1-64 characters
# - S-STR-07: name format ^[a-z0-9]+(-[a-z0-9]+)*$
# - S-STR-08: Naming prefix convention (cann-/ascendc-/etc.)
# - S-STR-09: Description length 1-1024 characters (warning)
# - S-STR-10: No Windows-style paths (warning)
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

# Get all skills dynamically
ALL_SKILLS=$(get_all_skills)
total_skills=$(echo "$ALL_SKILLS" | wc -l)

# ============================================
# Test 1: Skill Structure Validation
# ============================================
for skill in $ALL_SKILLS; do
    skill_file="$SKILLS_DIR/skills/$skill/SKILL.md"

    if [ ! -f "$skill_file" ]; then
        print_skip "$skill: SKILL.md not found"
        continue
    fi

    if validate_entity_structure "$skill_file" "skill" "S-STR" "$skill"; then
        ((structure_pass++)) || true
    else
        ((structure_fail++)) || true
    fi
done

# ============================================
# Test 2: Link Validity
# ============================================
for skill_path in "$SKILLS_DIR/skills"/*/SKILL.md; do
    if [ -f "$skill_path" ]; then
        if check_file_links "$skill_path" "skill"; then
            ((link_pass++)) || true
        else
            ((link_fail++)) || true
        fi
    fi
done

# ============================================
# Summary
# ============================================
echo -e "  Structure: ${GREEN}$structure_pass passed${NC}, ${RED}$structure_fail failed${NC} ($total_skills total)"
echo -e "  Links:     ${GREEN}$link_pass passed${NC}, ${RED}$link_fail failed${NC}"

if [ $((structure_fail + link_fail)) -gt 0 ]; then
    print_status_failed
    exit 1
else
    print_status_passed
    exit 0
fi
