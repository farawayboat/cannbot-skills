#!/bin/bash
set -e

show_help() {
    cat << 'EOF'
NPU Model Inference Optimization Environment Installer

Usage: init.sh [level] [tool] [options]

Arguments:
  level   - Installation level: "project" (default) or "global"
  tool    - Target tool: "opencode" (default) or "claude"

Options:
  --full  - Also install AGENTS.md as CLAUDE.md/AGENTS.md (for dedicated optimization projects)
  --help  - Show this help message

Examples:
  init.sh                          # Project-level, OpenCode, skills + agents only
  init.sh project claude           # Project-level, Claude Code, skills + agents only
  init.sh project claude --full    # Same + install CLAUDE.md (dedicated optimization env)
  init.sh global claude            # Global-level, Claude Code

Installation paths:
  OpenCode project: .opencode/skills/ + .opencode/agents/
  OpenCode global:  ~/.config/opencode/skills/ + ~/.config/opencode/agents/
  Claude project:   .claude/skills/ + .claude/agents/
  Claude global:    ~/.claude/skills/ + ~/.claude/agents/
EOF
}

LEVEL="${1:-project}"
TOOL="${2:-opencode}"
FULL_MODE=false

for arg in "$@"; do
    if [ "$arg" = "--help" ]; then
        show_help
        exit 0
    fi
    if [ "$arg" = "--full" ]; then
        FULL_MODE=true
    fi
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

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

# 1. Install skills (only model-infer-*)
SOURCE_SKILLS_DIR="$REPO_ROOT/skills"
echo "Installing skills..."

if [ -d "$SOURCE_SKILLS_DIR" ]; then
    for skill_dir in "$SOURCE_SKILLS_DIR"/model-infer-*; do
        if [ -d "$skill_dir" ]; then
            skill_name=$(basename "$skill_dir")
            target_dir="$SKILLS_DIR/$skill_name"
            if [ -e "$target_dir" ]; then
                rm -rf "$target_dir"
            fi
            mkdir -p "$SKILLS_DIR"
            ln -s "$(realpath "$skill_dir")" "$target_dir"
            echo "  Linked: $skill_name"
        fi
    done
else
    echo "  Warning: $SOURCE_SKILLS_DIR not found"
fi

# 2. Install agents (nested AGENT.md → flat {name}.md)
SOURCE_AGENTS_DIR="$REPO_ROOT/agents"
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
            fi
            ln -s "$(realpath "$agent_dir/AGENT.md")" "$target_file"
            echo "  Linked: $agent_name.md"
        fi
    done
else
    echo "  Warning: $SOURCE_AGENTS_DIR not found"
fi

# 3. Optionally install AGENTS.md as CLAUDE.md
echo ""
if [ "$FULL_MODE" = true ]; then
    mkdir -p "$CONFIG_DIR"
    if [ "$TOOL" = "opencode" ]; then
        ln -sf "$SCRIPT_DIR/AGENTS.md" "$CONFIG_DIR/AGENTS.md"
        echo "Installed: AGENTS.md -> $CONFIG_DIR/AGENTS.md"
    else
        ln -sf "$SCRIPT_DIR/AGENTS.md" "$CONFIG_DIR/CLAUDE.md"
        echo "Installed: CLAUDE.md -> $CONFIG_DIR/CLAUDE.md"
    fi
else
    echo "Skipped CLAUDE.md installation (use --full to enable)"
fi

# 4. Check reference repo
echo ""
if [ -d "executor" ] && [ -d "models" ]; then
    echo "Detected cann-recipes-infer repo. Skill references will work directly."
else
    echo "Note: Not in cann-recipes-infer repo."
    echo "  Skills with repo-specific references (e.g. model path examples) may need"
    echo "  manual adaptation. Consider running from within the cann-recipes-infer repo."
fi

echo ""
echo "Installation complete!"
echo ""
echo "Usage:"
echo "  - Start optimization: invoke /model-infer-optimize skill"
echo "  - Available skills: model-infer-kvcache, model-infer-fusion, model-infer-graph-mode, etc."
