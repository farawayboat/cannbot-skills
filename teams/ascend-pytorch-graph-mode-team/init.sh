#!/bin/bash
set -e

show_help() {
    cat << 'EOF'
PyTorch NPU Graph Mode (TorchAir) Environment Installer

Usage: init.sh [level] [namespace]

Arguments:
    level     - Installation level: "project" (default) or "user"
    namespace - (optional) namespace folder under opencode (default: script directory name)

Options:
    --help    - Show this help message

Examples:
    bash /path/to/init.sh                      # Install to current directory/.opencode/<namespace>/...
    bash /path/to/init.sh project              # Install to current directory/.opencode/<namespace>/...
    bash /path/to/init.sh user                 # Install to ~/.config/opencode/<namespace>/...
    bash /path/to/init.sh project my-namespace # Install under custom namespace

Installation paths:
    Project: <current directory>/.opencode/skills/<namespace>/
    User:    ~/.config/opencode/skills/<namespace>/
EOF
}

LEVEL="${1:-project}"
NAMESPACE="${2:-}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(pwd)"
ASCEND_AGENT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

if [ -z "$NAMESPACE" ]; then
    NAMESPACE="$(basename "$SCRIPT_DIR")"
fi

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
    OPENCODE_CONFIG_DIR="$HOME/.config/opencode"
else
    SKILLS_ROOT_DIR="$PROJECT_ROOT/.opencode/skills"
    OPENCODE_CONFIG_DIR="$PROJECT_ROOT/.opencode"
fi

# install namespace root to avoid collisions (namespace root contains skills/ and AGENTS.md)
BASE_NAMESPACE_DIR="$OPENCODE_CONFIG_DIR/$NAMESPACE"
SKILLS_NAMESPACE_DIR="$BASE_NAMESPACE_DIR/skills"
OPENCODE_NAMESPACE_DIR="$BASE_NAMESPACE_DIR"

echo "Installing PyTorch NPU Graph Mode (TorchAir) Environment..."
echo "  Level: $LEVEL"
echo "  Skills: $SKILLS_NAMESPACE_DIR"
echo "  Config: $OPENCODE_NAMESPACE_DIR"
echo ""

# --- Skills Installation (only team-specific skills) ---

TEAM_SKILLS=(
    "ascend-pytorch-npugraph-ex"
    "ascend-pytorch-max-autotune"
)

SOURCE_SKILLS_DIR="$ASCEND_AGENT_ROOT/skills"
echo "Installing skills from $SOURCE_SKILLS_DIR..."

if [ -d "$SOURCE_SKILLS_DIR" ]; then
    for skill_name in "${TEAM_SKILLS[@]}"; do
        skill_dir="$SOURCE_SKILLS_DIR/$skill_name"
        target_dir="$SKILLS_NAMESPACE_DIR/$skill_name"

        if [ ! -d "$skill_dir" ]; then
            echo "  Warning: $skill_name not found at $skill_dir, skipping"
            continue
        fi

        if [ -e "$target_dir" ]; then
            rm -rf "$target_dir"
            echo "  Removed existing: $skill_name"
        fi
        mkdir -p "$SKILLS_NAMESPACE_DIR"
        cp -r "$(realpath "$skill_dir")" "$target_dir"
        echo "  Copied: $skill_name"
    done
    echo ""
    echo "Skills installation complete!"
else
    echo "  Warning: $SOURCE_SKILLS_DIR not found, skipping skills installation"
fi

# --- AGENTS.md Installation ---

echo ""
echo "Installing AGENTS.md..."
mkdir -p "$OPENCODE_NAMESPACE_DIR"
cp "$SCRIPT_DIR/AGENTS.md" "$OPENCODE_NAMESPACE_DIR/AGENTS.md"
echo "  Copied: AGENTS.md -> $OPENCODE_NAMESPACE_DIR/AGENTS.md"

# --- Compatibility symlinks ---
# Ensure top-level skills index exists and symlink each installed skill into it so opencode can discover
mkdir -p "$SKILLS_ROOT_DIR"
for skill_name in "${TEAM_SKILLS[@]}"; do
    src="$SKILLS_NAMESPACE_DIR/$skill_name"
    link="$SKILLS_ROOT_DIR/$skill_name"
    if [ -e "$link" ]; then
        rm -rf "$link"
    fi
    if [ -e "$src" ]; then
        ln -sfn "$src" "$link"
        echo "  Symlinked: $link -> $src"
    fi
done

# Ensure root AGENTS.md points to namespaced AGENTS.md for compatibility
ROOT_AGENTS_MD="$OPENCODE_CONFIG_DIR/AGENTS.md"
if [ -e "$ROOT_AGENTS_MD" ]; then
    rm -f "$ROOT_AGENTS_MD"
fi
ln -sfn "$OPENCODE_NAMESPACE_DIR/AGENTS.md" "$ROOT_AGENTS_MD"
echo "  Symlinked: $ROOT_AGENTS_MD -> $OPENCODE_NAMESPACE_DIR/AGENTS.md"

# --- Summary ---

echo ""
echo "============================================"
echo "  Installation complete!"
echo "============================================"
echo ""
echo "Installed skills:"
for skill_name in "${TEAM_SKILLS[@]}"; do
    if [ -d "$SKILLS_NAMESPACE_DIR/$skill_name" ]; then
        echo "  ✓ $skill_name (installed under namespace: $NAMESPACE)"
    fi
done
echo ""
echo "Installed config:"
echo "  ✓ AGENTS.md -> $OPENCODE_NAMESPACE_DIR/AGENTS.md"
echo ""
echo "To start, run:"
echo "  opencode"
