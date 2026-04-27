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
# Behavior Test: Init Script Installation (L2)
# =============================================================================
# Executes init.sh in isolated environments and verifies the installed
# artifacts match expectations for all 4 level×tool combinations.
#
# Isolation strategy:
#   - global mode:  override $HOME to a temp directory
#   - project mode:  run from a temp working directory
#   - asc-devkit:    create a fake local directory to avoid network clone
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

SKILLS_DIR="$(cd "$SCRIPT_DIR/../../.." && pwd)"
TEAM="ops-direct-invoke"
TEAM_DIR="$SKILLS_DIR/plugins-official/$TEAM"
INIT_SCRIPT="$TEAM_DIR/init.sh"

PASS_COUNT=0
FAIL_COUNT=0
WARN_COUNT=0

# Track fake asc-devkit so we can remove it afterwards
FAKE_ASC_DEVKIT_CREATED=0

# =============================================================================
# Helpers
# =============================================================================

setup_fake_asc_devkit() {
    local asc_dir="$TEAM_DIR/asc-devkit"
    if [ ! -d "$asc_dir" ]; then
        mkdir -p "$asc_dir/docs" "$asc_dir/examples"
        touch "$asc_dir/docs/README.md"
        touch "$asc_dir/examples/example.py"
        FAKE_ASC_DEVKIT_CREATED=1
    fi
}

cleanup_fake_asc_devkit() {
    if [ "$FAKE_ASC_DEVKIT_CREATED" -eq 1 ]; then
        rm -rf "$TEAM_DIR/asc-devkit"
        FAKE_ASC_DEVKIT_CREATED=0
    fi
}

# Remove artifacts created by init.sh inside the team directory
cleanup_team_artifacts() {
    rm -rf "$TEAM_DIR/.opencode" "$TEAM_DIR/.claude"
}

get_expected_skill_count() {
    local skills
    skills=$(grep 'INCLUDED_SKILLS=' "$INIT_SCRIPT" | head -1 | sed 's/.*="//;s/"$//')
    echo "$skills" | wc -w
}

get_expected_agent_count() {
    local pattern
    pattern=$(grep 'INCLUDED_AGENT_PATTERN=' "$INIT_SCRIPT" | head -1 | sed 's/.*="//;s/"$//')
    local count=0
    for f in "$TEAM_DIR/agents/"*.md; do
        [ -f "$f" ] || continue
        local base
        base=$(basename "$f" .md)
        if [[ "$base" == $pattern ]]; then
            count=$((count + 1))
        fi
    done
    echo "$count"
}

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

