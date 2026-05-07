#!/usr/bin/env bash
# =============================================================================
# Test: Team Plugin Version Care
# =============================================================================
# Validates that plugin.json version is correctly bumped when dependencies change.
#
# Rules:
# - PATCH (3rd digit): Skill dependency changed (content hash or list changed)
# - MINOR (2nd digit): Agent dependency changed (content hash or list changed)
# - MAJOR (1st digit): Breaking team interface changes (not auto-detected)
#
# Version state is stored in tests/.version-state/<team-name>.json
#
# Supports incremental testing via INCREMENTAL_TEAMS environment variable.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../../lib/test-helpers.sh"

MARKETPLACE_JSON="$SKILLS_DIR/.claude-plugin/marketplace.json"

echo "=== Test: Team Plugin Version Care ==="
echo ""
echo "Validates plugin.json version correctness against dependency changes."
echo "Run time: ~5 seconds (no CLI needed)"
echo ""

# Check for incremental mode
if is_incremental_mode; then
    echo -e "${CYAN}[INCREMENTAL MODE]${NC} Testing only changed teams"
    echo ""
fi

# Counters
total_teams=0
pass_count=0
fail_count=0
skip_count=0

# Get teams to test (filtered if in incremental mode)
TEAMS_TO_TEST=$(get_teams_to_test)
total_teams=$(echo "$TEAMS_TO_TEST" | grep -c . || echo "0")

echo "Teams to check: $total_teams"
echo ""

# ============================================
# Helper: resolve team skill & agent file paths from marketplace.json + plugin.json
# Returns: relative paths (from SKILLS_DIR), one per line
# ============================================
resolve_team_file_paths() {
    local team_name="$1"

    python3 <<PYEOF
import json, os

# Resolve skills from marketplace.json
try:
    marketplace = json.load(open("${MARKETPLACE_JSON}"))
except Exception:
    marketplace = {"plugins": []}

skills_packages = {}
team_entry = None
for p in marketplace.get("plugins", []):
    if p.get("category") == "skills":
        skills_packages[p["name"]] = p
    elif p.get("name") == "${team_name}":
        team_entry = p

if team_entry:
    for dep_name in team_entry.get("dependencies", []):
        sp = skills_packages.get(dep_name)
        if sp:
            source = sp.get("source", "./ops").lstrip("./")
            for skill_rel in sp.get("skills", []):
                skill_dir = skill_rel.lstrip("./")
                print(f"{source}/{skill_dir}/SKILL.md")

# Resolve agents from plugin.json
try:
    plugin_json_path = os.path.join(
        "${SKILLS_DIR}", "plugins-official", "${team_name}",
        ".claude-plugin", "plugin.json")
    plugin = json.load(open(plugin_json_path))
    for agent_rel in plugin.get("agents", []):
        agent_rel = agent_rel.lstrip("./")
        print(f"plugins-official/${team_name}/{agent_rel}")
except Exception:
    pass
PYEOF
}

# ============================================
# Local mode: hash-based comparison with cached state
# ============================================
build_skill_hashes() {
    local team_name="$1"
    [ -f "$MARKETPLACE_JSON" ] || return

    while IFS= read -r rel; do
        [ -z "$rel" ] && continue
        [[ "$rel" != */SKILL.md ]] && continue
        local skill_name
        skill_name=$(basename "$(dirname "$SKILLS_DIR/$rel")")
        local hash
        hash=$(compute_file_hash "$SKILLS_DIR/$rel")
        echo "$skill_name:$hash"
    done < <(resolve_team_file_paths "$team_name")
}

build_agent_hashes() {
    local team_dir="$1"
    local plugin_json="$2"

    while IFS= read -r agent_rel_path; do
        [ -z "$agent_rel_path" ] && continue
        agent_rel_path="${agent_rel_path#./}"
        local agent_full="$team_dir/$agent_rel_path"
        local agent_name
        agent_name=$(basename "$agent_full" .md)
        local hash
        hash=$(compute_file_hash "$agent_full")
        echo "$agent_name:$hash"
    done < <(extract_plugin_agents "$plugin_json")
}

