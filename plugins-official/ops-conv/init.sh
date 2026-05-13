# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

set -e

# --- Color & output helpers ---
if [ -t 1 ]; then
  GREEN='\033[0;32m'; YELLOW='\033[0;33m'; RED='\033[0;31m'
  CYAN='\033[0;36m'; BOLD='\033[1m'; DIM='\033[2m'; NC='\033[0m'
else
  GREEN=''; YELLOW=''; RED=''; CYAN=''; BOLD=''; DIM=''; NC=''
fi

ok()   { echo -e "  ${DIM}${GREEN}v${NC}${DIM} $*${NC}"; }
warn() { echo -e "  ${YELLOW}!${NC}${DIM} $*${NC}"; }
err()  { echo -e "  ${RED}x${NC}${DIM} $*${NC}"; }
info() { echo -e "  ${DIM}${CYAN}->${NC}${DIM} $*${NC}"; }
step() { echo -e "${DIM}$*${NC}"; }

BRAND="cannbot"
VERSION="1.0.0"

# --- Team-specific filters ---
# Only link agents matching this glob pattern (kernel dev agents)
INCLUDED_AGENT_PATTERN="ascendc-kernel-*"
# Skip pypto-* skills (different paradigm) and registry-to-direct migration skill
EXCLUDED_SKILL_PATTERN="pypto-*"
EXTRA_EXCLUDED_SKILLS="ascendc-custom-op-template ascendc-registry-invoke-to-direct-invoke"

show_banner() {
  echo ""
  echo -e "${CYAN}"
  cat << 'BANNER'
   ____    _    _   _ _   _ ____        _        ____
  / ___|  / \  | \ | | \ | | __ )  ___ | |_     / ___|___  _ ____   __
 | |     / _ \ |  \| |  \| |  _ \ / _ \| __|   | |   / _ \| '_ \ \ / /
 | |___ / ___ \| |\  | |\  | |_) | (_) | |_    | |__| (_) | | | \ V /
  \____/_/   \_\_| \_|_| \_|____/ \___/ \__|    \____\___/|_| |_|\_/
BANNER
  echo -e "${NC}"
  echo -e "  ${BOLD}Ascend C Convolution Operator Dev Team${NC}"
  echo ""
}

show_help() {
    cat << EOF
CANNBot - Ascend C Convolution Operator Development Environment Installer

Usage: init.sh [level] [tool]

Arguments:
  level   - Installation level: "project" (default) or "global"
  tool    - Target tool: "opencode" (default) or "claude"

Options:
  --help  - Show this help message

Examples:
  init.sh                      # Project-level, OpenCode
  init.sh project opencode     # Project-level, OpenCode
  init.sh global claude        # Global-level, Claude Code
  init.sh project claude       # Project-level, Claude Code

Installation paths (CANNBot brand):
  OpenCode: .opencode/{skills,agents}/  (auto-discovered)
  Claude:   .claude/{skills,agents}/    (symlinks -> ../../agents/, ../../skills/)

After installation, launch directly:
  OpenCode: opencode
  Claude:   claude
EOF
}

LEVEL="project"
TOOL="opencode"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR"
# ops/teams/ops-conv -> ops/
ASCEND_AGENT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

for arg in "$@"; do
    case "$arg" in
        --help)            show_help; exit 0 ;;
        global|project)    LEVEL="$arg" ;;
        opencode|claude)   TOOL="$arg" ;;
        *)  echo "Error: Unknown argument '$arg'. Valid: global, project, opencode, claude, --help."
            exit 1 ;;
    esac
done

# Project-level installs to the caller's working directory, not the script's directory.
if [ "$LEVEL" = "project" ]; then
    PROJECT_BASE="$(pwd)"
else
    PROJECT_BASE="$HOME"
fi

# Determine config root directory
if [ "$LEVEL" = "global" ]; then
    if [ "$TOOL" = "opencode" ]; then
        CONFIG_ROOT="$HOME/.config/opencode"
    else
        CONFIG_ROOT="$HOME/.claude"
    fi
else
    if [ "$TOOL" = "opencode" ]; then
        CONFIG_ROOT="$PROJECT_BASE/.opencode"
    else
        CONFIG_ROOT="$PROJECT_BASE/.claude"
    fi
fi

CANNBOT_DIR="$CONFIG_ROOT"

# Clean up legacy cannbot subdirectory from previous installations
if [ -e "$CONFIG_ROOT/$BRAND" ] || [ -L "$CONFIG_ROOT/$BRAND" ]; then
    rm -rf "$CONFIG_ROOT/$BRAND"
