#!/usr/bin/env bash
# Uninstall script for ascend-pytorch-graph-mode-team
# Removes installed skills and the appended AGENTS.md block (idempotent)

set -euo pipefail

SKILLS=("ascend-pytorch-npugraph-ex" "ascend-pytorch-max-autotune")
TEAM_NAME="ascend-pytorch-graph-mode-team"
MARKER_BEGIN="# --- BEGIN: ${TEAM_NAME} AGENTS.md (appended) ---"
MARKER_END="# --- END: ${TEAM_NAME} AGENTS.md (appended) ---"

usage() {
  cat <<EOF
Usage: $0 [project|user] [--dry-run]

Examples:
  $0 project       # remove from current project's .opencode
  $0 user          # remove from user config (~/.config/opencode)
  $0 project --dry-run  # show what would be removed
EOF
}

if [[ ${1:-} =~ ^-h|--help$ ]]; then
  usage
  exit 0
fi

LEVEL=${1:-project}
DRY_RUN=false
if [[ ${2:-} == "--dry-run" ]]; then
  DRY_RUN=true
fi

case "$LEVEL" in
  project)
    OPENCODE_CONFIG_DIR="$(pwd)/.opencode"
    ;;
  user)
    OPENCODE_CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/opencode"
    ;;
  *)
    echo "Unknown level: $LEVEL" >&2
    usage
    exit 2
    ;;
esac

SKILLS_DIR="$OPENCODE_CONFIG_DIR/skills"
AGENTS_MD="$OPENCODE_CONFIG_DIR/AGENTS.md"

echo "Target level: $LEVEL"
echo "Opencode dir: $OPENCODE_CONFIG_DIR"
echo "Skills dir: $SKILLS_DIR"
echo "AGENTS.md: $AGENTS_MD"

remove_skill() {
  local skill_dir="$SKILLS_DIR/$1"
  if [ -d "$skill_dir" ]; then
    if [ "$DRY_RUN" = true ]; then
      echo "Would remove: $skill_dir"
    else
      echo "Removing: $skill_dir"
      rm -rf "$skill_dir"
    fi
  else
    echo "Not found (skipping): $skill_dir"
  fi
}

remove_agents_block() {
  if [ ! -f "$AGENTS_MD" ]; then
    echo "AGENTS.md not present at $AGENTS_MD; nothing to do."
    return
  fi

  # Check if block exists
  if grep -Fq "$MARKER_BEGIN" "$AGENTS_MD"; then
    if [ "$DRY_RUN" = true ]; then
      echo "Would remove AGENTS.md block between markers ($MARKER_BEGIN ... $MARKER_END) in $AGENTS_MD"
    else
      echo "Removing AGENTS.md block for team from $AGENTS_MD"
      tmpfile=$(mktemp)
      awk -v b="$MARKER_BEGIN" -v e="$MARKER_END" 'BEGIN{keep=1} $0==b{keep=0; next} $0==e{keep=1; next} keep{print}' "$AGENTS_MD" > "$tmpfile"
      mv "$tmpfile" "$AGENTS_MD"
      echo "Removed appended block."
    fi
  else
    echo "No appended block for team found in $AGENTS_MD"
  fi
}

# Perform removals
for s in "${SKILLS[@]}"; do
  remove_skill "$s"
done

remove_agents_block

echo "Done."
