#!/usr/bin/env bash
# =============================================================================
# Test: Skill Content
# =============================================================================
# Validates content quality for all skills.
# Rules tested:
# - S-CON-01: name matches directory name
# - S-CON-02: description contains domain keywords or trigger context
# - S-CON-03: naming follows prefix convention
# - S-CON-04: has at least one H2 heading
# - S-CON-05: content length >= 500 lines (warning)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Skill Content ==="
echo ""
echo "This test validates content quality for all skills."
echo "Run time: ~15 seconds (no CLI needed)"
echo ""

# Counters
total_skills=0
pass_count=0
fail_count=0

# Get all skills dynamically
ALL_SKILLS=$(get_all_skills)
total_skills=$(echo "$ALL_SKILLS" | wc -l)

echo "Found $total_skills skills"
echo ""

# ============================================
# Validate all skills content
# ============================================
print_section_header "Test: Skill Content (S-CON-01 to S-CON-05)"

for skill in $ALL_SKILLS; do
    skill_file="$SKILLS_DIR/skills/$skill/SKILL.md"

    if [ ! -f "$skill_file" ]; then
        print_skip "$skill: SKILL.md not found"
        continue
    fi

    if validate_entity_content "$skill_file" "skill" "S-CON" "$skill"; then
        ((pass_count++)) || true
    else
        ((fail_count++)) || true
    fi
done

echo ""

# ============================================
# Summary
# ============================================
echo "========================================"
echo -e " ${BOLD}Skill Content Test Summary${NC}"
echo "========================================"
echo ""
echo "  Total skills: $total_skills"
echo -e "  ${GREEN}Passed:${NC}       $pass_count"
echo -e "  ${RED}Failed:${NC}       $fail_count"
echo ""

if [ $fail_count -gt 0 ]; then
    print_status_failed
    echo ""
    echo "Please fix the failed content checks."
    exit 1
else
    print_status_passed
    exit 0
fi