fi
# OpenCode: also clean legacy teams link
if [ "$TOOL" = "opencode" ] && [ -L "$CONFIG_ROOT/teams" ]; then
    rm -f "$CONFIG_ROOT/teams"
fi

show_banner
echo "  Tool:      $TOOL"
echo "  Level:     $LEVEL"
echo "  Path:      $CONFIG_ROOT"
echo ""

# Helper: return 0 if skill name is excluded
is_skill_excluded() {
    local name="$1"
    # shellcheck disable=SC2053
    [[ "$name" == $EXCLUDED_SKILL_PATTERN ]] && return 0
    local extra
    for extra in $EXTRA_EXCLUDED_SKILLS; do
        [ "$name" = "$extra" ] && return 0
    done
    return 1
}

# --- Step 1: Create directory symlinks ---
step "[1/5] Setting up CANNBot directory..."
mkdir -p "$CANNBOT_DIR"

step1_summary=""
step1_warns=""
if [ "$TOOL" = "opencode" ]; then
    # OpenCode: per-skill symlinks (shared skills + team-local skills)
    mkdir -p "$CANNBOT_DIR/skills"
    skill_count=0
    # Shared skills from ops/ (filtered)
    for skill_dir in "$ASCEND_AGENT_ROOT/ops"/*/; do
        [ -d "$skill_dir" ] || continue
        name=$(basename "$skill_dir")
        is_skill_excluded "$name" && continue
        target="$CANNBOT_DIR/skills/$name"
        [ -e "$target" ] || [ -L "$target" ] && rm -rf "$target"
        ln -sfn "$(realpath "$skill_dir")" "$target"
        skill_count=$((skill_count + 1))
    done
    # Team-local skills (real directories, not symlinks) override / extend
    if [ -d "$SCRIPT_DIR/skills" ]; then
        for skill_dir in "$SCRIPT_DIR/skills"/*/; do
            [ -d "$skill_dir" ] || continue
            name=$(basename "$skill_dir")
            target="$CANNBOT_DIR/skills/$name"
            [ -e "$target" ] || [ -L "$target" ] && rm -rf "$target"
            ln -sfn "$(realpath "$skill_dir")" "$target"
            skill_count=$((skill_count + 1))
        done
    fi
    step1_summary="skills(${skill_count}) "

    # OpenCode: per-agent symlinks (whitelist filtered)
    mkdir -p "$CANNBOT_DIR/agents"
    agent_count=0
    for agent_file in "$ASCEND_AGENT_ROOT/agents"/*.md; do
        [ -f "$agent_file" ] || continue
        name=$(basename "$agent_file")
        base="${name%.md}"
        # shellcheck disable=SC2053
        [[ "$base" != $INCLUDED_AGENT_PATTERN ]] && continue
        target="$CANNBOT_DIR/agents/$name"
        [ -e "$target" ] || [ -L "$target" ] && rm -rf "$target"
        ln -sfn "$(realpath "$agent_file")" "$target"
        agent_count=$((agent_count + 1))
    done
    step1_summary="${step1_summary}agents(${agent_count})"
    ok "Linked: $step1_summary"
else
    # Claude: create directories (per-item symlinks handled in Step 3)
    mkdir -p "$CONFIG_ROOT/skills" "$CONFIG_ROOT/agents"
    ok "Prepared: skills/, agents/"
fi
[ -n "$step1_warns" ] && echo -e "$step1_warns"
echo ""

# --- Step 2: Install config file (AGENTS.md / CLAUDE.md) ---
step "[2/5] Installing configuration..."
mkdir -p "$CONFIG_ROOT"

if [ "$TOOL" = "opencode" ]; then
    ln -sf "$PROJECT_ROOT/AGENTS.md" "$CONFIG_ROOT/AGENTS.md"
    ok "AGENTS.md"
else
    ln -sf "$PROJECT_ROOT/AGENTS.md" "$CONFIG_ROOT/CLAUDE.md"
    ok "CLAUDE.md"
fi
echo ""

# --- Step 3: Configure tool discovery (Claude only) ---
step "[3/5] Configuring tool discovery..."

link_count=0
agent_link_count=0
if [ "$TOOL" = "opencode" ]; then
    ok "Auto-scan: skills/, agents/"
else
    SKILLS_SRC="$ASCEND_AGENT_ROOT/ops"
    DISCOVERY="$CONFIG_ROOT/skills"

    # Pre-clean existing skill symlinks
    for skill_dir in "$SKILLS_SRC"/*/; do
        [ -d "$skill_dir" ] || continue
        name=$(basename "$skill_dir")
        target="$DISCOVERY/$name"
        [ -e "$target" ] || [ -L "$target" ] && rm -rf "$target"
    done

    for skill_dir in "$SKILLS_SRC"/*/; do
        [ -d "$skill_dir" ] || continue
        name=$(basename "$skill_dir")
        is_skill_excluded "$name" && continue
        target="$DISCOVERY/$name"
        ln -sfn "$(realpath "$skill_dir")" "$target"
        link_count=$((link_count + 1))
    done

    # Team-local skills
    if [ -d "$SCRIPT_DIR/skills" ]; then
        for skill_dir in "$SCRIPT_DIR/skills"/*/; do
            [ -d "$skill_dir" ] || continue
            name=$(basename "$skill_dir")
            target="$DISCOVERY/$name"
            [ -e "$target" ] || [ -L "$target" ] && rm -rf "$target"
            ln -sfn "$(realpath "$skill_dir")" "$target"
            link_count=$((link_count + 1))
        done
    fi

    # Clean broken symlinks
    for link in "$DISCOVERY"/*/; do
        link="${link%/}"
        [ -L "$link" ] && [ ! -e "$link" ] && rm "$link"
    done

    ok "Skills: $link_count discovery symlinks"

    AGENTS_SRC="$ASCEND_AGENT_ROOT/agents"
    AGENT_DISCOVERY="$CONFIG_ROOT/agents"

    for agent_file in "$AGENTS_SRC"/*.md; do
        [ -f "$agent_file" ] || continue
        name=$(basename "$agent_file")
        target="$AGENT_DISCOVERY/$name"
        [ -e "$target" ] || [ -L "$target" ] && rm -rf "$target"
    done

    for agent_file in "$AGENTS_SRC"/*.md; do
        [ -f "$agent_file" ] || continue
        name=$(basename "$agent_file")
        base="${name%.md}"
        # shellcheck disable=SC2053
        [[ "$base" != $INCLUDED_AGENT_PATTERN ]] && continue
        target="$AGENT_DISCOVERY/$name"
        ln -sfn "$(realpath "$agent_file")" "$target"
        agent_link_count=$((agent_link_count + 1))
    done

    for link in "$AGENT_DISCOVERY"/*.md; do
        [ -L "$link" ] && [ ! -e "$link" ] && rm "$link"
    done

    ok "Agents: $agent_link_count discovery symlinks"
fi
echo ""

# --- Step 4: Setup asc-devkit ---
step "[4/5] Setting up asc-devkit..."
ASC_DEVKIT_DIR="$SCRIPT_DIR/asc-devkit"

if [ -d "$ASC_DEVKIT_DIR" ]; then
    cd "$ASC_DEVKIT_DIR"
    git checkout . 2>/dev/null || true
    git pull --quiet 2>/dev/null || warn "git pull failed, using existing version"
    cd "$SCRIPT_DIR"
    ok "asc-devkit updated"
else
    git clone --quiet https://gitcode.com/cann/asc-devkit.git "$ASC_DEVKIT_DIR" 2>/dev/null || warn "git clone failed, skipping asc-devkit"
    [ -d "$ASC_DEVKIT_DIR" ] && ok "asc-devkit cloned"
fi

if [ -d "$ASC_DEVKIT_DIR" ]; then
    python3 "$ASCEND_AGENT_ROOT/ops/ascendc-docs-search/scripts/clean_markdown.py" --dir "$ASC_DEVKIT_DIR" --no-backup --quiet > /dev/null 2>&1 || warn "markdown cleanup failed"
fi

# For global mode: also symlink asc-devkit into CONFIG_ROOT so it can be discovered
# from any working directory (not just the plugin directory)
if [ "$LEVEL" = "global" ] && [ -d "$ASC_DEVKIT_DIR" ]; then
    ln -sfn "$(realpath "$ASC_DEVKIT_DIR")" "$CONFIG_ROOT/asc-devkit"
    ok "asc-devkit -> $CONFIG_ROOT/"
fi
echo ""

# --- Step 5: Generate brand manifest & health check ---
MANIFEST="$CONFIG_ROOT/cannbot-manifest.json"

build_json_array() {
    # Emit a JSON array from a list of names (one per line on stdin).
    # Pure shell — no python3 dependency, safer on Windows Git Bash.
    local first=1
    printf '['
    while IFS= read -r name; do
        [ -z "$name" ] && continue
        # Escape backslash and double-quote for JSON
        name="${name//\\/\\\\}"
        name="${name//\"/\\\"}"
        if [ $first -eq 1 ]; then
            first=0
            printf '"%s"' "$name"
        else
            printf ',"%s"' "$name"
        fi
    done
    printf ']'
}

SKILLS_JSON="[]"
if [ -d "$CANNBOT_DIR/skills" ]; then
  SKILLS_JSON=$(ls -d "$CANNBOT_DIR/skills"/*/ 2>/dev/null | while IFS= read -r d; do
    basename "$d"
  done | build_json_array)
