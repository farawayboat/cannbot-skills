#!/usr/bin/env bash
#
# sync_deps.sh - 从 ops/skills/ 和 ops/agents/ 同步依赖到各 team 目录
#
# 依赖声明位于 ops/teams/<team>/.claude-plugin/plugin.json 的 deps 字段:
#   "deps": {
#     "agents": ["agent-name-1", ...],
#     "skills": ["skill-name-1", ...]
#   }
#
# 双平台输出：
#   - Claude Code: agents/{name}.md（frontmatter 转换，丢弃 mode/skills/permission）
#   - OpenCode:    .opencode/agents/{name}/{name}.md（保持原始 OpenCode frontmatter）
#   - Skills:      两平台共享同一份，格式兼容
#
# 用法:
#   scripts/sync_deps.sh              # 同步所有 teams
#   scripts/sync_deps.sh <team-name>  # 只同步指定 team
#   scripts/sync_deps.sh --dry-run    # 预览变更，不实际执行
#   scripts/sync_deps.sh --clean      # 同步前清理 team 中已移除的依赖

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$SCRIPT_DIR/.."
TEAMS_DIR="$REPO_ROOT/ops/teams"
SRC_AGENTS_DIR="$REPO_ROOT/ops/agents"
SRC_SKILLS_DIR="$REPO_ROOT/ops/skills"
CONVERT_SCRIPT="$SCRIPT_DIR/convert_agent_frontmatter.py"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

DRY_RUN=false
CLEAN=false
TARGET_TEAM=""

# Parse arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        --clean)
            CLEAN=true
            shift
            ;;
        --help|-h)
            echo "Usage: $0 [--dry-run] [--clean] [<team-name>]"
            echo ""
            echo "Options:"
            echo "  --dry-run    Preview changes without executing"
            echo "  --clean      Remove deps no longer declared in plugin.json"
            echo "  <team-name>  Only sync the specified team"
            exit 0
            ;;
        *)
            TARGET_TEAM="$1"
            shift
            ;;
    esac
done

# Check jq availability, fallback to python json parser
if command -v jq &>/dev/null; then
    parse_json_array() {
        local file="$1" path="$2"
        jq -r "$path // [] | .[]" "$file" 2>/dev/null
    }
elif command -v python3 &>/dev/null; then
    parse_json_array() {
        local file="$1" path="$2"
        python3 -c "
import json, sys
with open('$file') as f:
    data = json.load(f)
keys = '$path'.strip('.').split('.')
for k in keys:
    data = data.get(k, [])
for item in (data if isinstance(data, list) else []):
    print(item)
" 2>/dev/null
    }
else
    echo -e "${RED}Error: jq or python3 is required${NC}" >&2
    exit 1
fi

log_info()  { echo -e "${CYAN}[INFO]${NC}  $*"; }
log_ok()    { echo -e "${GREEN}[OK]${NC}    $*"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }
log_dry()   { echo -e "${YELLOW}[DRY]${NC}   $*"; }

sync_count=0
skip_count=0
error_count=0
clean_count=0

inc() { eval "$1=\$(( $1 + 1 ))"; }

sync_dir() {
    local src="$1" dst="$2" label="$3"

    if [[ ! -d "$src" ]]; then
        log_error "Source not found: $src"
        inc error_count
        return 1
    fi

    if $DRY_RUN; then
        if [[ -d "$dst" ]]; then
            # Check if contents differ
            if diff -rq "$src" "$dst" &>/dev/null; then
                log_dry "Skip (unchanged): $label"
                inc skip_count
            else
                log_dry "Would update: $label"
                inc sync_count
            fi
        else
            log_dry "Would create: $label"
            inc sync_count
        fi
        return 0
    fi

    mkdir -p "$(dirname "$dst")"

    if [[ -d "$dst" ]] && diff -rq "$src" "$dst" &>/dev/null; then
        inc skip_count
        return 0
    fi

    rm -rf "$dst"
    cp -r "$src" "$dst"
    log_ok "Synced: $label"
    inc sync_count
}

