#!/usr/bin/env bash
set -e

if [ -t 1 ]; then
  GREEN='\033[0;32m'; YELLOW='\033[0;33m'; CYAN='\033[0;36m'; BOLD='\033[1m'; DIM='\033[2m'; NC='\033[0m'
else
  GREEN=''; YELLOW=''; CYAN=''; BOLD=''; DIM=''; NC=''
fi

ok() { echo -e "  ${DIM}${GREEN}✓${NC}${DIM} $*${NC}"; }
warn() { echo -e "  ${YELLOW}⚠${NC}${DIM} $*${NC}"; }
step() { echo -e "${DIM}$*${NC}"; }

BRAND="cannbot"
VERSION="1.0.0"
INCLUDED_SKILLS="torch-custom-ops-guide torch-npugraph-ex-compile-error-diagnosis torch-npugraph-ex-dfx-triage torch-npugraph-ex-knowledge torch-npugraph-ex-runtime-error-diagnosis torch-npugraph-ex-template"

show_help() {
  cat << EOF
CANNBot - torch-npugraph-ex Environment Installer

Usage: init.sh [level] [tool]

Arguments:
  level   - Installation level: "project" (default) or "global"
  tool    - Target tool: "opencode" (default) or "claude"

Examples:
  init.sh project opencode
  init.sh global claude
EOF
}

LEVEL="project"
TOOL="opencode"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$SCRIPT_DIR"
SHARED_SKILL_ROOT="$(cd "$PLUGIN_ROOT/../../torch/skills" && pwd)"

for arg in "$@"; do
  case "$arg" in
    --help) show_help; exit 0 ;;
    global|project) LEVEL="$arg" ;;
    opencode|claude) TOOL="$arg" ;;
    *) echo "Error: Unknown argument '$arg'. Valid: global, project, opencode, claude, --help."; exit 1 ;;
  esac
done

if [ "$LEVEL" = "global" ]; then
  if [ "$TOOL" = "opencode" ]; then
    CONFIG_ROOT="$HOME/.config/opencode"
  else
    CONFIG_ROOT="$HOME/.claude"
  fi
else
  if [ "$TOOL" = "opencode" ]; then
    CONFIG_ROOT="$PLUGIN_ROOT/.opencode"
  else
    CONFIG_ROOT="$PLUGIN_ROOT/.claude"
  fi
fi

echo ""
echo -e "${CYAN}${BOLD}CANNBot torch-npugraph-ex${NC}"
echo "  Tool:  $TOOL"
echo "  Level: $LEVEL"
echo "  Path:  $CONFIG_ROOT"
echo ""

if [ -e "$CONFIG_ROOT/$BRAND" ] || [ -L "$CONFIG_ROOT/$BRAND" ]; then
  rm -rf "$CONFIG_ROOT/$BRAND"
fi

mkdir -p "$CONFIG_ROOT/skills"

step "[1/3] Installing skills..."
skill_count=0
for name in $INCLUDED_SKILLS; do
  src="$SHARED_SKILL_ROOT/$name"
  dst="$CONFIG_ROOT/skills/$name"
  if [ ! -d "$src" ]; then
    warn "Skill not found: $name"
    continue
  fi
  [ -e "$dst" ] || [ -L "$dst" ] && rm -rf "$dst"
  ln -sfn "$(realpath "$src")" "$dst"
  skill_count=$((skill_count + 1))
done
ok "Skills: $skill_count"

step "[2/3] Installing primary entry..."
if [ "$TOOL" = "opencode" ]; then
  ln -sf "$PLUGIN_ROOT/AGENTS.md" "$CONFIG_ROOT/AGENTS.md"
  ok "AGENTS.md"
else
  ln -sf "$PLUGIN_ROOT/AGENTS.md" "$CONFIG_ROOT/CLAUDE.md"
  ok "CLAUDE.md"
fi

step "[3/3] Writing manifest..."
cat > "$CONFIG_ROOT/cannbot-manifest.json" << MANIFEST_EOF
{
  "brand": "CANNBot",
  "version": "$VERSION",
  "team": "torch-npugraph-ex",
  "level": "$LEVEL",
  "tool": "$TOOL",
  "installed_skills": $(printf '%s\n' $INCLUDED_SKILLS | python3 -c 'import sys,json; print(json.dumps([l.strip() for l in sys.stdin if l.strip()]))' 2>/dev/null || echo "[]"),
  "installed_agents": [],
  "brand_dir": "$CONFIG_ROOT"
}
MANIFEST_EOF
ok "cannbot-manifest.json"

echo ""
echo -e "${GREEN}${BOLD}Installation complete.${NC}"