compare_hashes() {
    local current_file="$1"
    local loaded_lines="$2"
    local changes=""

    while IFS= read -r line; do
        [ -z "$line" ] && continue
        local name="${line%%:*}"
        local old_hash="${line#*:}"
        local current_hash
        current_hash=$(grep "^${name}:" "$current_file" 2>/dev/null | head -1 | cut -d: -f2- || true)
        if [ -z "$current_hash" ]; then
            changes="${changes}REMOVED: ${name}\n"
        elif [ "$current_hash" != "$old_hash" ]; then
            changes="${changes}MODIFIED: ${name} (${old_hash} -> ${current_hash})\n"
        fi
    done <<< "$loaded_lines"

    while IFS= read -r line; do
        [ -z "$line" ] && continue
        local name="${line%%:*}"
        local found
        found=$(grep "^${name}:" <<< "$loaded_lines" 2>/dev/null || true)
        if [ -z "$found" ]; then
            changes="${changes}ADDED: ${name}\n"
        fi
    done < "$current_file"

    echo -e "$changes" | sed '/^$/d'
}

save_team_state() {
    local team_name="$1"
    local version="$2"
    local skills_file="$3"
    local agents_file="$4"

    mkdir -p "$VERSION_STATE_DIR"
    local state_file="$VERSION_STATE_DIR/$team_name.json"

    local skills_obj="{"; local first=true
    while IFS= read -r line; do
        [ -z "$line" ] && continue
        local name="${line%%:*}"; local hash="${line#*:}"
        if $first; then first=false; else skills_obj+=","; fi
        skills_obj+="\"$name\":\"$hash\""
    done < "$skills_file"
    skills_obj+="}"

    local agents_obj="{"; first=true
    while IFS= read -r line; do
        [ -z "$line" ] && continue
        local name="${line%%:*}"; local hash="${line#*:}"
        if $first; then first=false; else agents_obj+=","; fi
        agents_obj+="\"$name\":\"$hash\""
    done < "$agents_file"
    agents_obj+="}"

    cat > "$state_file" <<EOF
{
  "version": "$version",
  "timestamp": "$(date -Iseconds 2>/dev/null || date '+%Y-%m-%dT%H:%M:%S')",
  "skills": $skills_obj,
  "agents": $agents_obj
}
EOF
}

# ============================================
# CI mode: git-diff-based change detection
# ============================================
if [ -n "${CI:-}" ]; then
    BASE_REF="${CI_MERGE_REQUEST_TARGET_BRANCH_NAME:-origin/master}"
    echo -e "${CYAN}[CI MODE]${NC} Comparing against ${BASE_REF}"

    # Fetch base ref if needed
    git -C "$SKILLS_DIR" fetch origin "${BASE_REF#origin/}" 2>/dev/null || true

    CHANGED_FILES=$(git -C "$SKILLS_DIR" diff --name-only "${BASE_REF}...HEAD" 2>/dev/null || true)
    if [ -z "$CHANGED_FILES" ]; then
        CHANGED_FILES=$(git -C "$SKILLS_DIR" diff --name-only HEAD~1 HEAD 2>/dev/null || true)
    fi
    echo "Changed files: $(echo "$CHANGED_FILES" | grep -c . || echo 0)"
    echo ""
fi

# ============================================
# Main: Check each team's version
# ============================================
print_section_header "Version Check"