sync_file() {
    local src="$1" dst="$2" label="$3"

    if [[ ! -f "$src" ]]; then
        log_error "Source not found: $src"
        inc error_count
        return 1
    fi

    if $DRY_RUN; then
        if [[ -f "$dst" ]] && diff -q "$src" "$dst" &>/dev/null; then
            log_dry "Skip (unchanged): $label"
            inc skip_count
        else
            log_dry "Would sync: $label"
            inc sync_count
        fi
        return 0
    fi

    mkdir -p "$(dirname "$dst")"

    if [[ -f "$dst" ]] && diff -q "$src" "$dst" &>/dev/null; then
        inc skip_count
        return 0
    fi

    cp "$src" "$dst"
    log_ok "Synced: $label"
    inc sync_count
}

# Sync an agent .md file with frontmatter conversion.
# OpenCode format (mode/skills/permission) -> Claude Code format (name/description/model).
sync_agent_file() {
    local src="$1" dst="$2" label="$3"

    if [[ ! -f "$src" ]]; then
        log_error "Source not found: $src"
        inc error_count
        return 1
    fi

    if [[ ! -f "$CONVERT_SCRIPT" ]]; then
        log_error "convert_agent_frontmatter.py not found at $CONVERT_SCRIPT"
        inc error_count
        return 1
    fi

    # Convert to a temp file first, then compare/replace
    local tmp
    tmp="$(mktemp)"
    if ! python3 "$CONVERT_SCRIPT" --quiet "$src" "$tmp" 2>/dev/null; then
        log_error "Frontmatter conversion failed: $label"
        rm -f "$tmp"
        inc error_count
        return 1
    fi

    if $DRY_RUN; then
        if [[ -f "$dst" ]] && diff -q "$tmp" "$dst" &>/dev/null; then
            log_dry "Skip (unchanged): $label"
            inc skip_count
        elif [[ -f "$dst" ]]; then
            log_dry "Would convert+update: $label"
            inc sync_count
        else
            log_dry "Would convert+create: $label"
            inc sync_count
        fi
        rm -f "$tmp"
        return 0
    fi

    mkdir -p "$(dirname "$dst")"

    if [[ -f "$dst" ]] && diff -q "$tmp" "$dst" &>/dev/null; then
        rm -f "$tmp"
        inc skip_count
        return 0
    fi

    mv "$tmp" "$dst"
    log_ok "Converted + synced: $label"
    inc sync_count
}

# Sync an agent .md file for OpenCode (preserve original frontmatter, flat layout).
# OpenCode: .opencode/agents/{name}.md
sync_agent_opencode() {
    local src="$1" dst="$2" label="$3"

    if [[ ! -f "$src" ]]; then
        # Source error already reported by sync_agent_file, skip silently
        return 0
    fi

    if $DRY_RUN; then
        if [[ -f "$dst" ]] && diff -q "$src" "$dst" &>/dev/null; then
            log_dry "Skip (unchanged): $label"
            inc skip_count
        elif [[ -f "$dst" ]]; then
            log_dry "Would update: $label"
            inc sync_count
        else
            log_dry "Would create: $label"
            inc sync_count
        fi
        return 0
    fi

    mkdir -p "$(dirname "$dst")"

    if [[ -f "$dst" ]] && diff -q "$src" "$dst" &>/dev/null; then
        inc skip_count
        return 0
    fi

    cp "$src" "$dst"
    log_ok "Synced (OpenCode): $label"
    inc sync_count
}

