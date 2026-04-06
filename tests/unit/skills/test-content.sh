#!/usr/bin/env bash
# =============================================================================
# Test: Skill Content
# =============================================================================
# Validates content quality for all skills.
# Rules tested:
# - S-CON-01: name matches directory name
# - S-CON-02: description contains domain keywords or trigger context
# - S-CON-04: has workflow section (## 工作流程 or ## Workflow)
# - S-CON-05: content length >= 500 lines (warning)
# - S-CON-06: Skill belongs to defined category (knowledge/template/debug/test/tool)
# - S-CON-07: Has references section or references/ directory (warning)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

# Compact mode: suppress [PASS] lines, show only [WARN]/[FAIL]
TEST_QUIET=1

# Counters
pass_count=0
fail_count=0

# Get all skills dynamically
ALL_SKILLS=$(get_all_skills)
total_skills=$(echo "$ALL_SKILLS" | wc -l)

# ============================================
# Validate all skills content
# ============================================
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

# ============================================
# Summary
# ============================================
echo -e "  Passed: ${GREEN}$pass_count${NC}, Failed: ${RED}$fail_count${NC} ($total_skills total)"

if [ $fail_count -gt 0 ]; then
    print_status_failed
    exit 1
else
    print_status_passed
    exit 0
fi
