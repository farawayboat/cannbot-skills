#!/bin/bash
set -e

show_help() {
    cat << 'EOF'
NPU Model Inference Optimization Environment Installer

Usage: init.sh [level] [tool]

Arguments:
  level   - Installation level: "project" (default) or "global"
  tool    - Target tool: "opencode" (default) or "claude"

Options:
  --help  - Show this help message

Examples:
  init.sh                      # Project-level, OpenCode
  init.sh project opencode     # Project-level, OpenCode
  init.sh project claude       # Project-level, Claude Code
  init.sh global claude        # Global-level, Claude Code

Installation paths:
  OpenCode project: .opencode/skills/ + .opencode/agents/
  OpenCode global:  ~/.config/opencode/skills/ + ~/.config/opencode/agents/
  Claude project:   .claude/skills/ + .claude/agents/
  Claude global:    ~/.claude/skills/ + ~/.claude/agents/
EOF
}

LEVEL="${1:-project}"
TOOL="${2:-opencode}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
MODEL_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

if [ "$LEVEL" = "--help" ]; then
    show_help
    exit 0
fi

if [ "$LEVEL" != "global" ] && [ "$LEVEL" != "project" ]; then
    echo "Error: Invalid level '$LEVEL'. Must be 'global' or 'project'."
    exit 1
fi

if [ "$TOOL" != "opencode" ] && [ "$TOOL" != "claude" ]; then
    echo "Error: Invalid tool '$TOOL'. Must be 'opencode' or 'claude'."
    exit 1
fi

if [ "$LEVEL" = "global" ]; then
    if [ "$TOOL" = "opencode" ]; then
        CONFIG_DIR="$HOME/.config/opencode"
    else
        CONFIG_DIR="$HOME/.claude"
    fi
else
    if [ "$TOOL" = "opencode" ]; then
        CONFIG_DIR=".opencode"
    else
        CONFIG_DIR=".claude"
    fi
fi

SKILLS_DIR="$CONFIG_DIR/skills"
AGENTS_DIR="$CONFIG_DIR/agents"

echo "Installing NPU Model Inference Optimization Environment..."
echo "  Level: $LEVEL"
echo "  Tool: $TOOL"
echo "  Skills: $SKILLS_DIR"
echo "  Agents: $AGENTS_DIR"
echo ""

# 1. Install skills (model-infer-* only)
SOURCE_SKILLS_DIR="$MODEL_ROOT/skills"
echo "Installing skills..."

if [ -d "$SOURCE_SKILLS_DIR" ]; then
    for skill_dir in "$SOURCE_SKILLS_DIR"/model-infer-*; do
        if [ -d "$skill_dir" ]; then
            skill_name=$(basename "$skill_dir")
            target_dir="$SKILLS_DIR/$skill_name"
            if [ -e "$target_dir" ]; then
                rm -rf "$target_dir"
                echo "  Removed existing: $skill_name"
            fi
            mkdir -p "$SKILLS_DIR"
            ln -s "$(realpath "$skill_dir")" "$target_dir"
            echo "  Linked: $skill_name"
        fi
    done
else
    echo "  Warning: $SOURCE_SKILLS_DIR not found"
fi

# 2. Install agents (nested AGENT.md → flat {name}.md for platform compatibility)
SOURCE_AGENTS_DIR="$MODEL_ROOT/agents"
echo ""
echo "Installing agents..."

if [ -d "$SOURCE_AGENTS_DIR" ]; then
    mkdir -p "$AGENTS_DIR"
    for agent_dir in "$SOURCE_AGENTS_DIR"/model-infer-*; do
        if [ -d "$agent_dir" ] && [ -f "$agent_dir/AGENT.md" ]; then
            agent_name=$(basename "$agent_dir")
            target_file="$AGENTS_DIR/$agent_name.md"
            if [ -e "$target_file" ]; then
                rm -f "$target_file"
                echo "  Removed existing: $agent_name.md"
            fi
            ln -s "$(realpath "$agent_dir/AGENT.md")" "$target_file"
            echo "  Linked: $agent_name.md"
        fi
    done
else
    echo "  Warning: $SOURCE_AGENTS_DIR not found"
fi

# 3. Install AGENTS.md
echo ""
mkdir -p "$CONFIG_DIR"
if [ "$TOOL" = "opencode" ]; then
    ln -sf "$SCRIPT_DIR/AGENTS.md" "$CONFIG_DIR/AGENTS.md"
    echo "Installed: AGENTS.md -> $CONFIG_DIR/AGENTS.md"
else
    ln -sf "$SCRIPT_DIR/AGENTS.md" "$CONFIG_DIR/CLAUDE.md"
    echo "Installed: CLAUDE.md -> $CONFIG_DIR/CLAUDE.md"
fi

# 4. Install hooks (Claude Code only)
SOURCE_HOOKS_DIR="$MODEL_ROOT/hooks"
if [ "$TOOL" = "claude" ] && [ -d "$SOURCE_HOOKS_DIR" ]; then
    HOOKS_DIR="$CONFIG_DIR/hooks"
    mkdir -p "$HOOKS_DIR"
    echo ""
    echo "Installing hooks..."
    for hook_file in "$SOURCE_HOOKS_DIR"/*.py; do
        if [ -f "$hook_file" ]; then
            hook_name=$(basename "$hook_file")
            target="$HOOKS_DIR/$hook_name"
            ln -sf "$(realpath "$hook_file")" "$target"
            echo "  Linked: $hook_name"
        fi
    done

    # Install settings.json with hook configuration
    SETTINGS_FILE="$CONFIG_DIR/settings.json"
    if [ ! -f "$SETTINGS_FILE" ]; then
        cat > "$SETTINGS_FILE" << 'SETTINGS_EOF'
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/pre_tool_use.py"}]
      },
      {
        "matcher": "Edit|Write|Bash",
        "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/time_reminder.py"}]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Read",
        "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/post_tool_use.py"}]
      }
    ],
    "SubagentStop": [
      {
        "matcher": "model-infer-implementer|model-infer-reviewer",
        "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/subagent_stop.py"}]
      }
    ]
  }
}
SETTINGS_EOF
        echo "  Created: settings.json"
    else
        echo "  Skipped: settings.json already exists"
    fi
fi

# 5. Clone reference repo
echo ""
echo "Setting up reference repo..."
REFERENCE_DIR="$SCRIPT_DIR/cann-recipes-infer"
if [ -d "$REFERENCE_DIR" ] && [ -d "$REFERENCE_DIR/.git" ]; then
    echo "  Reference repo exists, pulling latest..."
    cd "$REFERENCE_DIR" && git pull --quiet && cd "$SCRIPT_DIR"
else
    if command -v git &> /dev/null; then
        echo "  Cloning reference repo..."
        if git clone --depth 1 https://gitcode.com/cann/cann-recipes-infer.git "$REFERENCE_DIR" 2>/dev/null; then
            echo "  Cloned: $REFERENCE_DIR"
        else
            echo "  Warning: Clone failed. Please clone manually:"
            echo "    git clone https://gitcode.com/cann/cann-recipes-infer.git $REFERENCE_DIR"
        fi
    else
        echo "  Warning: git not found. Please install git and clone manually:"
        echo "    git clone https://gitcode.com/cann/cann-recipes-infer.git $REFERENCE_DIR"
    fi
fi

echo ""
echo "Installation complete!"
echo ""
echo "Usage:"
echo "  - Start optimization: invoke /model-infer-optimize"
echo "  - Available skills: model-infer-kvcache, model-infer-fusion, model-infer-graph-mode, etc."
