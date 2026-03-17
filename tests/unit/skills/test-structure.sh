#!/usr/bin/env bash
# =============================================================================
# Test: Skill Structure
# =============================================================================
# What this tests:
# 1. Skill YAML Front Matter (name, description fields)
# 2. Skill link validity (markdown references)
# 3. Skill description keywords (trigger keywords)
# 4. Reference directory check
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Skill Structure ==="
echo ""
echo "This test verifies structure for all skills."
echo "Run time: ~15 seconds (no CLI needed)"
echo ""

# Counters
total_checks=0
pass_count=0
fail_count=0

# Get all skills
ALL_SKILLS=$(get_all_skills)

echo "Found $(echo "$ALL_SKILLS" | wc -l) skills"
echo ""

# ============================================
# Test 1: YAML Front Matter for ALL Skills
# ============================================
echo "=== Test 1: Skill YAML Front Matter ==="
echo ""

for skill in $ALL_SKILLS; do
    skill_file="$SKILLS_DIR/skills/$skill/SKILL.md"
    
    if [ ! -f "$skill_file" ]; then
        echo "  [SKIP] $skill: SKILL.md not found"
        continue
    fi
    
    ((total_checks++)) || true
    has_error=false
    
    # Check opening ---
    if ! head -1 "$skill_file" | grep -q "^---$"; then
        echo "  [FAIL] $skill: Missing opening ---"
        has_error=true
    fi
    
    # Check closing ---
    if ! head -20 "$skill_file" | grep -q "^---$"; then
        echo "  [FAIL] $skill: Missing closing ---"
        has_error=true
    fi
    
    # Check name field
    if ! grep -q "^name:" "$skill_file"; then
        echo "  [FAIL] $skill: Missing 'name' field"
        has_error=true
    fi
    
    # Check description field
    if ! grep -q "^description:" "$skill_file"; then
        echo "  [FAIL] $skill: Missing 'description' field"
        has_error=true
    fi
    
    if $has_error; then
        ((fail_count++)) || true
    else
        echo "  [PASS] $skill: YAML format valid"
        ((pass_count++)) || true
    fi
done

echo ""

# ============================================
# Test 2: Link Validity for Skills
# ============================================
echo "=== Test 2: Skill Link Validity ==="
echo ""

for skill_path in "$SKILLS_DIR/skills"/*/SKILL.md; do
    if [ -f "$skill_path" ]; then
        ((total_checks++)) || true
        if check_file_links "$skill_path" "skill"; then
            ((pass_count++)) || true
        else
            ((fail_count++)) || true
        fi
    fi
done

echo ""

# ============================================
# Test 3: Skill Description Keywords
# ============================================
echo "=== Test 3: Skill Description Keywords ==="
echo ""

keywords="Ascend|算子|Kernel|Tiling|调试|debug|测试|test|性能|perf|精度|precision|NPU|开发|API"

for skill in $ALL_SKILLS; do
    skill_file="$SKILLS_DIR/skills/$skill/SKILL.md"

    if [ ! -f "$skill_file" ]; then
        continue
    fi

    ((total_checks++)) || true

    description=$(grep "^description:" "$skill_file" | head -1 | cut -d: -f2- | sed 's/^[[:space:]]*//')

    if [ -z "$description" ]; then
        echo "  [FAIL] $skill: Missing description field"
        ((fail_count++)) || true
        continue
    fi

    if echo "$description" | grep -qiE "$keywords"; then
        echo "  [PASS] $skill: Description has trigger keywords"
        ((pass_count++)) || true
    else
        echo "  [FAIL] $skill: Description lacks trigger keywords (found: '${description:0:50}...')"
        ((fail_count++)) || true
    fi
done

echo ""

# ============================================
# Test 4: Reference Directory Check
# ============================================
echo "=== Test 4: Reference Directory Check ==="
echo ""

for skill in $ALL_SKILLS; do
    ref_dir="$SKILLS_DIR/skills/$skill/references"

    if [ ! -d "$ref_dir" ]; then
        continue
    fi

    ((total_checks++)) || true

    ref_count=$(find "$ref_dir" -name "*.md" -type f 2>/dev/null | wc -l)

    if [ "$ref_count" -eq 0 ]; then
        echo "  [FAIL] $skill: Empty references directory"
        ((fail_count++)) || true
    else
        echo "  [PASS] $skill: $ref_count reference file(s)"
        ((pass_count++)) || true
    fi
done

echo ""

# ============================================
# Summary
# ============================================
echo "========================================"
echo " Skill Structure Test Summary"
echo "========================================"
echo ""
echo "  Total checks: $total_checks"
echo "  Passed:       $pass_count"
echo "  Failed:       $fail_count"
echo ""

if [ $fail_count -gt 0 ]; then
    echo "STATUS: FAILED"
    echo ""
    echo "Please fix the failed checks before proceeding."
    exit 1
else
    echo "STATUS: PASSED"
    exit 0
fi