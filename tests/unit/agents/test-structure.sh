#!/usr/bin/env bash
# =============================================================================
# Test: Agent Structure
# =============================================================================
# What this tests:
# 1. Agent YAML Front Matter (name, description, mode fields)
# 2. Agent link validity (markdown references)
# 3. Agent -> Skill dependencies
# 4. Agent mode validation (primary/subagent)
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

echo "=== Test: Agent Structure ==="
echo ""
echo "This test verifies structure for all agents."
echo "Run time: ~15 seconds (no CLI needed)"
echo ""

# Counters
total_checks=0
pass_count=0
fail_count=0

# Get all agents
ALL_AGENTS=$(get_all_agents)

echo "Found $(echo "$ALL_AGENTS" | wc -l) agents"
echo ""

# ============================================
# Test 1: YAML Front Matter for ALL Agents
# ============================================
echo "=== Test 1: Agent YAML Front Matter ==="
echo ""

for agent in $ALL_AGENTS; do
    agent_file="$SKILLS_DIR/agents/$agent/AGENT.md"

    if [ ! -f "$agent_file" ]; then
        echo "  [SKIP] $agent: AGENT.md not found"
        continue
    fi

    ((total_checks++)) || true
    has_error=false

    # Check opening ---
    if ! head -1 "$agent_file" | grep -q "^---$"; then
        echo "  [FAIL] $agent: Missing opening ---"
        has_error=true
    fi

    # Check closing ---
    if ! head -20 "$agent_file" | grep -q "^---$"; then
        echo "  [FAIL] $agent: Missing closing ---"
        has_error=true
    fi

    # Check required fields
    for field in name description mode; do
        if ! grep -q "^$field:" "$agent_file"; then
            echo "  [FAIL] $agent: Missing '$field' field"
            has_error=true
        fi
    done

    if $has_error; then
        ((fail_count++)) || true
    else
        echo "  [PASS] $agent: YAML format valid"
        ((pass_count++)) || true
    fi
done

echo ""

# ============================================
# Test 2: Link Validity for Agents
# ============================================
echo "=== Test 2: Agent Link Validity ==="
echo ""

for agent_path in "$SKILLS_DIR/agents"/*/AGENT.md; do
    if [ -f "$agent_path" ]; then
        ((total_checks++)) || true
        if check_file_links "$agent_path" "agent"; then
            ((pass_count++)) || true
        else
            ((fail_count++)) || true
        fi
    fi
done

echo ""

# ============================================
# Test 3: Agent -> Skill Dependencies
# ============================================
echo "=== Test 3: Agent -> Skill Dependencies ==="
echo ""

for agent in $ALL_AGENTS; do
    agent_file="$SKILLS_DIR/agents/$agent/AGENT.md"

    if [ ! -f "$agent_file" ]; then
        continue
    fi

    ((total_checks++)) || true

    skills=$(extract_agent_skills "$agent_file")

    missing_skills=()
    valid_skills=()

    for skill in $skills; do
        skill_file="$SKILLS_DIR/skills/$skill/SKILL.md"
        if [ ! -f "$skill_file" ]; then
            missing_skills+=("$skill")
        else
            valid_skills+=("$skill")
        fi
    done

    if [ ${#missing_skills[@]} -gt 0 ]; then
        echo "  [FAIL] $agent: Missing skill dependencies: ${missing_skills[*]}"
        ((fail_count++)) || true
    elif [ ${#valid_skills[@]} -gt 0 ]; then
        echo "  [PASS] $agent: All ${#valid_skills[@]} skill dependencies exist"
        ((pass_count++)) || true
    else
        echo "  [INFO] $agent: No skill dependencies declared"
        ((pass_count++)) || true
    fi
done

echo ""

# ============================================
# Test 4: Agent Mode Validation
# ============================================
echo "=== Test 4: Agent Mode Validation ==="
echo ""

valid_modes=("primary" "subagent")

for agent in $ALL_AGENTS; do
    agent_file="$SKILLS_DIR/agents/$agent/AGENT.md"

    if [ ! -f "$agent_file" ]; then
        continue
    fi

    ((total_checks++)) || true

    mode=$(grep "^mode:" "$agent_file" | head -1 | cut -d: -f2 | tr -d ' ')

    if [[ " ${valid_modes[*]} " =~ " $mode " ]]; then
        echo "  [PASS] $agent: Valid mode '$mode'"
        ((pass_count++)) || true
    else
        echo "  [FAIL] $agent: Invalid mode '$mode' (must be: primary or subagent)"
        ((fail_count++)) || true
    fi
done

echo ""

# ============================================
# Summary
# ============================================
echo "========================================"
echo " Agent Structure Test Summary"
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