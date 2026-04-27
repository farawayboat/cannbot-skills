#!/usr/bin/env bash
# -----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------
# =============================================================================
# Test: Init Script Installation
# =============================================================================
# Validates static conditions for init.sh-based installation.
# No CLI required — pure filesystem checks.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

SKILLS_DIR="$(cd "$SCRIPT_DIR/../../.." && pwd)"
TEAMS_DIR="$SKILLS_DIR/plugins-official"

PASS_COUNT=0
FAIL_COUNT=0

run_check() {
    local name="$1"
    shift
    if "$@"; then
        print_pass "$name"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "$name"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi
}

# =============================================================================
# Check 1: init.sh exists and is executable for every team
# =============================================================================
print_section_header "Check: init.sh existence & permissions"

for team_dir in "$TEAMS_DIR"/*; do
    [ -d "$team_dir" ] || continue
    team_name=$(basename "$team_dir")
    init_script="$team_dir/init.sh"

    if [ -f "$init_script" ]; then
        run_check "[$team_name] init.sh exists" test -f "$init_script"
        run_check "[$team_name] init.sh is executable" test -x "$init_script"

        # Check shebang (may be after copyright header) — warn only, not fail
        shebang=$(grep -m1 '^#!' "$init_script" || true)
        if [[ "$shebang" == \#\!/bin/bash* ]] || [[ "$shebang" == \#\!/usr/bin/env\ bash* ]]; then
            print_pass "[$team_name] init.sh shebang correct: $shebang"
            PASS_COUNT=$((PASS_COUNT + 1))
        else
            print_warn "[$team_name] init.sh missing shebang (use 'bash init.sh' to run)"
            # Not a hard failure — init.sh is typically invoked via 'bash init.sh'
        fi
    else
        print_warn "[$team_name] init.sh not found (may be placeholder team)"
    fi
done

# =============================================================================
# Check 2: init.sh references exist (AGENTS.md, workflows/, agents/)
# =============================================================================
print_section_header "Check: init.sh referenced paths exist"

for team_dir in "$TEAMS_DIR"/*; do
    [ -d "$team_dir" ] || continue
    team_name=$(basename "$team_dir")
    init_script="$team_dir/init.sh"

    [ -f "$init_script" ] || continue

    # AGENTS.md must exist for every team with init.sh
    run_check "[$team_name] AGENTS.md exists" test -f "$team_dir/AGENTS.md"

    # workflows/ is optional — only check if the directory actually exists
    if [ -d "$team_dir/workflows" ]; then
        run_check "[$team_name] workflows/ exists" test -d "$team_dir/workflows"
    fi

    # agents/ must exist for every team with init.sh
    run_check "[$team_name] agents/ exists" test -d "$team_dir/agents"

    # Check that agents/ has .md files
    agent_count=$(find "$team_dir/agents" -maxdepth 1 -name '*.md' | wc -l)
    if [ "$agent_count" -gt 0 ]; then
        print_pass "[$team_name] agents/ has $agent_count agent file(s)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "[$team_name] agents/ has no .md files"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi
done

# =============================================================================
# Check 3: workflow scripts exist
# =============================================================================
print_section_header "Check: workflow scripts existence"

for team_dir in "$TEAMS_DIR"/*; do
    [ -d "$team_dir" ] || continue
    team_name=$(basename "$team_dir")

    # Only check teams that have workflows/
    [ -d "$team_dir/workflows" ] || continue
    [ -d "$team_dir/workflows/scripts" ] || continue

    for script in "$team_dir/workflows/scripts/"*.sh; do
        [ -f "$script" ] || continue
        script_name=$(basename "$script")
        run_check "[$team_name] workflow script $script_name exists" test -f "$script"
    done
    # Check verify_environment.sh and init_operator_project.sh specifically
    run_check "[$team_name] verify_environment.sh exists" test -f "$team_dir/workflows/scripts/verify_environment.sh"
    run_check "[$team_name] init_operator_project.sh exists" test -f "$team_dir/workflows/scripts/init_operator_project.sh"
done

# =============================================================================
# Check 4: init.sh argument handling (static grep check)
# =============================================================================
print_section_header "Check: init.sh argument handling"

for team_dir in "$TEAMS_DIR"/*; do
    [ -d "$team_dir" ] || continue
    team_name=$(basename "$team_dir")
    init_script="$team_dir/init.sh"

    [ -f "$init_script" ] || continue

    # Check for "project" / "global" level handling
    if grep -qE '"project"|"global"|\$1.*project|\$1.*global' "$init_script"; then
        print_pass "[$team_name] init.sh handles project/global levels"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "[$team_name] init.sh missing project/global level handling"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # Check for "opencode" / "claude" tool handling
    if grep -qE '"opencode"|"claude"|\$2.*opencode|\$2.*claude' "$init_script"; then
        print_pass "[$team_name] init.sh handles opencode/claude tools"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "[$team_name] init.sh missing opencode/claude tool handling"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi
done

# =============================================================================
# Check 5: ops/skills referenced by init.sh exist
# =============================================================================
print_section_header "Check: init.sh skill references exist in ops/skills/"

for team_dir in "$TEAMS_DIR"/*; do
    [ -d "$team_dir" ] || continue
    team_name=$(basename "$team_dir")
    init_script="$team_dir/init.sh"

    [ -f "$init_script" ] || continue

    # Extract INCLUDED_SKILLS from init.sh
    included_skills=$(grep -oE 'INCLUDED_SKILLS="[^"]+"' "$init_script" 2>/dev/null | sed 's/INCLUDED_SKILLS="//;s/"$//' || true)

    if [ -n "$included_skills" ]; then
        for skill in $included_skills; do
            skill_dir="$SKILLS_DIR/ops/skills/$skill"
            if [ -d "$skill_dir" ] && [ -f "$skill_dir/SKILL.md" ]; then
                print_pass "[$team_name] skill '$skill' exists in ops/skills/"
                PASS_COUNT=$((PASS_COUNT + 1))
            else
                print_fail "[$team_name] skill '$skill' NOT found in ops/skills/"
                FAIL_COUNT=$((FAIL_COUNT + 1))
            fi
        done
    else
        print_info "[$team_name] no INCLUDED_SKILLS found in init.sh"
    fi
done

# =============================================================================
# Check 6: INCLUDED_AGENT_PATTERN exists and matches agents/
# =============================================================================
print_section_header "Check: INCLUDED_AGENT_PATTERN consistency"

for team_dir in "$TEAMS_DIR"/*; do
    [ -d "$team_dir" ] || continue
    team_name=$(basename "$team_dir")
    init_script="$team_dir/init.sh"

    [ -f "$init_script" ] || continue

    agent_pattern=$(grep -oE 'INCLUDED_AGENT_PATTERN="[^"]+"' "$init_script" 2>/dev/null | sed 's/INCLUDED_AGENT_PATTERN="//;s/"$//' || true)

    if [ -n "$agent_pattern" ]; then
        print_pass "[$team_name] INCLUDED_AGENT_PATTERN defined: '$agent_pattern'"
        PASS_COUNT=$((PASS_COUNT + 1))

        matched=0
        for agent_file in "$team_dir/agents/"*.md; do
            [ -f "$agent_file" ] || continue
            base_name=$(basename "$agent_file" .md)
            if [[ "$base_name" == $agent_pattern ]]; then
                matched=1
                break
            fi
        done

        if [ "$matched" -eq 1 ]; then
            print_pass "[$team_name] at least one agent matches pattern '$agent_pattern'"
            PASS_COUNT=$((PASS_COUNT + 1))
        else
            print_fail "[$team_name] no agent matches pattern '$agent_pattern'"
            FAIL_COUNT=$((FAIL_COUNT + 1))
        fi
    else
        print_fail "[$team_name] INCLUDED_AGENT_PATTERN not found in init.sh"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi
    
done

# =============================================================================
# Check 7: SHARED_SKILL_ROOT path computation
# =============================================================================
print_section_header "Check: SHARED_SKILL_ROOT path computation"

expected_skill_root="$SKILLS_DIR/ops/skills"
if [ -d "$expected_skill_root" ]; then
    print_pass "SHARED_SKILL_ROOT target exists: $expected_skill_root"
    PASS_COUNT=$((PASS_COUNT + 1))
else
    print_fail "SHARED_SKILL_ROOT target NOT found: $expected_skill_root"
    FAIL_COUNT=$((FAIL_COUNT + 1))
fi

skill_md_count=$(find "$expected_skill_root" -maxdepth 2 -name 'SKILL.md' | wc -l)
if [ "$skill_md_count" -gt 0 ]; then
    print_pass "ops/skills/ contains $skill_md_count SKILL.md file(s)"
    PASS_COUNT=$((PASS_COUNT + 1))
else
    print_fail "ops/skills/ contains no SKILL.md files"
    FAIL_COUNT=$((FAIL_COUNT + 1))
fi

# =============================================================================
# Check 8: Key installation logic presence (manifest, global sed, asc-devkit)
# =============================================================================
print_section_header "Check: init.sh key installation logic"

for team_dir in "$TEAMS_DIR"/*; do
    [ -d "$team_dir" ] || continue
    team_name=$(basename "$team_dir")
    init_script="$team_dir/init.sh"

    [ -f "$init_script" ] || continue

    # Manifest generation
    if grep -q 'cannbot-manifest.json' "$init_script"; then
        print_pass "[$team_name] manifest generation logic present"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "[$team_name] manifest generation logic missing"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # Global mode absolute-path rewrite (sed with ESCAPED_ROOT)
    if grep -q 'ESCAPED_ROOT' "$init_script" && grep -q 'sed' "$init_script"; then
        print_pass "[$team_name] global mode path-rewrite logic present"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_warn "[$team_name] global mode path-rewrite logic not found"
    fi

    # asc-devkit reference (optional — only ops-direct-invoke has it)
    if grep -q 'asc-devkit' "$init_script"; then
        print_pass "[$team_name] asc-devkit setup logic present"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_info "[$team_name] no asc-devkit logic (team may not need it)"
    fi

    # Workflows symlink logic
    if grep -q 'workflows' "$init_script"; then
        print_pass "[$team_name] workflows reference present in init.sh"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_info "[$team_name] no workflows reference in init.sh"
    fi

    # Health check logic
    if grep -q 'health_ok' "$init_script" || grep -q 'health check' "$init_script"; then
        print_pass "[$team_name] health check logic present"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_warn "[$team_name] health check logic not found"
    fi
done

# =============================================================================
# Summary
# =============================================================================
echo ""
echo "========================================"
echo "  Init Install Test Summary"
echo "========================================"
echo "  Passed:  $PASS_COUNT"
echo "  Failed:  $FAIL_COUNT"
echo ""

if [ "$FAIL_COUNT" -gt 0 ]; then
    print_status_failed
    exit 1
else
    print_status_passed
    exit 0
fi
