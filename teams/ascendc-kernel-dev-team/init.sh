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
    OPENCODE_CONFIG_DIR="$HOME/.config/opencode"
else
    SKILLS_ROOT_DIR="$PROJECT_ROOT/.opencode/skills"
    AGENTS_ROOT_DIR="$PROJECT_ROOT/.opencode/agents"
    OPENCODE_CONFIG_DIR="$PROJECT_ROOT/.opencode"
fi

echo "Installing Ascend C Operator Development Environment..."
echo "  Level: $LEVEL"
echo "  Skills: $SKILLS_ROOT_DIR"
echo "  Agents: $AGENTS_ROOT_DIR"
echo "  Config: $OPENCODE_CONFIG_DIR"
echo ""

SOURCE_SKILLS_DIR="$ASCEND_AGENT_ROOT/skills"
echo "Installing skills from $SOURCE_SKILLS_DIR..."

if [ -d "$SOURCE_SKILLS_DIR" ]; then
    for skill_dir in "$SOURCE_SKILLS_DIR"/*; do
        if [ -d "$skill_dir" ]; then
            skill_name=$(basename "$skill_dir")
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
echo "Installing AGENTS.md..."
mkdir -p "$OPENCODE_CONFIG_DIR"
cp "$PROJECT_ROOT/AGENTS.md" "$OPENCODE_CONFIG_DIR/AGENTS.md"
echo "  Copied: AGENTS.md -> $OPENCODE_CONFIG_DIR/AGENTS.md"

echo ""
echo "Generating opencode.json..."
mkdir -p "$OPENCODE_CONFIG_DIR"
cat > "$OPENCODE_CONFIG_DIR/opencode.json" << 'JSONEOF'
{
  "$schema": "https://opencode.ai/config.json",

  "tui": {
    "scroll_speed": 5,
    "scroll_acceleration": {
      "enabled": true
    },
    "diff_style": "auto"
  },

  "tools": {
    "webfetch": true,
    "glob": true
  },

  "watcher": {
    "ignore": [
      "node_modules/**",
      "dist/**",
      ".git/**",
      "build/**",
      "target/**",
      "**/.*"
    ]
  },

  "compaction": {
    "auto": true,
    "prune": true
  },

  "autoupdate": false,

  "experimental": {
    "disable_paste_summary": true
  },

  "permission": {
    "edit": "allow",
    "bash": "allow",
    "write": "allow",
    "read": "allow",
    "webfetch": "allow",
    "glob": "allow"
  }
}
JSONEOF
echo "  Generated: $OPENCODE_CONFIG_DIR/opencode.json"

echo ""
echo "Installation complete!"