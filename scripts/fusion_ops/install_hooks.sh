#!/bin/bash

# Install git pre-commit hooks for knowledge auto-compilation
# Usage: bash scripts/fusion_ops/install_hooks.sh

set -e

# Find repo root relative to script location
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../" && pwd)"

# Verify .git exists
if [ ! -d "$REPO_ROOT/.git" ]; then
    echo "Error: Not in a git repository (no .git/ directory found at $REPO_ROOT)"
    exit 1
fi

HOOKS_DIR="$REPO_ROOT/.git/hooks"
PRE_COMMIT_HOOK="$HOOKS_DIR/pre-commit"
HOOK_MARKER="# --- knowledge-compile-hook ---"

# Create hooks directory if it doesn't exist
mkdir -p "$HOOKS_DIR"

# Check if hook is already installed
if [ -f "$PRE_COMMIT_HOOK" ] && grep -q "$HOOK_MARKER" "$PRE_COMMIT_HOOK"; then
    echo "Knowledge compile hook already installed at $PRE_COMMIT_HOOK"
    exit 0
fi

# Hook block content
read -r -d '' HOOK_BLOCK <<'EOF' || true
# --- knowledge-compile-hook ---
if git diff --cached --name-only | grep -q "docs/knowledge/notes/"; then
    echo "Knowledge notes changed, recompiling..."
    python scripts/fusion_ops/compile_knowledge.py 2>&1 | tail -5
    git add docs/knowledge/compiled/
fi
# --- end knowledge-compile-hook ---
EOF

# Install hook
if [ -f "$PRE_COMMIT_HOOK" ]; then
    # Append to existing pre-commit hook
    echo "" >> "$PRE_COMMIT_HOOK"
    echo "$HOOK_BLOCK" >> "$PRE_COMMIT_HOOK"
    echo "Knowledge compile hook appended to existing $PRE_COMMIT_HOOK"
else
    # Create new pre-commit hook file
    {
        echo "#!/bin/bash"
        echo ""
        echo "$HOOK_BLOCK"
    } > "$PRE_COMMIT_HOOK"
    echo "Knowledge compile hook created at $PRE_COMMIT_HOOK"
fi

# Make hook executable
chmod +x "$PRE_COMMIT_HOOK"

echo "Hook installation completed successfully"
exit 0
