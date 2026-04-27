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
# Meta-Test: Validate test-init-install.sh correctness
# =============================================================================
# Runs test-init-install.sh under various corrupted conditions to verify
# that it correctly detects each class of failure.
#
# Safety: all mutations are on a single team (ops-direct-invoke) and are
# automatically restored via .bak files + cleanup_all().
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

SKILLS_DIR="$(cd "$SCRIPT_DIR/../../.." && pwd)"
TEAM="ops-direct-invoke"
TEAM_DIR="$SKILLS_DIR/plugins-official/$TEAM"
INIT_SCRIPT="$TEAM_DIR/init.sh"
AGENTS_MD="$TEAM_DIR/AGENTS.md"
AGENTS_DIR="$TEAM_DIR/agents"
WORKFLOWS_SCRIPTS="$TEAM_DIR/workflows/scripts"

# Skill we'll temporarily break (must be referenced by ops-direct-invoke)
BREAK_SKILL="ascendc-tiling-design"
BREAK_SKILL_DIR="$SKILLS_DIR/ops/skills/$BREAK_SKILL"

PASS_COUNT=0
FAIL_COUNT=0

# =============================================================================
# Cleanup: restore any .bak files / dirs created during scenarios
# =============================================================================
cleanup_all() {
    # Restore backed-up files under the team dir
    while IFS= read -r bak; do
        [ -n "$bak" ] || continue
        local orig="${bak%.bak}"
        cp -a "$bak" "$orig" 2>/dev/null || true
        rm -f "$bak" 2>/dev/null || true
    done < <(find "$TEAM_DIR" -name '*.bak' -type f 2>/dev/null || true)

    # Restore backed-up skill dirs under ops/skills
    while IFS= read -r bak; do
        [ -n "$bak" ] || continue
        local orig="${bak%.bak}"
        rm -rf "$orig" 2>/dev/null || true
        mv "$bak" "$orig" 2>/dev/null || true
    done < <(find "$SKILLS_DIR/ops/skills" -maxdepth 1 -name '*.bak' -type d 2>/dev/null || true)
}

trap cleanup_all EXIT

# =============================================================================
# Helpers
# =============================================================================

run_test() {
    # test-init-install.sh exits 1 on failures; suppress so we can inspect output
    bash "$SCRIPT_DIR/test-init-install.sh" 2>&1 || true
}

verify_fail_detected() {
    local output="$1"
    local pattern="$2"
    local scenario="$3"

    if echo "$output" | grep -qF "$pattern"; then
        print_pass "$scenario: detected expected failure ('$pattern')"
        PASS_COUNT=$((PASS_COUNT + 1))
        return 0
    else
        print_fail "$scenario: did NOT detect expected failure"
        echo "  Expected pattern: '$pattern'"
        echo "  Actual [FAIL] lines:"
        echo "$output" | grep '\[FAIL\]' | sed 's/^/    /' || echo "    (none)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
        return 1
    fi
}

# =============================================================================
# Scenarios
# =============================================================================

scenario_normal() {
    print_section_header "Scenario: normal (baseline, no mutations)"
    cleanup_all

    local output
    output=$(run_test)
    local fail_count
    fail_count=$(echo "$output" | grep -c '\[FAIL\]' || true)

    if [ "$fail_count" -eq 0 ]; then
        print_pass "normal: 0 failures as expected"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "normal: expected 0 failures, got $fail_count"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi
}

scenario_missing_init() {
    print_section_header "Scenario: missing init.sh"
    cleanup_all

    cp -a "$INIT_SCRIPT" "$INIT_SCRIPT.bak"
    rm -f "$INIT_SCRIPT"

    local output
    output=$(run_test)
    verify_fail_detected "$output" "init.sh exists" "missing_init"
}

scenario_not_executable() {
    print_section_header "Scenario: init.sh not executable"
    cleanup_all

    cp -a "$INIT_SCRIPT" "$INIT_SCRIPT.bak"
    chmod -x "$INIT_SCRIPT"

    local output
    output=$(run_test)
    verify_fail_detected "$output" "init.sh is executable" "not_executable"
}