clean_stale() {
    local team_dir="$1" team_name="$2" declared_agents="$3" declared_skills="$4"

    # Clean stale Claude Code agents
    local agents_dir="$team_dir/agents"
    if [[ -d "$agents_dir" ]]; then
        for f in "$agents_dir"/*.md; do
            [[ -f "$f" ]] || continue
            local basename
            basename="$(basename "$f" .md)"
            if ! echo "$declared_agents" | grep -qx "$basename"; then
                if $DRY_RUN; then
                    log_dry "Would remove stale agent: $team_name/agents/$basename.md"
                else
                    rm "$f"
                    log_warn "Removed stale agent: $team_name/agents/$basename.md"
                fi
                inc clean_count
            fi
        done
    fi

    # Clean stale OpenCode agents (.opencode/agents/{name}.md flat files)
    local oc_agents_dir="$team_dir/.opencode/agents"
    if [[ -d "$oc_agents_dir" ]]; then
        for f in "$oc_agents_dir"/*.md; do
            [[ -f "$f" ]] || continue
            local basename
            basename="$(basename "$f" .md)"
            if ! echo "$declared_agents" | grep -qx "$basename"; then
                if $DRY_RUN; then
                    log_dry "Would remove stale OpenCode agent: $team_name/.opencode/agents/$basename.md"
                else
                    rm "$f"
                    log_warn "Removed stale OpenCode agent: $team_name/.opencode/agents/$basename.md"
                fi
                inc clean_count
            fi
        done
        # Also clean leftover subdirectories from old layout
        for d in "$oc_agents_dir"/*/; do
            [[ -d "$d" ]] || continue
            local dirname
            dirname="$(basename "$d")"
            if $DRY_RUN; then
                log_dry "Would remove legacy OpenCode agent dir: $team_name/.opencode/agents/$dirname/"
            else
                rm -rf "$d"
                log_warn "Removed legacy OpenCode agent dir: $team_name/.opencode/agents/$dirname/"
            fi
            inc clean_count
        done
    fi

    # Clean stale skills
    local skills_dir="$team_dir/skills"
    if [[ -d "$skills_dir" ]]; then
        for d in "$skills_dir"/*/; do
            [[ -d "$d" ]] || continue
            local dirname
            dirname="$(basename "$d")"
            if ! echo "$declared_skills" | grep -qx "$dirname"; then
                if $DRY_RUN; then
                    log_dry "Would remove stale skill: $team_name/skills/$dirname/"
                else
                    rm -rf "$d"
                    log_warn "Removed stale skill: $team_name/skills/$dirname/"
                fi
                inc clean_count
            fi
        done
    fi
}

# Update plugin.json: ensure agents[] and skills[] fields are explicit file/directory lists.
# - agents: explicit file path array (e.g., ["./agents/name.md"])
# - skills: explicit directory path array (e.g., ["./skills/skill-name", ...])
update_plugin_json() {
    local team_dir="$1" team_name="$2"
    local plugin_json="$team_dir/.claude-plugin/plugin.json"

    [[ -f "$plugin_json" ]] || return 0

    # Build agent file list
    local agents_dir="$team_dir/agents"
    local agent_files=""
    if [[ -d "$agents_dir" ]]; then
        for f in "$agents_dir"/*.md; do
            [[ -f "$f" ]] || continue
            local name
            name="$(basename "$f")"
            if [[ -n "$agent_files" ]]; then
                agent_files="$agent_files, \"./agents/$name\""
            else
                agent_files="\"./agents/$name\""
            fi
        done
    fi

    # Build skill directory list
    local skills_dir="$team_dir/skills"
    local skill_dirs=""
    if [[ -d "$skills_dir" ]]; then
        for d in "$skills_dir"/*/; do
            [[ -d "$d" ]] || continue
            local dirname
            dirname="$(basename "$d")"
            if [[ -n "$skill_dirs" ]]; then
                skill_dirs="$skill_dirs, \"./skills/$dirname\""
            else
                skill_dirs="\"./skills/$dirname\""
            fi
        done
    fi

    if $DRY_RUN; then
        log_dry "Would update plugin.json agents/skills fields: $team_name"
        return 0
    fi

    # Use python3 to update JSON (preserves formatting and other fields)
    python3 -c "
import json, sys

with open('$plugin_json', 'r') as f:
    data = json.load(f)

changed = False

# Update agents field: explicit file paths array
agent_files = [$agent_files]
if data.get('agents') != agent_files:
    data['agents'] = agent_files
    changed = True

# Update skills field: explicit directory paths array
skill_dirs = [$skill_dirs]
if data.get('skills') != skill_dirs:
    data['skills'] = skill_dirs
    changed = True

if changed:
    with open('$plugin_json', 'w') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write('\n')
    print('updated')
else:
    print('unchanged')
" 2>/dev/null
    local result=$?
    if [[ $result -eq 0 ]]; then
        log_ok "Updated plugin.json: $team_name"
    else
        log_error "Failed to update plugin.json: $team_name"
        inc error_count
    fi
}