# Verify every symlink under a directory points to an existing target
verify_symlinks_valid() {
    local dir="$1"
    local label="$2"
    local broken=0
    if [ -d "$dir" ]; then
        for link in "$dir"/*; do
            [ -e "$link" ] || [ -L "$link" ] || continue
            if [ -L "$link" ]; then
                local target
                target=$(readlink "$link")
                if [ ! -e "$target" ]; then
                    print_fail "$label: broken symlink '$link' → '$target'"
                    FAIL_COUNT=$((FAIL_COUNT + 1))
                    broken=$((broken + 1))
                fi
            fi
        done
    fi
    if [ "$broken" -eq 0 ]; then
        print_pass "$label: all symlinks resolve to existing targets"
        PASS_COUNT=$((PASS_COUNT + 1))
    fi
}

# Verify manifest JSON structure and consistency
verify_manifest() {
    local config_root="$1"
    local expected_skills="$2"
    local expected_agents="$3"
    local manifest="$config_root/cannbot-manifest.json"

    if [ ! -f "$manifest" ]; then
        print_fail "manifest not found: $manifest"
        FAIL_COUNT=$((FAIL_COUNT + 1))
        return 1
    fi

    # Validate JSON
    if python3 -c "import json; json.load(open('$manifest'))" 2>/dev/null; then
        print_pass "manifest is valid JSON"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "manifest is invalid JSON"
        FAIL_COUNT=$((FAIL_COUNT + 1))
        return 1
    fi

    # Check skill count
    local actual_skills
    actual_skills=$(python3 -c "import json; print(len(json.load(open('$manifest')).get('installed_skills', [])))" 2>/dev/null || echo 0)
    if [ "$actual_skills" -eq "$expected_skills" ]; then
        print_pass "manifest: installed_skills count = $actual_skills (expected $expected_skills)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "manifest: installed_skills count = $actual_skills (expected $expected_skills)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # Check agent count
    local actual_agents
    actual_agents=$(python3 -c "import json; print(len(json.load(open('$manifest')).get('installed_agents', [])))" 2>/dev/null || echo 0)
    if [ "$actual_agents" -eq "$expected_agents" ]; then
        print_pass "manifest: installed_agents count = $actual_agents (expected $expected_agents)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "manifest: installed_agents count = $actual_agents (expected $expected_agents)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # Check brand/level/tool fields
    for field in brand level tool; do
        local val
        val=$(python3 -c "import json; print(json.load(open('$manifest')).get('$field',''))" 2>/dev/null || true)
        if [ -n "$val" ]; then
            print_pass "manifest: '$field' = '$val'"
            PASS_COUNT=$((PASS_COUNT + 1))
        else
            print_fail "manifest: missing '$field' field"
            FAIL_COUNT=$((FAIL_COUNT + 1))
        fi
    done
}

# Verify that installed skill/agent names match whitelist expectations
verify_installed_names() {
    local dir="$1"
    local label="$2"
    local expected_list="$3"

    if [ ! -d "$dir" ]; then
        print_fail "$label: directory not found"
        FAIL_COUNT=$((FAIL_COUNT + 1))
        return 1
    fi

    local mismatch=0
    for item in "$dir"/*; do
        [ -e "$item" ] || [ -L "$item" ] || continue
        local name
        name=$(basename "$item")
        if ! echo "$expected_list" | grep -qw "$name"; then
            print_fail "$label: unexpected item '$name' installed"
            FAIL_COUNT=$((FAIL_COUNT + 1))
            mismatch=$((mismatch + 1))
        fi
    done

    if [ "$mismatch" -eq 0 ]; then
        print_pass "$label: no unexpected items installed"
        PASS_COUNT=$((PASS_COUNT + 1))
    fi
}

# =============================================================================
# Scenario helpers
# =============================================================================

# Expected counts (static, same for all scenarios)
EXPECTED_SKILL_COUNT=$(get_expected_skill_count)
EXPECTED_AGENT_COUNT=$(get_expected_agent_count)
EXPECTED_SKILLS_LIST=$(grep 'INCLUDED_SKILLS=' "$INIT_SCRIPT" | head -1 | sed 's/.*="//;s/"$//')

check_common_artifacts() {
    local config_root="$1"
    local tool="$2"

    # 1. Config root directory exists
    run_check "CONFIG_ROOT exists: $config_root" test -d "$config_root"

    # 2. skills/ directory exists with expected count
    local skill_dir="$config_root/skills"
    if [ -d "$skill_dir" ]; then
        local actual_skills
        actual_skills=$(find "$skill_dir" -maxdepth 1 \( -type l -o -type d \) | wc -l)
        # subtract 1 for the directory itself
        actual_skills=$((actual_skills - 1))
        if [ "$actual_skills" -eq "$EXPECTED_SKILL_COUNT" ]; then
            print_pass "skills/ contains $actual_skills item(s) (expected $EXPECTED_SKILL_COUNT)"
            PASS_COUNT=$((PASS_COUNT + 1))
        else
            print_fail "skills/ contains $actual_skills item(s) (expected $EXPECTED_SKILL_COUNT)"
            FAIL_COUNT=$((FAIL_COUNT + 1))
        fi
    else
        print_fail "skills/ directory not found"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # 3. agents/ directory exists with expected count
    local agent_dir="$config_root/agents"
    if [ -d "$agent_dir" ]; then
        local actual_agents
        actual_agents=$(find "$agent_dir" -maxdepth 1 -type l | wc -l)
        if [ "$actual_agents" -eq "$EXPECTED_AGENT_COUNT" ]; then
            print_pass "agents/ contains $actual_agents symlink(s) (expected $EXPECTED_AGENT_COUNT)"
            PASS_COUNT=$((PASS_COUNT + 1))
        else
            print_fail "agents/ contains $actual_agents symlink(s) (expected $EXPECTED_AGENT_COUNT)"
            FAIL_COUNT=$((FAIL_COUNT + 1))
        fi
    else
        print_fail "agents/ directory not found"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # 4. All symlinks resolve to existing targets
    verify_symlinks_valid "$skill_dir" "skills/"
    verify_symlinks_valid "$agent_dir" "agents/"

    # 5. No whitelist-violating items installed
    verify_installed_names "$skill_dir" "skills/" "$EXPECTED_SKILLS_LIST"

    # 6. Workflows symlink exists
    local wf_link="$config_root/workflows"
    if [ -L "$wf_link" ]; then
        local wf_target
        wf_target=$(readlink "$wf_link")
        if [ -d "$wf_target" ]; then
            print_pass "workflows symlink resolves to existing directory"
            PASS_COUNT=$((PASS_COUNT + 1))
        else
            print_fail "workflows symlink target does not exist: $wf_target"
            FAIL_COUNT=$((FAIL_COUNT + 1))
        fi
    else
        print_fail "workflows symlink not found"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # 7. Manifest is correct
    verify_manifest "$config_root" "$EXPECTED_SKILL_COUNT" "$EXPECTED_AGENT_COUNT"
}

# =============================================================================
# Verify via opencode CLI that installed agents are recognized
# =============================================================================
verify_opencode_cli_agents() {
    if ! command -v opencode &>/dev/null; then
        print_skip "opencode CLI not available, skipping CLI agent recognition check"
        return 0
    fi

    local expected=("ascendc-kernel-architect" "ascendc-kernel-developer" "ascendc-kernel-reviewer")
    local output
    local ok=1

    # opencode agent list scans the current directory's .opencode/ config
    output=$(cd "$TEAM_DIR" && opencode agent list 2>&1 || true)

    for agent in "${expected[@]}"; do
        if echo "$output" | grep -q "^$agent "; then
            print_pass "opencode CLI recognizes agent: $agent"
            PASS_COUNT=$((PASS_COUNT + 1))
        else
            print_fail "opencode CLI does NOT recognize agent: $agent"
            FAIL_COUNT=$((FAIL_COUNT + 1))
        fi
    done
}

# =============================================================================
# Simulate OpenCode discovery scan
# =============================================================================
verify_opencode_discovery() {
    local config_root="$1"
    local found=0
    local fail=0

    # OpenCode scans skills/<skill>/SKILL.md
    local skill_dir="$config_root/skills"
    for link in "$skill_dir"/*; do
        [ -e "$link" ] || [ -L "$link" ] || continue
        local name
        name=$(basename "$link")
        if [ -f "$link/SKILL.md" ]; then
            found=$((found + 1))
        else
            print_fail "OpenCode scan: skill '$name' → no SKILL.md found"
            FAIL_COUNT=$((FAIL_COUNT + 1))
            fail=$((fail + 1))
        fi
    done
    if [ "$fail" -eq 0 ]; then
        print_pass "OpenCode scan: all $found skills have readable SKILL.md"
        PASS_COUNT=$((PASS_COUNT + 1))
    fi

    # OpenCode scans agents/<agent>.md
    local agent_dir="$config_root/agents"
    found=0; fail=0
    for link in "$agent_dir"/*; do
        [ -e "$link" ] || [ -L "$link" ] || continue
        local name
        name=$(basename "$link")
        if [ -f "$link" ]; then
            found=$((found + 1))
        else
            print_fail "OpenCode scan: agent '$name' → not a readable file"
            FAIL_COUNT=$((FAIL_COUNT + 1))
            fail=$((fail + 1))
        fi
    done
    if [ "$fail" -eq 0 ]; then
        print_pass "OpenCode scan: all $found agents are readable .md files"
        PASS_COUNT=$((PASS_COUNT + 1))
    fi

    # OpenCode reads AGENTS.md
    local agents_md="$config_root/AGENTS.md"
    if [ -f "$agents_md" ] && [ -s "$agents_md" ]; then
        print_pass "OpenCode scan: AGENTS.md is present and non-empty"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "OpenCode scan: AGENTS.md missing or empty"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi
}

# =============================================================================
# Simulate Claude Code discovery scan
# =============================================================================
verify_claude_discovery() {
    local config_root="$1"
    local level="$2"
    local tmp_pwd="$3"
    local found=0
    local fail=0

    # Claude scans skills/<skill>/SKILL.md
    local skill_dir="$config_root/skills"
    for link in "$skill_dir"/*; do
        [ -e "$link" ] || [ -L "$link" ] || continue
        local name
        name=$(basename "$link")
        if [ -f "$link/SKILL.md" ]; then
            found=$((found + 1))
        else
            print_fail "Claude scan: skill '$name' → no SKILL.md found"
            FAIL_COUNT=$((FAIL_COUNT + 1))
            fail=$((fail + 1))
        fi
    done
    if [ "$fail" -eq 0 ]; then
        print_pass "Claude scan: all $found skills have readable SKILL.md"
        PASS_COUNT=$((PASS_COUNT + 1))
    fi

    # Claude scans agents/<agent>.md
    local agent_dir="$config_root/agents"
    found=0; fail=0
    for link in "$agent_dir"/*; do
        [ -e "$link" ] || [ -L "$link" ] || continue
        local name
        name=$(basename "$link")
        if [ -f "$link" ]; then
            found=$((found + 1))
        else
            print_fail "Claude scan: agent '$name' → not a readable file"
            FAIL_COUNT=$((FAIL_COUNT + 1))
            fail=$((fail + 1))
        fi
    done
    if [ "$fail" -eq 0 ]; then
        print_pass "Claude scan: all $found agents are readable .md files"
        PASS_COUNT=$((PASS_COUNT + 1))
    fi

    # Claude reads CLAUDE.md (project→PWD, global→CONFIG_ROOT)
    local claude_md
    if [ "$level" = "project" ]; then
        claude_md="$tmp_pwd/CLAUDE.md"
    else
        claude_md="$config_root/CLAUDE.md"
    fi
    if [ -f "$claude_md" ] && [ -s "$claude_md" ]; then
        print_pass "Claude scan: CLAUDE.md is present and non-empty"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "Claude scan: CLAUDE.md missing or empty"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi
}

# =============================================================================
# Scenario 1: Project + OpenCode
# =============================================================================
scenario_project_opencode() {
    print_section_header "Scenario: project + opencode"

    local tmp_home tmp_pwd
    tmp_home=$(mktemp -d)
    tmp_pwd=$(mktemp -d)

    # Cleanup on exit or error
    trap "rm -rf '$tmp_home' '$tmp_pwd'; cleanup_team_artifacts" EXIT

    setup_fake_asc_devkit
    cleanup_team_artifacts

    local output
    local exit_code=0
    output=$(cd "$tmp_pwd" && HOME="$tmp_home" bash "$INIT_SCRIPT" project opencode 2>&1) || exit_code=$?

    if [ "$exit_code" -eq 0 ]; then
        print_pass "init.sh exited with code 0"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "init.sh exited with code $exit_code"
        echo "$output" | tail -20
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    local config_root="$TEAM_DIR/.opencode"
    check_common_artifacts "$config_root" "opencode"

    # Project OpenCode specific: AGENTS.md in PWD and in .opencode/
    if [ -L "$tmp_pwd/AGENTS.md" ]; then
        print_pass "PWD/AGENTS.md is a symlink"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "PWD/AGENTS.md is not a symlink (or missing)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    if [ -L "$config_root/AGENTS.md" ]; then
        print_pass ".opencode/AGENTS.md is a symlink"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail ".opencode/AGENTS.md is not a symlink (or missing)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # asc-devkit should NOT be symlinked into CONFIG_ROOT in project mode
    if [ ! -e "$config_root/asc-devkit" ]; then
        print_pass "asc-devkit not symlinked into CONFIG_ROOT (project mode, correct)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "asc-devkit unexpectedly present in CONFIG_ROOT (project mode)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # Verify OpenCode can discover installed content
    verify_opencode_discovery "$config_root"

    # Verify via opencode CLI (project mode only; global mode agents live in
    # ~/.config/opencode which opencode agent list does not scan from a temp dir)
    verify_opencode_cli_agents

    rm -rf "$tmp_home" "$tmp_pwd"
    cleanup_team_artifacts
    trap - EXIT
}

# =============================================================================
# Scenario 2: Global + OpenCode
# =============================================================================
scenario_global_opencode() {
    print_section_header "Scenario: global + opencode"

    local tmp_home
    tmp_home=$(mktemp -d)

    trap "rm -rf '$tmp_home'; cleanup_team_artifacts" EXIT

    setup_fake_asc_devkit
    cleanup_team_artifacts

    local output
    local exit_code=0
    output=$(HOME="$tmp_home" bash "$INIT_SCRIPT" global opencode 2>&1) || exit_code=$?

    if [ "$exit_code" -eq 0 ]; then
        print_pass "init.sh exited with code 0"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "init.sh exited with code $exit_code"
        echo "$output" | tail -20
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    local config_root="$tmp_home/.config/opencode"
    check_common_artifacts "$config_root" "opencode"

    # Global OpenCode specific: AGENTS.md is a copy with absolute paths
    local config_file="$config_root/AGENTS.md"
    if [ -f "$config_file" ] && [ ! -L "$config_file" ]; then
        print_pass "AGENTS.md is a regular file (global mode copy, not symlink)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "AGENTS.md is missing or is a symlink (expected regular file in global mode)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    if grep -q "$TEAM_DIR" "$config_file" 2>/dev/null; then
        print_pass "AGENTS.md contains absolute paths (global mode rewrite detected)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "AGENTS.md does not contain absolute paths (global mode rewrite missing)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # asc-devkit SHOULD be symlinked into CONFIG_ROOT in global mode
    if [ -L "$config_root/asc-devkit" ]; then
        print_pass "asc-devkit symlinked into CONFIG_ROOT (global mode, correct)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "asc-devkit NOT symlinked into CONFIG_ROOT (global mode)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # Verify OpenCode can discover installed content
    verify_opencode_discovery "$config_root"

    rm -rf "$tmp_home"
    cleanup_team_artifacts
    trap - EXIT
}

# =============================================================================
# Scenario 3: Project + Claude
# =============================================================================
scenario_project_claude() {
    print_section_header "Scenario: project + claude"

    local tmp_home tmp_pwd
    tmp_home=$(mktemp -d)
    tmp_pwd=$(mktemp -d)

    trap "rm -rf '$tmp_home' '$tmp_pwd'; cleanup_team_artifacts" EXIT

    setup_fake_asc_devkit
    cleanup_team_artifacts

    local output
    local exit_code=0
    output=$(cd "$tmp_pwd" && HOME="$tmp_home" bash "$INIT_SCRIPT" project claude 2>&1) || exit_code=$?

    if [ "$exit_code" -eq 0 ]; then
        print_pass "init.sh exited with code 0"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "init.sh exited with code $exit_code"
        echo "$output" | tail -20
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    local config_root="$TEAM_DIR/.claude"
    check_common_artifacts "$config_root" "claude"

    # Project Claude specific: CLAUDE.md in PWD
    if [ -L "$tmp_pwd/CLAUDE.md" ]; then
        print_pass "PWD/CLAUDE.md is a symlink"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "PWD/CLAUDE.md is not a symlink (or missing)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # asc-devkit should NOT be symlinked into CONFIG_ROOT in project mode
    if [ ! -e "$config_root/asc-devkit" ]; then
        print_pass "asc-devkit not symlinked into CONFIG_ROOT (project mode, correct)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "asc-devkit unexpectedly present in CONFIG_ROOT (project mode)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # Verify Claude can discover installed content
    verify_claude_discovery "$config_root" "project" "$tmp_pwd"

    rm -rf "$tmp_home" "$tmp_pwd"
    cleanup_team_artifacts
    trap - EXIT
}

# =============================================================================
# Scenario 4: Global + Claude
# =============================================================================
scenario_global_claude() {
    print_section_header "Scenario: global + claude"

    local tmp_home
    tmp_home=$(mktemp -d)

    trap "rm -rf '$tmp_home'; cleanup_team_artifacts" EXIT

    setup_fake_asc_devkit
    cleanup_team_artifacts

    local output
    local exit_code=0
    output=$(HOME="$tmp_home" bash "$INIT_SCRIPT" global claude 2>&1) || exit_code=$?

    if [ "$exit_code" -eq 0 ]; then
        print_pass "init.sh exited with code 0"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "init.sh exited with code $exit_code"
        echo "$output" | tail -20
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    local config_root="$tmp_home/.claude"
    check_common_artifacts "$config_root" "claude"

    # Global Claude specific: CLAUDE.md is a copy with absolute paths
    local config_file="$config_root/CLAUDE.md"
    if [ -f "$config_file" ] && [ ! -L "$config_file" ]; then
        print_pass "CLAUDE.md is a regular file (global mode copy, not symlink)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "CLAUDE.md is missing or is a symlink (expected regular file in global mode)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    if grep -q "$TEAM_DIR" "$config_file" 2>/dev/null; then
        print_pass "CLAUDE.md contains absolute paths (global mode rewrite detected)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "CLAUDE.md does not contain absolute paths (global mode rewrite missing)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # asc-devkit SHOULD be symlinked into CONFIG_ROOT in global mode
    if [ -L "$config_root/asc-devkit" ]; then
        print_pass "asc-devkit symlinked into CONFIG_ROOT (global mode, correct)"
        PASS_COUNT=$((PASS_COUNT + 1))
    else
        print_fail "asc-devkit NOT symlinked into CONFIG_ROOT (global mode)"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    # Verify Claude can discover installed content
    verify_claude_discovery "$config_root" "global" ""

    rm -rf "$tmp_home"
    cleanup_team_artifacts
    trap - EXIT
}

# =============================================================================
# Main
# =============================================================================
main() {
    echo "========================================"
    echo "  Behavior Test: Init Script Install"
    echo "========================================"
    echo ""
    echo "Target: $TEAM"
    echo "Expected skills: $EXPECTED_SKILL_COUNT"
    echo "Expected agents: $EXPECTED_AGENT_COUNT"
    echo ""

    # Pre-check
    if [ ! -f "$INIT_SCRIPT" ]; then
        print_fail "init.sh not found: $INIT_SCRIPT"
        exit 1
    fi
    if [ ! -x "$INIT_SCRIPT" ]; then
        print_fail "init.sh not executable: $INIT_SCRIPT"
        exit 1
    fi

    # Clean any leftover artifacts from previous interrupted runs
    cleanup_team_artifacts
    cleanup_fake_asc_devkit

    scenario_project_opencode
    scenario_global_opencode
    scenario_project_claude
    scenario_global_claude

    # Final cleanup
    cleanup_team_artifacts
    cleanup_fake_asc_devkit

    echo ""
    echo "========================================"
    echo "  Init Behavior Test Summary"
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
