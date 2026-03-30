#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

TEAM_SRC="$SCRIPT_DIR/ascend-pytorch-graph-mode-team.md"
SKILLS_DIR="$REPO_ROOT/skills"

GLOBAL_AGENT_DIR="$HOME/.config/opencode/agent"
PROJECT_AGENT_DIR="$REPO_ROOT/.opencode/agent"
GLOBAL_SKILLS_DIR="$HOME/.config/opencode/skills"
PROJECT_SKILLS_DIR="$REPO_ROOT/.opencode/skills"


usage() {
  cat <<EOF
Usage: $(basename "$0") [project|user] [target_dir]
Install ascend-pytorch-* skills and team file.

  project  Install to a project directory (creates/updates <target_dir>/.opencode/)
           If `target_dir` is omitted, the current working directory (`$(pwd)`) is used.
  user     Install to user/global (~/.config/opencode/*)

Examples:
  # install into current working directory (project-level)
  $(basename "$0") project

  # install into a specific project directory
  $(basename "$0") project /path/to/your/project

  # install into user config (global)
  $(basename "$0") user
  $(basename "$0") --help
EOF
  exit 1
}

if [ "${1:-}" = "" ]; then
  usage
fi

case "$1" in
  project) SCOPE=project ;;
  user) SCOPE=user ;;
  -h|--help) usage ;;
  *) echo "Unknown option: $1" >&2; usage ;;
esac

TARGET_DIR=""
if [ "$SCOPE" = "project" ]; then
  if [ -n "${2:-}" ]; then
    TARGET_DIR="$(cd "${2}" && pwd)"
  else
    TARGET_DIR="$(pwd)"
  fi
fi

echo "Installing Ascend PyTorch graph-mode team and skills (scope=$SCOPE)"

mkdir -p "$GLOBAL_AGENT_DIR" "$PROJECT_AGENT_DIR" \
         "$GLOBAL_SKILLS_DIR" "$PROJECT_SKILLS_DIR"

install_team() {
  local dst_dir="$1"
  if [ -f "$TEAM_SRC" ]; then
    echo "Copying team file to $dst_dir"
    mkdir -p "$dst_dir"
    cp -f "$TEAM_SRC" "$dst_dir/"
  else
    echo "Team source file not found: $TEAM_SRC" >&2
  fi
}

install_skills() {
  local dst_dir="$1"
  echo "Installing skills matching 'ascend-pytorch-*' from $SKILLS_DIR to $dst_dir"
  shopt -s nullglob
  mkdir -p "$dst_dir"
  for d in "$SKILLS_DIR"/ascend-pytorch-*; do
    name="$(basename "$d")"
    echo "- Installing skill: $name"
    rm -rf "$dst_dir/$name"
    cp -a "$d" "$dst_dir/"
  done
  shopt -u nullglob
}


if [ "$SCOPE" = "project" ]; then
  PROJECT_AGENT_DIR="$TARGET_DIR/.opencode/agent"
  PROJECT_SKILLS_DIR="$TARGET_DIR/.opencode/skills"
  install_team "$PROJECT_AGENT_DIR"
  install_skills "$PROJECT_SKILLS_DIR"
  echo "Installed to project target: $TARGET_DIR"
  echo "Project agent dir: $PROJECT_AGENT_DIR"
  echo "Project skills dir: $PROJECT_SKILLS_DIR"
elif [ "$SCOPE" = "user" ]; then
  install_team "$GLOBAL_AGENT_DIR"
  install_skills "$GLOBAL_SKILLS_DIR"
  echo "Installed to user/global paths:"
  echo "Global agent dir: $GLOBAL_AGENT_DIR"
  echo "Global skills dir: $GLOBAL_SKILLS_DIR"
fi

echo "Installation complete."

exit 0