fi

AGENTS_JSON="[]"
if [ -d "$CANNBOT_DIR/agents" ]; then
  AGENTS_JSON=$(ls "$CANNBOT_DIR/agents"/*.md 2>/dev/null | while IFS= read -r f; do
    basename "$f"
  done | build_json_array)
fi

cat > "$MANIFEST" << MANIFEST_EOF
{
  "brand": "CANNBot",
  "version": "$VERSION",
  "team": "$(basename "$SCRIPT_DIR")",
  "level": "$LEVEL",
  "tool": "$TOOL",
  "installed_skills": $SKILLS_JSON,
  "installed_agents": $AGENTS_JSON,
  "brand_dir": "$CONFIG_ROOT",
  "install_time": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
MANIFEST_EOF

step "[5/5] Running health check..."
health_ok=true
health_errors=""

for sub in skills agents; do
  target="$CANNBOT_DIR/$sub"
  if [ -d "$target" ]; then
    if [ "$sub" = "agents" ]; then
      count=$(ls "$target"/*.md 2>/dev/null | wc -l)
    else
      count=$(ls -d "$target"/*/ 2>/dev/null | wc -l)
    fi
    [ "$count" -eq 0 ] && { health_errors="${health_errors}\n  ${YELLOW}!${NC} $sub/ is empty"; }
  else
    health_errors="${health_errors}\n  ${RED}x${NC} $sub/ missing"
    health_ok=false
  fi
