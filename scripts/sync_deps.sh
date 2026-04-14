#!/usr/bin/env bash
#
# sync_deps.sh - Agent 格式转换 + Team 目录 symlink 维护
#
# 架构：
#   - Agents:  ops/agents/*.md (OpenCode) → ops/agents/.claude/*.md (Claude Code)
#              所有 team 共享同一份转换结果
#   - Skills:  team 目录下的 skills/ 为 symlink 指向 ops/skills/
#   - Agents:  team 目录下的 agents/ 为 symlink 指向 ops/agents/.claude/
#
# plugin.json 格式（Claude Code plugin 规范）：
#   {
#     "agents": ["./agents/name.md", ...],
#     "skills": ["./skills/name", ...]
#   }
#
# OpenCode 的 cannbot.js 从同一个 plugin.json 的 agents/skills 路径数组中
# 提取名称，然后从共享池加载。两平台共享一份 plugin.json，无需 deps 字段。
#
# 用法:
#   scripts/sync_deps.sh              # 转换 agents + 创建/更新 symlinks
#   scripts/sync_deps.sh --dry-run    # 预览变更
#   scripts/sync_deps.sh --clean      # 清理旧的完整拷贝（替换为 symlink）

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$SCRIPT_DIR/.."
TEAMS_DIR="$REPO_ROOT/ops/teams"
SRC_AGENTS_DIR="$REPO_ROOT/ops/agents"
SRC_SKILLS_DIR="$REPO_ROOT/ops/skills"
CLAUDE_AGENTS_DIR="$SRC_AGENTS_DIR/.claude"
CONVERT_SCRIPT="$SCRIPT_DIR/convert_agent_frontmatter.py"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

DRY_RUN=false
CLEAN=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run) DRY_RUN=true; shift ;;
        --clean)   CLEAN=true; shift ;;
        --help|-h)
            echo "Usage: $0 [--dry-run] [--clean]"
            echo "  --dry-run    Preview changes without executing"
            echo "  --clean      Replace old full copies with symlinks"
            exit 0 ;;
        *) echo -e "${RED}Unknown argument: $1${NC}" >&2; exit 1 ;;
    esac
done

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

# ── Step 1: Agent conversion ─────────────────────────────────────────────────
# ops/agents/*.md (OpenCode format) → ops/agents/.claude/*.md (Claude Code format)