for team in $TEAMS_TO_TEST; do
    [ -z "$team" ] && continue

    if is_incremental_mode && ! should_test_team "$team"; then
        print_skip "$team: Not in changed list"
        ((skip_count++)) || true
        continue
    fi

    print_section "Team: $team"

    plugin_json=$(get_team_plugin_json "$team")
    if [ -z "$plugin_json" ] || [ ! -f "$plugin_json" ]; then
        print_skip "$team: plugin.json not found"
        continue
    fi

    current_version=$(extract_plugin_version "$plugin_json")
    if [ -z "$current_version" ]; then
        print_fail "$team: No version field in plugin.json"
        ((fail_count++)) || true
        continue
    fi

    if ! validate_semver "$current_version"; then
        print_fail "$team: Invalid SemVer format: $current_version"
        ((fail_count++)) || true
        continue
    fi

    print_info "Current version: $current_version"

    # ── CI mode: git-diff-based change detection ──
    if [ -n "${CI:-}" ] && [ -n "${CHANGED_FILES:-}" ]; then
        # Get base version from the target branch
        base_version=$(git -C "$SKILLS_DIR" show "${BASE_REF}:plugins-official/${team}/.claude-plugin/plugin.json" 2>/dev/null | grep '"version"' | sed 's/.*"version":[[:space:]]*"\([^"]*\)".*/\1/' || true)

        if [ -z "$base_version" ]; then
            print_info "No base version found (new team?), skipping CI check"
            ((pass_count++)) || true
            echo ""
            continue
        fi

        # Check which team files changed
        team_files=$(resolve_team_file_paths "$team")
        changed_items=""
        has_change=false

        while IFS= read -r rel; do
            [ -z "$rel" ] && continue
            if echo "$CHANGED_FILES" | grep -qF "$rel"; then
                has_change=true
                if echo "$rel" | grep -q '/SKILL.md$'; then
                    changed_items+="  - SKILL: $rel"$'\n'
                else
                    changed_items+="  - AGENT: $rel"$'\n'
                fi
            fi
        done <<< "$team_files"

        if $has_change; then
            if [ "$current_version" = "$base_version" ]; then
                print_fail "Files changed but version not bumped (base: $base_version, current: $current_version)"
                echo -e "$changed_items" | sed 's/^/    /'
                ((fail_count++)) || true
            else
                cmp=$(semver_compare "$current_version" "$base_version")
                if [ "$cmp" = "1" ] || [ "$cmp" = "0" ]; then
                    print_pass "Version bumped: $base_version → $current_version"
                    echo -e "$changed_items" | sed 's/^/    /'
                    ((pass_count++)) || true
                else
                    print_fail "Version decreased: $base_version → $current_version"
                    ((fail_count++)) || true
                fi
            fi
        else
            if [ "$current_version" != "$base_version" ]; then
                print_pass "Version changed: $base_version → $current_version (no file changes in this team)"
            else
                print_pass "Version $current_version consistent (no changes detected)"
            fi
            ((pass_count++)) || true
        fi
        echo ""
        continue
    fi

    # ── Local mode: hash-based comparison with cached state ──
    team_dir="$(dirname "$(dirname "$plugin_json")")"

    current_skills_file=$(mktemp)
    current_agents_file=$(mktemp)
    build_skill_hashes "$team" > "$current_skills_file"
    build_agent_hashes "$team_dir" "$plugin_json" > "$current_agents_file"

    skill_changed=false; agent_changed=false
    skill_details=""; agent_details=""
    should_save_state=false

    state_file="$VERSION_STATE_DIR/$team.json"
    if [ -f "$state_file" ]; then
        loaded_version=$(extract_plugin_version "$state_file")

        if command -v python3 &>/dev/null; then
            loaded_skills=$(python3 <<PYEOF
import json
with open("${state_file}") as f:
    data = json.load(f)
for k,v in data.get('skills',{}).items():
    print(f'{k}:{v}')
PYEOF
)
            loaded_agents=$(python3 <<PYEOF
import json
with open("${state_file}") as f:
    data = json.load(f)
for k,v in data.get('agents',{}).items():
    print(f'{k}:{v}')
PYEOF
)
        else
            loaded_skills=""; loaded_agents=""
        fi

        if [ -n "$loaded_skills" ]; then
            skill_details=$(compare_hashes "$current_skills_file" "$loaded_skills")
            [ -n "$skill_details" ] && skill_changed=true
        elif [ -s "$current_skills_file" ]; then
            print_info "First run with skill tracking — initializing skill hashes"
            should_save_state=true
        fi

        if [ -n "$loaded_agents" ]; then
            agent_details=$(compare_hashes "$current_agents_file" "$loaded_agents")
            [ -n "$agent_details" ] && agent_changed=true
        fi
    else
        print_info "First run — initializing version state"
    fi

    if [ "$skill_changed" = "true" ] || [ "$agent_changed" = "true" ]; then
        recorded_version="${loaded_version:-}"
        if [ -z "$recorded_version" ]; then
            print_warn "No previous state found, initializing"
            should_save_state=true
        else
            recommended=$(recommend_version_bump "$recorded_version" "$skill_changed" "$agent_changed")
            echo ""
            [ "$skill_changed" = "true" ] && { print_info "Skill changes detected:"; echo -e "$skill_details" | sed 's/^/    - /'; }
            [ "$agent_changed" = "true" ] && { print_info "Agent changes detected:"; echo -e "$agent_details" | sed 's/^/    - /'; }
            echo ""

            cmp=$(semver_compare "$current_version" "$recommended")
            if [ "$cmp" = "-1" ]; then
                version_line=$(grep -n '"version"' "$plugin_json" | head -1)
                print_fail "Version $current_version should be >= $recommended"
                echo "    Action: update the version field in $plugin_json"
                echo "    Location: $plugin_json:$version_line"
                ((fail_count++)) || true
            else
                print_pass "Version $current_version is up-to-date (was $recorded_version, now >= $recommended)"
                ((pass_count++)) || true
                should_save_state=true
            fi
        fi
    else
        if [ -f "$state_file" ]; then
            loaded_version=$(extract_plugin_version "$state_file")
            if [ "$current_version" != "$loaded_version" ]; then
                cmp=$(semver_compare "$current_version" "$loaded_version")
                if [ "$cmp" = "-1" ]; then
                    print_fail "Version $current_version is lower than recorded $loaded_version"
                    ((fail_count++)) || true
                else
                    print_pass "Version $current_version (upgraded from $loaded_version)"
                    ((pass_count++)) || true
                    should_save_state=true
                fi
            else
                print_pass "Version $current_version is consistent (no changes detected)"
                ((pass_count++)) || true
            fi
        else
            print_info "First run — initializing version state"
            should_save_state=true
        fi
    fi

    if $should_save_state; then
        save_team_state "$team" "$current_version" "$current_skills_file" "$current_agents_file"
    fi

    rm -f "$current_skills_file" "$current_agents_file"
    echo ""
