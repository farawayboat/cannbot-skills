#!/usr/bin/env bash
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# triton-op-generator plugin installer.
# Reference layout: cannbot-skills/plugins-official/ops-direct-invoke/init.sh
# ----------------------------------------------------------------------------------------------------------

set -e

# --- Color & output helpers ---
if [ -t 1 ]; then
  GREEN='\033[0;32m'; YELLOW='\033[0;33m'; RED='\033[0;31m'
  CYAN='\033[0;36m'; BOLD='\033[1m'; DIM='\033[2m'; NC='\033[0m'
else
  GREEN=''; YELLOW=''; RED=''; CYAN=''; BOLD=''; DIM=''; NC=''
fi

ok()   { echo -e "  ${DIM}${GREEN}✓${NC}${DIM} $*${NC}"; }
warn() { echo -e "  ${YELLOW}⚠${NC}${DIM} $*${NC}"; }
err()  { echo -e "  ${RED}✗${NC}${DIM} $*${NC}"; }
info() { echo -e "  ${DIM}${CYAN}→${NC}${DIM} $*${NC}"; }
step() { echo -e "${DIM}$*${NC}"; }

BRAND="triton-op-generator"
VERSION="1.0.0"

# --- Plugin-specific filters ---
# Skill whitelist (space-separated list) - all skills bundled with this plugin
INCLUDED_SKILLS="triton-task-extractor triton-op-designer triton-op-generator triton-op-verifier triton-latency-optimizer"
# Agent whitelist (shell pattern)
INCLUDED_AGENT_PATTERN="triton-op-generator*"

show_banner() {
  echo ""
  echo -e "${CYAN}"
  cat << 'BANNER'
   ____    _    _   _ _   _         ____        _
  / ___|  / \  | \ | | \ | |       | __ )  ___ | |_
 | |     / _ \ |  \| |  \| |       |  _ \ / _ \| __|
 | |___ / ___ \| |\  | |\  |       | |_) | (_) | |_
  \____/_/   \_\_| \_|_| \_|       |____/ \___/ \__|
BANNER
  echo -e "${NC}"
  echo -e "  ${BOLD}Triton-Ascend Operator Code Generation Team${NC}"
  echo ""
}

show_help() {
    cat << EOF
Triton-Op-Generator - Plugin Installer

Usage: install.sh [level] [tool]

Arguments:
  level   - Installation level: "project" (default) or "global"
  tool    - Target tool: "claude" (default), "opencode", or "trae"

Options:
  --help  - Show this help message

Examples:
  install.sh                       # Project-level, Claude Code
  install.sh project claude        # Project-level, Claude Code
  install.sh global  claude        # Global-level, Claude Code
  install.sh project opencode      # Project-level, OpenCode
  install.sh global  opencode      # Global-level, OpenCode
  install.sh project trae          # Project-level, Trae

Installation paths:
  Claude:   .claude/{skills,agents}/    (per-item symlinks auto-created)
  OpenCode: .opencode/{skills,agents}/  (auto-discovered)
  Trae:     .trae/{skills,agents}/      (project-level only)

After installation, launch directly:
  Claude:   claude
  OpenCode: opencode
  Trae:     通过 CLI 或 IDE 启动
EOF
}

LEVEL="project"
TOOL="claude"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$SCRIPT_DIR"
LOCAL_AGENT_ROOT="$PLUGIN_ROOT/agents"
LOCAL_SKILL_ROOT="$PLUGIN_ROOT/../../ops"

for arg in "$@"; do
    case "$arg" in
        --help)                 show_help; exit 0 ;;
        global|project)         LEVEL="$arg" ;;
        opencode|claude|trae)   TOOL="$arg" ;;
        *)  echo "Error: Unknown argument '$arg'. Valid: global, project, opencode, claude, trae, --help."
            exit 1 ;;
    esac
done

# Determine config root directory
if [ "$LEVEL" = "global" ]; then
    if [ "$TOOL" = "opencode" ]; then
        CONFIG_ROOT="$HOME/.config/opencode"
    elif [ "$TOOL" = "trae" ]; then
        echo "Error: Global installation is not supported for Trae. Use project-level instead."
        exit 1
    else
        CONFIG_ROOT="$HOME/.claude"
    fi
