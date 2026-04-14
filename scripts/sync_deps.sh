#!/usr/bin/env bash
#
# sync_deps.sh - Agent 格式转换 + Team 目录依赖同步
#
# 架构：
#   - Agents:  ops/agents/*.md (OpenCode) → ops/agents/.claude/*.md (Claude Code)
#              所有 team 共享同一份转换结果
#   - Skills:  team 目录下的 skills/ 为共享池 ops/skills/ 的完整拷贝
#   - Agents:  team 目录下的 agents/ 为 ops/agents/.claude/ 的完整拷贝
#
# 为什么使用完整拷贝而非 symlink：
#   Claude Code plugin install 仅将 team 子目录复制到
#   ~/.claude/plugins/cache/，symlink 指向 ../../../ 在 cache 中会断裂。
#   完整拷贝保证 plugin install 后所有文件可用。
#
# plugin.json 格式（Claude Code plugin 规范）：
#   {
#     "agents": ["./agents/name.md", ...],
#     "skills": ["./skills/name", ...]
#   }
#
# OpenCode 的 cannbot.js 从同一个 plugin.json 的 agents/skills 路径数组中
# 提取名称，然后从共享池加载。两平台共享一份 plugin.json。
#
# 用法:
#   scripts/sync_deps.sh              # 转换 agents + 同步到 team 目录
#   scripts/sync_deps.sh --dry-run    # 预览变更
#   scripts/sync_deps.sh --clean      # 清理过时文件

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
            echo "  --clean      Remove stale files not declared in plugin.json"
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

# ── Step 2: Copy agents/skills to team directories ───────────────────────────
# Read plugin.json agents[]/skills[] arrays, copy real files:
#   ops/agents/.claude/name.md → team/agents/name.md  (full copy)
#   ops/skills/name/           → team/skills/name/     (full copy)

sync_team_deps() {
    local team_dir="$1" team_name="$2"
    local plugin_json="$team_dir/.claude-plugin/plugin.json"

    [[ -f "$plugin_json" ]] || return 0

    echo ""
    echo -e "${CYAN}━━━ $team_name: Sync Dependencies ━━━${NC}"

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

    # ── Agent copies ──
    local agents_dir="$team_dir/agents"
    $DRY_RUN || mkdir -p "$agents_dir"
    local agent_count=0
    while IFS= read -r name; do
        [[ -z "$name" ]] && continue
        local src="$CLAUDE_AGENTS_DIR/$name"
        local dst="$agents_dir/$name"

        # If dst is a symlink, replace with real copy
        if [[ -L "$dst" ]]; then
            if $DRY_RUN; then
                log_dry "Would replace symlink: agents/$name"
            else
                rm -f "$dst"
            fi
        fi

        if [[ ! -f "$src" ]]; then
            log_error "Agent source not found: $src"
            inc error_count
            continue
        fi

        if [[ -f "$dst" ]] && ! [[ -L "$dst" ]] && diff -q "$src" "$dst" &>/dev/null; then
            inc skip_count
        elif $DRY_RUN; then
            log_dry "Would copy: agents/$name"
            inc sync_count
        else
            cp -f "$src" "$dst"
            log_ok "Copied: agents/$name"
            inc sync_count
        fi
        inc agent_count
    done <<< "$agents_json"

    # ── Skill copies ──
    local skills_dir="$team_dir/skills"
    $DRY_RUN || mkdir -p "$skills_dir"
    local skill_count=0
    while IFS= read -r name; do
        [[ -z "$name" ]] && continue
        local src="$SRC_SKILLS_DIR/$name"
        local dst="$skills_dir/$name"

        # If dst is a symlink, replace with real copy
        if [[ -L "$dst" ]]; then
            if $DRY_RUN; then
                log_dry "Would replace symlink: skills/$name"
            else
                rm -f "$dst"
            fi
        fi

        if [[ ! -d "$src" ]]; then
            log_error "Skill source not found: $src"
            inc error_count
            continue
        fi

        # Use rsync-like logic: compare and copy only if changed
        if [[ -d "$dst" ]] && ! [[ -L "$dst" ]] && diff -rq "$src" "$dst" &>/dev/null; then
            inc skip_count
        elif $DRY_RUN; then
            log_dry "Would copy: skills/$name"
            inc sync_count
        else
            rm -rf "$dst"
            cp -r "$src" "$dst"
            log_ok "Copied: skills/$name"
            inc sync_count
        fi
        inc skill_count
    done <<< "$skills_json"

    log_info "Agents: $agent_count, Skills: $skill_count"

    # Clean stale entries: remove files/dirs not declared in plugin.json
    if $CLEAN; then
        # Clean stale agents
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
        # Clean stale skills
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
echo "  sync_deps.sh — Agent conversion + Team dependency sync"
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

# Step 2: Copy agents/skills to each team directory
for team_path in "$TEAMS_DIR"/*/; do
    [[ -d "$team_path" ]] || continue
    team_name="$(basename "$team_path")"
    plugin_json="$team_path/.claude-plugin/plugin.json"
    [[ -f "$plugin_json" ]] && sync_team_deps "$team_path" "$team_name"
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
