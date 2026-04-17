#!/usr/bin/env bash
# =============================================================================
# Test: Skill Content
# =============================================================================
# Validates content quality for all skills.
# Rules tested:
# - S-CON-01: name matches directory name
# - S-CON-02: description contains trigger keywords
# - S-CON-03: description contains trigger conditions (REQUIRED: when to use)
# - S-CON-04: naming follows prefix convention
# - S-CON-05: instructions are specific and actionable
# - S-CON-06: error handling / troubleshooting section exists
# - S-CON-07: usage examples provided
# - S-CON-08: progressive disclosure (long SKILL.md links to references/)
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
print_section_header "Test: Skill Content (S-CON-01 to S-CON-04)"

for skill in $ALL_SKILLS; do
    skill_file=$(find_skill_file "$skill")
    
    if [ ! -f "$skill_file" ]; then
        print_skip "$skill: SKILL.md not found"
        continue
    fi
    
    if validate_skill_content "$skill_file"; then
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