else
    if [ "$TOOL" = "opencode" ]; then
        CONFIG_ROOT="$PWD/.opencode"
    elif [ "$TOOL" = "trae" ]; then
        CONFIG_ROOT="$PWD/.trae"
    else
        CONFIG_ROOT="$PWD/.claude"
    fi
fi

BRAND_DIR="$CONFIG_ROOT"

show_banner
echo "  Tool:      $TOOL"
echo "  Level:     $LEVEL"
echo "  Path:      $CONFIG_ROOT"
echo ""

# --- Step 0: Confirmation before installation ---
step "[0/3] Checking items to be installed..."

# Collect skills to install (from local skills/)
SKILLS_TO_INSTALL=""
SKILL_COUNT=0
for skill_entry in "$LOCAL_SKILL_ROOT"/*; do
    [ -e "$skill_entry" ] || continue
    name=$(basename "$skill_entry")
    echo "$INCLUDED_SKILLS" | grep -qw "$name" || continue
    SKILLS_TO_INSTALL="$SKILLS_TO_INSTALL $name"
    SKILL_COUNT=$((SKILL_COUNT + 1))
done

# Collect agents to install (from local agents/)
AGENTS_TO_INSTALL=""
AGENT_COUNT=0
for agent_entry in "$LOCAL_AGENT_ROOT"/*; do
    [ -e "$agent_entry" ] || continue
    name=$(basename "$agent_entry")
    base="${name%.md}"
    [[ "$base" != $INCLUDED_AGENT_PATTERN ]] && continue
    AGENTS_TO_INSTALL="$AGENTS_TO_INSTALL $name"
    AGENT_COUNT=$((AGENT_COUNT + 1))
done

# Display installation plan
echo ""
echo -e "${BOLD}以下内容将被安装/替换：${NC}"
echo ""

if [ "$SKILL_COUNT" -gt 0 ]; then
    echo -e "${CYAN}Skills (${SKILL_COUNT} 项)：${NC}"
    for name in $SKILLS_TO_INSTALL; do
        target="$BRAND_DIR/skills/$name"
        if [ -e "$target" ] || [ -L "$target" ]; then
            echo -e "  ${YELLOW}$name${NC}"
        else
            echo -e "  ${GREEN}$name${NC}"
        fi
    done
    echo ""
fi

if [ "$AGENT_COUNT" -gt 0 ]; then
    echo -e "${CYAN}Agents (${AGENT_COUNT} 项)：${NC}"
    for name in $AGENTS_TO_INSTALL; do
        target="$BRAND_DIR/agents/$name"
        if [ -e "$target" ] || [ -L "$target" ]; then
            echo -e "  ${YELLOW}$name${NC}"
        else
            echo -e "  ${GREEN}$name${NC}"
        fi
    done
    echo ""
fi

echo -e "${BOLD}${YELLOW}注意：仅替换上述白名单内的内容，不影响其他已存在的 skills/agents${NC}"
echo ""
ok "开始安装..."
echo ""

# --- Step 1: Create directory + per-item symlinks ---
step "[1/3] Setting up plugin directory..."
mkdir -p "$BRAND_DIR/skills" "$BRAND_DIR/agents"

# Skills: per-item symlinks for all tools (claude/opencode/trae)
# Pre-clean existing skill symlinks (only whitelist items)
for skill_entry in "$LOCAL_SKILL_ROOT"/*; do
    [ -e "$skill_entry" ] || continue
    name=$(basename "$skill_entry")
    echo "$INCLUDED_SKILLS" | grep -qw "$name" || continue
    target="$BRAND_DIR/skills/$name"
    if [ -e "$target" ] || [ -L "$target" ]; then
        rm -rf "$target"
    fi
done

skill_link_count=0
for skill_entry in "$LOCAL_SKILL_ROOT"/*; do
    [ -e "$skill_entry" ] || continue
    name=$(basename "$skill_entry")
    echo "$INCLUDED_SKILLS" | grep -qw "$name" || continue
    ln -sfn "$(realpath "$skill_entry")" "$BRAND_DIR/skills/$name"
    skill_link_count=$((skill_link_count + 1))
done
ok "Skills: $skill_link_count linked"

# Agents: per-item symlinks
# Pre-clean existing agent symlinks (only whitelist items)
for agent_entry in "$LOCAL_AGENT_ROOT"/*; do
    [ -e "$agent_entry" ] || continue
    name=$(basename "$agent_entry")
    base="${name%.md}"
    [[ "$base" != $INCLUDED_AGENT_PATTERN ]] && continue
    target="$BRAND_DIR/agents/$name"
    if [ -e "$target" ] || [ -L "$target" ]; then
        rm -rf "$target"
    fi
done

agent_link_count=0
for agent_entry in "$LOCAL_AGENT_ROOT"/*; do
    [ -e "$agent_entry" ] || continue
    name=$(basename "$agent_entry")
    base="${name%.md}"
    [[ "$base" != $INCLUDED_AGENT_PATTERN ]] && continue
    ln -sfn "$(realpath "$agent_entry")" "$BRAND_DIR/agents/$name"
    agent_link_count=$((agent_link_count + 1))
done
ok "Agents: $agent_link_count linked"

# Clean broken symlinks (left over from earlier runs / renamed entries)
for link in "$BRAND_DIR/skills"/*; do
    [ -L "$link" ] && [ ! -e "$link" ] && rm "$link"
done
for link in "$BRAND_DIR/agents"/*; do
    [ -L "$link" ] && [ ! -e "$link" ] && rm "$link"
done
echo ""

# --- Step 2: Health check + manifest ---
step "[2/3] Running health check..."
health_ok=true
health_errors=""

for sub in skills agents; do
  target="$BRAND_DIR/$sub"
  if [ -d "$target" ]; then
    count=$(ls -d "$target"/* 2>/dev/null | wc -l)
    [ "$count" -eq 0 ] && { health_errors="${health_errors}\n  ${YELLOW}⚠${NC} $sub/ is empty"; }
  else
    health_errors="${health_errors}\n  ${RED}✗${NC} $sub/ missing"
    health_ok=false
  fi
done

# Generate brand manifest
MANIFEST="$CONFIG_ROOT/triton-op-generator-manifest.json"

SKILLS_JSON="[]"
if [ -d "$BRAND_DIR/skills" ]; then
  SKILLS_JSON=$(ls -d "$BRAND_DIR/skills"/* 2>/dev/null | while read d; do
    basename "$d"
  done | python3 -c "import sys,json; print(json.dumps([l.strip() for l in sys.stdin if l.strip()]))" 2>/dev/null || echo "[]")
fi

AGENTS_JSON="[]"
if [ -d "$BRAND_DIR/agents" ]; then
  AGENTS_JSON=$(ls -d "$BRAND_DIR/agents"/* 2>/dev/null | while read d; do
    basename "$d"
  done | python3 -c "import sys,json; print(json.dumps([l.strip() for l in sys.stdin if l.strip()]))" 2>/dev/null || echo "[]")
fi

cat > "$MANIFEST" << MANIFEST_EOF
{
  "brand": "$BRAND",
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

[ -f "$MANIFEST" ] || { health_errors="${health_errors}\n  ${RED}✗${NC} Manifest generation failed"; health_ok=false; }

if [ "$health_ok" = true ] && [ -z "$health_errors" ]; then
  ok "All checks passed"
else
  echo -e "$health_errors"
  [ "$health_ok" = true ] && warn "Some warnings, see above" || err "Some checks failed, see above"
fi
echo ""

# --- Step 3: Summary & Quick Start ---
step "[3/3] Done."
echo ""
echo -e "  ${GREEN}${BOLD}✓ triton-op-generator installed successfully!${NC}"
echo ""
echo -e "  ${BOLD}Quick Start:${NC}"
if [ "$TOOL" = "opencode" ]; then
  echo -e "  ${CYAN}1.${NC} 启动 CLI: ${GREEN}opencode${NC}"
  echo -e "  ${CYAN}2.${NC} 调用 agent: ${GREEN}${BOLD}@triton-op-generator 帮我实现 softmax 算子，arch=ascend910b1${NC}"
elif [ "$TOOL" = "trae" ]; then
  echo -e "  ${CYAN}1.${NC} 通过 CLI/IDE 启动${NC}"
  echo -e "  ${CYAN}2.${NC} 调用 agent: ${GREEN}${BOLD}@triton-op-generator 帮我实现 softmax 算子，arch=ascend910b1${NC}"
else
  echo -e "  ${CYAN}1.${NC} 启动 CLI: ${GREEN}claude${NC}"
  echo -e "  ${CYAN}2.${NC} 调用 agent: ${GREEN}${BOLD}@triton-op-generator 帮我实现 softmax 算子，arch=ascend910b1${NC}"
fi
echo ""