convert_agents() {
    echo ""
    echo -e "${CYAN}━━━ Agent Conversion (ops/agents/ → ops/agents/.claude/) ━━━${NC}"

    if [[ ! -f "$CONVERT_SCRIPT" ]]; then
        log_error "convert_agent_frontmatter.py not found at $CONVERT_SCRIPT"
        inc error_count
        return 1
    fi

    $DRY_RUN || mkdir -p "$CLAUDE_AGENTS_DIR"

    local agent_count=0
    for src in "$SRC_AGENTS_DIR"/*.md; do
        [[ -f "$src" ]] || continue
        local name dst tmp
        name="$(basename "$src")"
        dst="$CLAUDE_AGENTS_DIR/$name"
        tmp="$(mktemp)"

        if ! python3 "$CONVERT_SCRIPT" --quiet "$src" "$tmp" 2>/dev/null; then
            log_error "Conversion failed: $name"
            rm -f "$tmp"
            inc error_count
            continue
        fi

        if [[ -f "$dst" ]] && diff -q "$tmp" "$dst" &>/dev/null; then
            $DRY_RUN && log_dry "Skip (unchanged): .claude/$name"
            rm -f "$tmp"
            inc skip_count
        elif $DRY_RUN; then
            log_dry "Would convert: $name → .claude/$name"
            rm -f "$tmp"
            inc sync_count
        else
            mv "$tmp" "$dst"
            log_ok "Converted: $name → .claude/$name"
            inc sync_count
        fi
        inc agent_count
    done
    log_info "Agents processed: $agent_count"

    # Remove stale .claude/ files with no matching source
    for dst in "$CLAUDE_AGENTS_DIR"/*.md; do
        [[ -f "$dst" ]] || continue
        local name
        name="$(basename "$dst")"
        if [[ ! -f "$SRC_AGENTS_DIR/$name" ]]; then
            if $DRY_RUN; then
                log_dry "Would remove stale: .claude/$name"
            else
                rm "$dst"
                log_warn "Removed stale: .claude/$name"
            fi
            inc clean_count
        fi
    done
}

# ── Step 2: Create symlinks in team directories ──────────────────────────────
# Read plugin.json agents[]/skills[] arrays, create symlinks:
#   team/agents/name.md → ../../../agents/.claude/name.md
#   team/skills/name    → ../../../skills/name

sync_team_symlinks() {
    local team_dir="$1" team_name="$2"
    local plugin_json="$team_dir/.claude-plugin/plugin.json"

    [[ -f "$plugin_json" ]] || return 0

    echo ""
    echo -e "${CYAN}━━━ $team_name: Symlinks ━━━${NC}"

    # Parse agents and skills from plugin.json
    local agents_json skills_json
    agents_json=$(python3 -c "
import json, os
with open('$plugin_json') as f:
    data = json.load(f)
for p in data.get('agents', []):
    print(os.path.basename(p))
" 2>/dev/null)

    skills_json=$(python3 -c "
import json, os
with open('$plugin_json') as f:
    data = json.load(f)
for p in data.get('skills', []):
    print(os.path.basename(p))
" 2>/dev/null)

    # Agent symlinks
    local agents_dir="$team_dir/agents"
    $DRY_RUN || mkdir -p "$agents_dir"
    local agent_count=0
    while IFS= read -r name; do
        [[ -z "$name" ]] && continue
        local src="../../../agents/.claude/$name"
        local dst="$agents_dir/$name"

        if [[ -L "$dst" ]] && [[ "$(readlink "$dst")" == "$src" ]]; then
            inc skip_count
        elif $DRY_RUN; then
            log_dry "Would symlink: agents/$name → $src"
            inc sync_count
        else
            # Remove old full copy if exists
            [[ -f "$dst" ]] && ! [[ -L "$dst" ]] && rm -f "$dst"
            ln -sfn "$src" "$dst"
            log_ok "Linked: agents/$name"
            inc sync_count
        fi
        inc agent_count
    done <<< "$agents_json"

    # Skill symlinks
    local skills_dir="$team_dir/skills"
    $DRY_RUN || mkdir -p "$skills_dir"
    local skill_count=0
    while IFS= read -r name; do
        [[ -z "$name" ]] && continue
        local src="../../../skills/$name"
        local dst="$skills_dir/$name"

        if [[ -L "$dst" ]] && [[ "$(readlink "$dst")" == "$src" ]]; then
            inc skip_count
        elif $DRY_RUN; then
            log_dry "Would symlink: skills/$name → $src"
            inc sync_count
        else
            # Remove old full copy if exists
            [[ -d "$dst" ]] && ! [[ -L "$dst" ]] && rm -rf "$dst"
            ln -sfn "$src" "$dst"
            log_ok "Linked: skills/$name"
            inc sync_count
        fi
        inc skill_count
    done <<< "$skills_json"

    log_info "Agents: $agent_count, Skills: $skill_count"

    # Clean stale entries: remove symlinks that are no longer in plugin.json
    if $CLEAN; then
        # Clean stale agent symlinks
        for f in "$agents_dir"/*; do
            [[ -e "$f" ]] || [[ -L "$f" ]] || continue
            local bname
            bname="$(basename "$f")"
            if ! echo "$agents_json" | grep -qx "$bname"; then
                if $DRY_RUN; then
                    log_dry "Would remove stale: $team_name/agents/$bname"
                else
                    rm -rf "$f"
                    log_warn "Removed stale: $team_name/agents/$bname"
                fi
                inc clean_count
            fi
        done
        # Clean stale skill symlinks
        for f in "$skills_dir"/*; do
            [[ -e "$f" ]] || [[ -L "$f" ]] || continue
            local bname
            bname="$(basename "$f")"
            if ! echo "$skills_json" | grep -qx "$bname"; then
                if $DRY_RUN; then
                    log_dry "Would remove stale: $team_name/skills/$bname"
                else
                    rm -rf "$f"
                    log_warn "Removed stale: $team_name/skills/$bname"
                fi
                inc clean_count
            fi
        done
        # Clean legacy .opencode/ directory
        if [[ -d "$team_dir/.opencode" ]]; then
            if $DRY_RUN; then
                log_dry "Would remove legacy: $team_name/.opencode/"
            else
                rm -rf "$team_dir/.opencode"
                log_warn "Removed legacy: $team_name/.opencode/"
            fi
            inc clean_count
        fi
    fi
}

# ── Main ──────────────────────────────────────────────────────────────────────

echo "================================================================"
echo "  sync_deps.sh — Agent conversion + Team symlink maintenance"
echo "================================================================"
echo ""
echo "Source agents: $SRC_AGENTS_DIR"
echo "Claude agents: $CLAUDE_AGENTS_DIR"
echo "Source skills: $SRC_SKILLS_DIR"
$DRY_RUN && echo -e "${YELLOW}Mode: DRY RUN${NC}"
$CLEAN && echo -e "${YELLOW}Mode: CLEAN (remove stale entries)${NC}"

if [[ ! -d "$SRC_AGENTS_DIR" ]]; then
    log_error "agents/ directory not found: $SRC_AGENTS_DIR"
    exit 1
fi

# Step 1: Convert all agents to Claude Code format
convert_agents

# Step 2: Create/update symlinks for each team
for team_path in "$TEAMS_DIR"/*/; do
    [[ -d "$team_path" ]] || continue
    team_name="$(basename "$team_path")"
    plugin_json="$team_path/.claude-plugin/plugin.json"
    [[ -f "$plugin_json" ]] && sync_team_symlinks "$team_path" "$team_name"
done

# Summary
echo ""
echo "================================================================"
echo "  Summary"
echo "================================================================"
echo -e "  Synced:  ${GREEN}$sync_count${NC}"
echo -e "  Skipped: $skip_count (unchanged)"
$CLEAN && echo -e "  Cleaned: ${YELLOW}$clean_count${NC}"
[[ $error_count -gt 0 ]] && echo -e "  Errors:  ${RED}$error_count${NC}"
echo "================================================================"

exit $error_count
