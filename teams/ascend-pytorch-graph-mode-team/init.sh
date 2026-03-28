#!/bin/bash
set -euo pipefail

show_help() {
    cat <<'EOF'
Usage: init.sh [level] [options]

level:
  project  - Install to current project directory (default)
  user     - Install to current user config directory
  --help   - Show this help message

options:
  --dry-run     - Print actions without changing files
  --check-deps  - Check for required tools and runtime deps and exit

Examples:
  bash init.sh
  bash init.sh project
  bash init.sh user
  bash init.sh --check-deps
  bash init.sh project --dry-run
EOF
}

DRY_RUN=false
CHECK_DEPS=false
LEVEL="project"

for arg in "$@"; do
    case "$arg" in
        project|user)
            LEVEL="$arg"
            ;;
        --help)
            show_help
            exit 0
            ;;
        --dry-run)
            DRY_RUN=true
            ;;
        --check-deps)
            CHECK_DEPS=true
            ;;
        *)
            echo "Error: unsupported argument '$arg'"
            show_help
            exit 1
            ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR"

if [ "$LEVEL" = "user" ]; then
    TARGET_BASE="$HOME/.config/opencode"
else
    TARGET_BASE="$PROJECT_ROOT/.opencode"
fi

TARGET_SKILLS_DIR="$TARGET_BASE/skills"
TARGET_AGENTS_FILE="$TARGET_BASE/AGENTS.md"
TARGET_OPENCODE_JSON="$TARGET_BASE/opencode.json"

SOURCE_AGENTS_FILE="$PROJECT_ROOT/AGENTS.md"
SOURCE_SKILLS_DIR="$PROJECT_ROOT/skills"

check_deps() {
    echo "Checking required tools and optional dependencies..."
    command -v git >/dev/null 2>&1 || { echo "  [ERROR] git not found"; exit 1; }
    command -v python3 >/dev/null 2>&1 || { echo "  [ERROR] python3 not found"; exit 1; }
    command -v pip3 >/dev/null 2>&1 || { echo "  [ERROR] pip3 not found"; exit 1; }
    python3 -c 'import sys; sys.exit(0)' >/dev/null 2>&1 || { echo "  [ERROR] python3 cannot be executed"; exit 1; }
    echo "  [OK] git, python3, pip3 available"

    python3 -c 'import torch_npu, torchair' >/dev/null 2>&1 && echo "  [OK] torch_npu and torchair installed" || echo "  [WARN] torch_npu/torchair not found; install manually via pip"
    echo "  [OK] dependency check done"
}

if [ "$CHECK_DEPS" = true ]; then
    check_deps
    exit 0
fi

if [ ! -f "$SOURCE_AGENTS_FILE" ]; then
    echo "Error: source AGENTS.md not found in $SOURCE_AGENTS_FILE"
    exit 1
fi

if [ "$DRY_RUN" = true ]; then
    echo "DRY RUN: no files will be modified"
    echo "target base: $TARGET_BASE"
    echo "source agents: $SOURCE_AGENTS_FILE"
    echo "source skills: $SOURCE_SKILLS_DIR"
    if [ -d "$SOURCE_SKILLS_DIR" ]; then
        echo "  skills directory found"
    else
        echo "  no skills directory found"
    fi
    echo "Would create: $TARGET_SKILLS_DIR"
    echo "Would copy: $SOURCE_AGENTS_FILE -> $TARGET_AGENTS_FILE"
    echo "Would write: $TARGET_OPENCODE_JSON"
    exit 0
fi

mkdir -p "$TARGET_SKILLS_DIR"
mkdir -p "$TARGET_BASE"

if [ -d "$SOURCE_SKILLS_DIR" ]; then
    for skill_dir in "$SOURCE_SKILLS_DIR"/*; do
        if [ -d "$skill_dir" ]; then
            skill_name="$(basename "$skill_dir")"
            target_skill_dir="$TARGET_SKILLS_DIR/$skill_name"
            if [ -e "$target_skill_dir" ]; then
                rm -rf "$target_skill_dir"
            fi
            cp -r "$skill_dir" "$target_skill_dir"
            echo "Copied skill: $skill_name"
        fi
    done
else
    echo "Notice: source skills directory '$SOURCE_SKILLS_DIR' not found. Nothing copied."
fi

cp "$SOURCE_AGENTS_FILE" "$TARGET_AGENTS_FILE"

cat > "$TARGET_OPENCODE_JSON" <<EOF
{
  "name": "ascend-pytorch-graph-mode-team",
  "mode": "$LEVEL",
  "skills": [
    "ascend-pytorch-npugraph-ex",
    "ascend-pytorch-max-autotune"
  ],
  "agents_file": "AGENTS.md"
}
EOF

cat > "$TARGET_BASE/install.log" <<EOF
installation_time: $(date -u +"%Y-%m-%dT%H:%M:%SZ")
mode: $LEVEL
source_agents: $SOURCE_AGENTS_FILE
target_agents: $TARGET_AGENTS_FILE
source_skills: $SOURCE_SKILLS_DIR
target_skills: $TARGET_SKILLS_DIR
EOF


echo "\n==== Installation complete ===="
echo "mode: $LEVEL"
echo "target root: $TARGET_BASE"
echo "AGENTS.md installed: $TARGET_AGENTS_FILE"
echo "opencode manifest: $TARGET_OPENCODE_JSON"
if [ -d "$SOURCE_SKILLS_DIR" ]; then
    echo "skills installed in: $TARGET_SKILLS_DIR"
else
    echo "no source skills found at $SOURCE_SKILLS_DIR"
fi

echo "\nNext steps:"
echo "  cat $TARGET_AGENTS_FILE"
echo "  cat $TARGET_OPENCODE_JSON"
echo "  ls -R $TARGET_BASE"
echo "  [可选] opencode status（如果安装了 opencode CLI）"
