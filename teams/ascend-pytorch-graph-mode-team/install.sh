#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

TEAM_SRC="$SCRIPT_DIR/ascend-pytorch-graph-mode-team.md"
SKILLS_DIR="$REPO_ROOT/skills"


usage() {
  cat <<EOF
Usage: $(basename "$0") [--platform claude|opencode|all] <project|user> [target_dir]
Install ascend-pytorch-* skills and team file.

Options:
  --platform <platform>  Target platform: claude, opencode, or all (default: all)

Scopes:
  project  Install to a project directory
           If target_dir is omitted, the current working directory ($(pwd)) is used.
  user     Install to user/global config directories

Platform paths:
  OpenCode  project: <target_dir>/.opencode/   user: ~/.config/opencode/
  Claude    project: <target_dir>/.claude/      user: ~/.claude/

Examples:
  # install for all platforms into current working directory (project-level)
  $(basename "$0") project

  # install only for Claude Code into a specific project directory
  $(basename "$0") --platform claude project /path/to/your/project

  # install only for OpenCode into user config (global)
  $(basename "$0") --platform opencode user

  # install for all platforms into user config
  $(basename "$0") user
EOF
  exit 1
}

# ---------------------------------------------------------------------------
# Parse --platform option
# ---------------------------------------------------------------------------
PLATFORM="all"

while [[ "${1:-}" == --* ]]; do
  case "$1" in
    --platform)
      shift
      PLATFORM="${1:-}"
      if [[ "$PLATFORM" != "claude" && "$PLATFORM" != "opencode" && "$PLATFORM" != "all" ]]; then
        echo "Error: --platform must be claude, opencode, or all (got: $PLATFORM)" >&2
        exit 1
      fi
      shift
      ;;
    -h|--help)
      usage
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage
      ;;
  esac
done

# ---------------------------------------------------------------------------
# Parse scope (project|user) and optional target_dir
# ---------------------------------------------------------------------------
if [ "${1:-}" = "" ]; then
  usage
fi

case "$1" in
  project) SCOPE=project ;;
  user)    SCOPE=user ;;
  *)       echo "Unknown scope: $1" >&2; usage ;;
esac
shift

TARGET_DIR=""
if [ "$SCOPE" = "project" ]; then
  if [ -n "${1:-}" ]; then
    TARGET_DIR="$(cd "${1}" && pwd)"
  else
    TARGET_DIR="$(pwd)"
  fi
fi

# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

# Resolve destination directories for a given platform.
# Sets: _AGENT_DIR, _SKILLS_DIR, _CONFIG_DIR
resolve_dirs() {
  local platform="$1"  # claude | opencode
  local scope="$2"     # project | user
  local target="$3"    # project root (only used when scope=project)

  case "${platform}:${scope}" in
    opencode:user)
      _AGENT_DIR="$HOME/.config/opencode/agent"
      _SKILLS_DIR="$HOME/.config/opencode/skills"
      _CONFIG_DIR="$HOME/.config/opencode"
      ;;
    opencode:project)
      _AGENT_DIR="$target/.opencode/agent"
      _SKILLS_DIR="$target/.opencode/skills"
      _CONFIG_DIR="$target/.opencode"
      ;;
    claude:user)
      _AGENT_DIR="$HOME/.claude/agents"
      _SKILLS_DIR="$HOME/.claude/skills"
      _CONFIG_DIR=""
      ;;
    claude:project)
      _AGENT_DIR="$target/.claude/agents"
      _SKILLS_DIR="$target/.claude/skills"
      _CONFIG_DIR=""
      ;;
  esac
}

install_team() {
  local dst_dir="$1"
  local platform="$2"  # claude | opencode
  if [ -f "$TEAM_SRC" ]; then
    echo "  Copying team file to $dst_dir"
    mkdir -p "$dst_dir"
    cp -f "$TEAM_SRC" "$dst_dir/"
    # Replace __QUESTION_TOOL__ placeholder with platform-specific tool name
    local dst_file="$dst_dir/$(basename "$TEAM_SRC")"
    case "$platform" in
      claude)   sed -i 's/__QUESTION_TOOL__/AskUserQuestion/g' "$dst_file" ;;
      opencode) sed -i 's/__QUESTION_TOOL__/question/g' "$dst_file" ;;
    esac
  else
    echo "  Team source file not found: $TEAM_SRC" >&2
  fi
}

install_skills() {
  local dst_dir="$1"
  echo "  Installing skills matching 'ascend-pytorch-*' to $dst_dir"
  shopt -s nullglob
  mkdir -p "$dst_dir"
  for d in "$SKILLS_DIR"/ascend-pytorch-*; do
    name="$(basename "$d")"
    echo "  - $name"
    rm -rf "$dst_dir/$name"
    cp -a "$d" "$dst_dir/"
  done
  shopt -u nullglob
}

update_opencode_json() {
  local dest_dir="$1"
  mkdir -p "$dest_dir"
  local file="$dest_dir/opencode.json"
  local plugin_entry='superpowers@git+https://github.com/obra/superpowers.git'

  if [ ! -f "$file" ]; then
    cat > "$file" <<EOF
{
  "plugin": ["$plugin_entry"]
}
EOF
    echo "  Created $file with plugin entry"
    return
  fi

  python3 - "$file" "$plugin_entry" <<'PY' || true
import json,sys
path=sys.argv[1]
entry=sys.argv[2]
try:
    with open(path,'r',encoding='utf-8') as fh:
        data=json.load(fh)
except Exception:
    data={}
pl=data.get('plugin')
if pl is None:
    data['plugin']=[entry]
else:
    if entry not in pl:
        pl.append(entry)
        data['plugin']=pl
with open(path,'w',encoding='utf-8') as fh:
    json.dump(data,fh,indent=2,ensure_ascii=False)
PY
  echo "  Updated $file (ensured plugin entry present)"
}

# Install for a single platform
install_for_platform() {
  local platform="$1"
  resolve_dirs "$platform" "$SCOPE" "$TARGET_DIR"

  echo ""
  echo "[$platform] Installing (scope=$SCOPE)..."
  install_team "$_AGENT_DIR" "$platform"
  install_skills "$_SKILLS_DIR"

  if [ "$platform" = "opencode" ] && [ -n "$_CONFIG_DIR" ]; then
    update_opencode_json "$_CONFIG_DIR"
  fi

  echo "[$platform] Done."
  echo "  Agent dir:  $_AGENT_DIR"
  echo "  Skills dir: $_SKILLS_DIR"
  if [ -n "$_CONFIG_DIR" ]; then
    echo "  Config dir: $_CONFIG_DIR"
  fi
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
echo "Installing Ascend PyTorch graph-mode team and skills"
echo "  Platform: $PLATFORM | Scope: $SCOPE"
if [ -n "$TARGET_DIR" ]; then
  echo "  Target:   $TARGET_DIR"
fi

case "$PLATFORM" in
  all)
    install_for_platform "opencode"
    install_for_platform "claude"
    ;;
  *)
    install_for_platform "$PLATFORM"
    ;;
esac

echo ""
echo "Installation complete."

exit 0
