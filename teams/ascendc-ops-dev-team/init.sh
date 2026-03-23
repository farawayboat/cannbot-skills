#!/bin/bash
set -e

show_help() {
    cat << 'EOF'
Ascend C Operator Development Environment Installer

Usage: init.sh [level]

Arguments:
  level   - Installation level: "project" (default) or "user"

Options:
  --help  - Show this help message

Examples:
  init.sh              # Project-level installation
  init.sh project      # Project-level installation
  init.sh user         # User-level installation

Installation paths:
  Project: .opencode/skills/ and .opencode/agents/
  User:    ~/.config/opencode/skills/ and ~/.config/opencode/agents/
EOF
}

LEVEL="${1:-project}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR"
ASCEND_AGENT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

if [ "$LEVEL" = "--help" ]; then
    show_help
    exit 0
fi

if [ "$LEVEL" != "user" ] && [ "$LEVEL" != "project" ]; then
    echo "Error: Invalid level '$LEVEL'. Must be 'user' or 'project'."
    exit 1
fi

if [ "$LEVEL" = "user" ]; then
    SKILLS_ROOT_DIR="$HOME/.config/opencode/skills"
    AGENTS_ROOT_DIR="$HOME/.config/opencode/agents"
else
    SKILLS_ROOT_DIR="$PROJECT_ROOT/.opencode/skills"
    AGENTS_ROOT_DIR="$PROJECT_ROOT/.opencode/agents"
fi

echo "Installing Ascend C Operator Development Environment..."
echo "  Level: $LEVEL"
echo "  Skills: $SKILLS_ROOT_DIR"
echo "  Agents: $AGENTS_ROOT_DIR"
echo ""

echo "Removing conflicting skill: ascendc-kernel-develop-workflow..."
for skill_root in "$PROJECT_ROOT/.opencode/skills" "$HOME/.config/opencode/skills"; do
    conflicting_skill="$skill_root/ascendc-kernel-develop-workflow"
    if [ -e "$conflicting_skill" ]; then
        rm -rf "$conflicting_skill"
        echo "  Removed: $conflicting_skill"
    fi
done
echo ""

SOURCE_SKILLS_DIR="$ASCEND_AGENT_ROOT/skills"
echo "Installing skills from $SOURCE_SKILLS_DIR..."

if [ -d "$SOURCE_SKILLS_DIR" ]; then
    for skill_dir in "$SOURCE_SKILLS_DIR"/*; do
        if [ -d "$skill_dir" ]; then
            skill_name=$(basename "$skill_dir")
            if [[ "$skill_name" == "ascendc-kernel-develop-workflow" ]]; then
                echo "  Skipping $skill_name (excluded)"
                continue
            fi
            target_dir="$SKILLS_ROOT_DIR/$skill_name"
            
            if [ -e "$target_dir" ]; then
                rm -rf "$target_dir"
                echo "  Removed existing: $skill_name"
            fi
            mkdir -p "$SKILLS_ROOT_DIR"
            cp -r "$(realpath "$skill_dir")" "$target_dir"
            echo "  Copied: $skill_name"
        fi
    done
    echo ""
    echo "Skills installation complete!"
else
    echo "  Warning: $SOURCE_SKILLS_DIR not found, skipping skills installation"
fi

echo ""
SOURCE_AGENTS_DIR="$ASCEND_AGENT_ROOT/agents"
echo "Installing agents from $SOURCE_AGENTS_DIR..."

if [ -d "$SOURCE_AGENTS_DIR" ]; then
    mkdir -p "$AGENTS_ROOT_DIR"
    for agent_dir in "$SOURCE_AGENTS_DIR"/*; do
        if [ -d "$agent_dir" ]; then
            agent_name=$(basename "$agent_dir")
            if [[ "$agent_name" == ascendc-kernel-* ]]; then
                echo "  Skipping $agent_name (excluded)"
                continue
            fi
            target_dir="$AGENTS_ROOT_DIR/$agent_name"
            
            if [ -e "$target_dir" ]; then
                rm -rf "$target_dir"
                echo "  Removed existing: $agent_name"
            fi
            mkdir -p "$AGENTS_ROOT_DIR"
            cp -r "$(realpath "$agent_dir")" "$target_dir"
            echo "  Copied: $agent_name"
        fi
    done
    echo ""
    echo "Agents installation complete!"
else
    echo "  Warning: $SOURCE_AGENTS_DIR not found, skipping agents installation"
fi

echo ""
echo "Downloading asc-devkit repository..."
REFERENCES_DIR="$ASCEND_AGENT_ROOT/references"
ASC_DEVKIT_DIR="$REFERENCES_DIR/asc-devkit"

if [ -d "$ASC_DEVKIT_DIR" ]; then
    echo "  asc-devkit already exists, skipping download"
else
    mkdir -p "$REFERENCES_DIR"
    git clone https://gitcode.com/cann/asc-devkit.git "$ASC_DEVKIT_DIR"
    echo "  Downloaded: asc-devkit"
fi

echo ""
echo "Installation complete!"