done

# ============================================
# Marketplace Version Consistency Check
# ============================================
print_section_header "Marketplace Version Consistency"

# package.json (OpenCode) and marketplace.json (Claude) are what users see
# when browsing the marketplace. If these don't match plugin.json, users
# won't see the updated version and won't know to upgrade.

for manifest_file in "$SKILLS_DIR/package.json" "$MARKETPLACE_JSON"; do
    manifest_name="$(basename "$(dirname "$manifest_file")")/$(basename "$manifest_file")"
    if [ ! -f "$manifest_file" ]; then
        print_skip "$manifest_name: not found"
        continue
    fi

    print_section "Checking: $manifest_name"

    if ! command -v python3 &>/dev/null; then
        print_warn "python3 not found, skipping"
        continue
    fi

    for team in $TEAMS_TO_TEST; do
        [ -z "$team" ] && continue

        # In incremental mode, skip teams not in the changed list
        if is_incremental_mode && ! should_test_team "$team"; then
            continue
        fi

        plugin_json=$(get_team_plugin_json "$team")
        [ -z "$plugin_json" ] || [ ! -f "$plugin_json" ] && continue

        plugin_version=$(extract_plugin_version "$plugin_json")

        manifest_version=$(python3 <<PYEOF
import json
with open("${manifest_file}") as f:
    data = json.load(f)
for p in data.get("plugins", []):
    if p.get("name") == "${team}":
        print(p.get("version", ""))
        break
PYEOF
)

        if [ -z "$manifest_version" ]; then
            print_warn "$team: not found in $manifest_name"
            continue
        fi

        if [ "$plugin_version" = "$manifest_version" ]; then
            print_pass "$team: version $plugin_version matches"
            ((pass_count++)) || true
        else
            print_fail "$team: version mismatch — plugin.json=$plugin_version, $manifest_name=$manifest_version"
            ((fail_count++)) || true
        fi
    done
done

# ============================================
# Summary
# ============================================
echo "========================================"
echo -e " ${BOLD}Version Care Test Summary${NC}"
echo "========================================"
echo ""
echo "  Total teams: $total_teams"
echo -e "  ${GREEN}Passed:${NC}   $pass_count"
echo -e "  ${RED}Failed:${NC}   $fail_count"
[ $skip_count -gt 0 ] && echo -e "  ${YELLOW}Skipped:${NC}  $skip_count"
echo ""

if [ $fail_count -gt 0 ]; then
    print_status_failed
    echo ""
    echo "Action: Update plugin.json version and re-run to regenerate state."
    exit 1
else
    print_status_passed
    exit 0
fi