done

# Check asc-devkit
if [ ! -d "$ASC_DEVKIT_DIR" ]; then
  health_errors="${health_errors}\n  ${YELLOW}!${NC} asc-devkit not available"
fi
# Check global asc-devkit symlink
if [ "$LEVEL" = "global" ] && [ ! -d "$CONFIG_ROOT/asc-devkit" ]; then
  health_errors="${health_errors}\n  ${YELLOW}!${NC} asc-devkit symlink missing in $CONFIG_ROOT"
fi

if [ "$TOOL" = "opencode" ]; then
  [ -f "$CONFIG_ROOT/AGENTS.md" ] || { health_errors="${health_errors}\n  ${RED}x${NC} AGENTS.md missing"; health_ok=false; }
else
  [ -f "$CONFIG_ROOT/CLAUDE.md" ] || { health_errors="${health_errors}\n  ${RED}x${NC} CLAUDE.md missing"; health_ok=false; }
fi

[ -f "$MANIFEST" ] || { health_errors="${health_errors}\n  ${RED}x${NC} Manifest generation failed"; health_ok=false; }

if [ "$health_ok" = true ] && [ -z "$health_errors" ]; then
  ok "All checks passed"
else
  echo -e "$health_errors"
  [ "$health_ok" = true ] && warn "Some warnings, see above" || err "Some checks failed, see above"
fi

echo ""
echo -e "  ${GREEN}${BOLD}CANNBot (ops-conv) installed successfully!${NC}"
echo ""
echo -e "  ${BOLD}Quick Start:${NC}"
if [ "$TOOL" = "opencode" ]; then
  echo -e "  ${CYAN}1.${NC} Launch CLI: ${GREEN}opencode${NC}"
  echo -e "  ${CYAN}2.${NC} Try: ${GREEN}${BOLD}帮我为 Conv3dBackpropInputV2 新增一组 padding=VALID 的 Tiling UT 用例${NC}"
else
  echo -e "  ${CYAN}1.${NC} Launch CLI: ${GREEN}claude${NC}"
  echo -e "  ${CYAN}2.${NC} Try: ${GREEN}${BOLD}帮我为 Conv3dBackpropInputV2 新增一组 padding=VALID 的 Tiling UT 用例${NC}"
fi
echo ""