sync_team() {
    local team_dir="$1"
    local team_name
    team_name="$(basename "$team_dir")"

    local plugin_json="$team_dir/.claude-plugin/plugin.json"
    if [[ ! -f "$plugin_json" ]]; then
        log_warn "No plugin.json for team '$team_name', skipping"
        return
    fi

    # Read deps
    local agents skills
    agents="$(parse_json_array "$plugin_json" ".deps.agents")"
    skills="$(parse_json_array "$plugin_json" ".deps.skills")"

    if [[ -z "$agents" && -z "$skills" ]]; then
        log_warn "No deps declared in $team_name/plugin.json, skipping"
        return
    fi

    echo ""
    echo -e "${CYAN}━━━ $team_name ━━━${NC}"

    # Clean stale deps if --clean
    if $CLEAN; then
        clean_stale "$team_dir" "$team_name" "$agents" "$skills"
    fi

    # Sync agents (dual output: Claude Code + OpenCode)
    if [[ -n "$agents" ]]; then
        local agent_count=0
        while IFS= read -r agent; do
            [[ -z "$agent" ]] && continue
            # Claude Code: agents/{name}.md (converted frontmatter)
            sync_agent_file \
                "$SRC_AGENTS_DIR/$agent.md" \
                "$team_dir/agents/$agent.md" \
                "$team_name/agents/$agent.md"
            # OpenCode: .opencode/agents/{name}.md (original frontmatter, flat)
            sync_agent_opencode \
                "$SRC_AGENTS_DIR/$agent.md" \
                "$team_dir/.opencode/agents/$agent.md" \
                "$team_name/.opencode/agents/$agent.md"
            inc agent_count
        done <<< "$agents"
        log_info "Agents declared: $agent_count (x2 platforms)"
    fi

    # Sync skills
    if [[ -n "$skills" ]]; then
        local skill_count=0
        while IFS= read -r skill; do
            [[ -z "$skill" ]] && continue
            sync_dir \
                "$SRC_SKILLS_DIR/$skill" \
                "$team_dir/skills/$skill" \
                "$team_name/skills/$skill/"
            inc skill_count
        done <<< "$skills"
        log_info "Skills declared: $skill_count"
    fi

    # Update plugin.json to match Claude Code schema
    update_plugin_json "$team_dir" "$team_name"
}

# Main
echo "================================================================"
echo "  sync_deps.sh — Top-level → Teams dependency sync"
echo "================================================================"
echo ""
echo "Source agents: $SRC_AGENTS_DIR"
echo "Source skills: $SRC_SKILLS_DIR"
$DRY_RUN && echo -e "${YELLOW}Mode: DRY RUN (no changes will be made)${NC}"
$CLEAN && echo -e "${YELLOW}Mode: CLEAN (stale deps will be removed)${NC}"

if [[ ! -d "$SRC_AGENTS_DIR" ]]; then
    log_error "Top-level agents/ directory not found: $SRC_AGENTS_DIR"
    exit 1
fi
if [[ ! -d "$SRC_SKILLS_DIR" ]]; then
    log_error "Top-level skills/ directory not found: $SRC_SKILLS_DIR"
    exit 1
fi

if [[ -n "$TARGET_TEAM" ]]; then
    team_path="$TEAMS_DIR/$TARGET_TEAM"
    if [[ ! -d "$team_path" ]]; then
        log_error "Team not found: $TARGET_TEAM"
        exit 1
    fi
    sync_team "$team_path"
else
    for team_path in "$TEAMS_DIR"/*/; do
        [[ -d "$team_path" ]] || continue
        sync_team "$team_path"
    done
fi

# Summary
echo ""
echo "================================================================"
echo "  Summary"
echo "================================================================"
echo -e "  Synced:  ${GREEN}$sync_count${NC}"
echo -e "  Skipped: $skip_count (unchanged)"
$CLEAN && echo -e "  Cleaned: ${YELLOW}$clean_count${NC}"
if [[ $error_count -gt 0 ]]; then
    echo -e "  Errors:  ${RED}$error_count${NC}"
fi
echo "================================================================"

exit $error_count