scenario_missing_agents_md() {
    print_section_header "Scenario: missing AGENTS.md"
    cleanup_all

    cp -a "$AGENTS_MD" "$AGENTS_MD.bak"
    rm -f "$AGENTS_MD"

    local output
    output=$(run_test)
    verify_fail_detected "$output" "AGENTS.md exists" "missing_agents_md"
}

scenario_empty_agents() {
    print_section_header "Scenario: empty agents/ directory"
    cleanup_all

    for f in "$AGENTS_DIR"/*.md; do
        [ -f "$f" ] || continue
        cp -a "$f" "$f.bak"
        rm -f "$f"
    done

    local output
    output=$(run_test)
    verify_fail_detected "$output" "agents/ has no .md files" "empty_agents"
}

scenario_bad_skill() {
    print_section_header "Scenario: bad INCLUDED_SKILLS (nonexistent skill)"
    cleanup_all

    cp -a "$INIT_SCRIPT" "$INIT_SCRIPT.bak"
    # Append a fake skill to the end of INCLUDED_SKILLS line
    sed -i 's/ascendc-code-review"/ascendc-code-review fake-skill-xxx"/' "$INIT_SCRIPT"

    local output
    output=$(run_test)
    verify_fail_detected "$output" "skill 'fake-skill-xxx' NOT found" "bad_skill"
}

scenario_bad_pattern() {
    print_section_header "Scenario: bad INCLUDED_AGENT_PATTERN (no match)"
    cleanup_all

    cp -a "$INIT_SCRIPT" "$INIT_SCRIPT.bak"
    sed -i 's/ascendc-kernel-\*/no-match-xxx/' "$INIT_SCRIPT"

    local output
    output=$(run_test)
    verify_fail_detected "$output" "no agent matches pattern 'no-match-xxx'" "bad_pattern"
}

scenario_missing_workflow() {
    print_section_header "Scenario: missing workflow script"
    cleanup_all

    local script="$WORKFLOWS_SCRIPTS/verify_environment.sh"
    cp -a "$script" "$script.bak"
    rm -f "$script"

    local output
    output=$(run_test)
    verify_fail_detected "$output" "verify_environment.sh exists" "missing_workflow"
}

scenario_missing_skill_dir() {
    print_section_header "Scenario: missing skill directory"
    cleanup_all

    cp -a "$BREAK_SKILL_DIR" "$BREAK_SKILL_DIR.bak"
    rm -rf "$BREAK_SKILL_DIR"

    local output
    output=$(run_test)
    verify_fail_detected "$output" "skill '$BREAK_SKILL' NOT found" "missing_skill_dir"
}

# =============================================================================
# Main
# =============================================================================

main() {
    echo "========================================"
    echo "  Meta-Test: test-init-install.sh"
    echo "========================================"
    echo ""
    echo "Target team: $TEAM"
    echo ""

    # Pre-check: ensure target files are clean (no existing .bak)
    if find "$TEAM_DIR" -name '*.bak' -type f 2>/dev/null | grep -q . || \
       find "$SKILLS_DIR/ops/skills" -maxdepth 1 -name '*.bak' -type d 2>/dev/null | grep -q .; then
        echo "ERROR: existing .bak files found. Run cleanup first."
        exit 1
    fi

    # Run all scenarios
    scenario_normal
    scenario_missing_init
    scenario_not_executable
    scenario_missing_agents_md
    scenario_empty_agents
    scenario_bad_skill
    scenario_bad_pattern
    scenario_missing_workflow
    scenario_missing_skill_dir

    # Final cleanup (also handled by trap)
    cleanup_all

    # Summary
    echo ""
    echo "========================================"
    echo "  Meta-Test Summary"
    echo "========================================"
    echo "  Passed: $PASS_COUNT"
    echo "  Failed: $FAIL_COUNT"
    echo ""

    if [ "$FAIL_COUNT" -gt 0 ]; then
        print_status_failed
        exit 1
    else
        print_status_passed
        exit 0
    fi
}

main "$@"
