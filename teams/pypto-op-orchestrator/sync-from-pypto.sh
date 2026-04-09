#!/bin/bash
# 从 pypto 仓库同步最新的 skills / agents / orchestrator 到 cannbot-skills
# 用法: bash sync-from-pypto.sh /path/to/pypto

set -e

PYPTO_DIR="${1:?用法: $0 /path/to/pypto}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CANNBOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

[ -d "$PYPTO_DIR/.agents/skills" ] || { echo "❌ $PYPTO_DIR/.agents/skills 不存在"; exit 1; }
[ -d "$PYPTO_DIR/.opencode/agents" ] || { echo "❌ $PYPTO_DIR/.opencode/agents 不存在"; exit 1; }

echo "pypto:   $PYPTO_DIR"
echo "cannbot: $CANNBOT_DIR"
echo ""

# Skills: 只同步 cannbot 中已有的
echo "=== Skills ==="
for dst in "$CANNBOT_DIR"/skills/pypto-*/; do
    [ -d "$dst" ] || continue
    name=$(basename "$dst")
    src="$PYPTO_DIR/.agents/skills/$name"
    if [ -d "$src" ]; then
        rm -rf "$dst"/* && cp -a "$src"/* "$dst/"
        echo "  ✅ $name"
    else
        echo "  ⚠️  $name: pypto 侧不存在，跳过"
    fi
done

# Agents: 只同步 cannbot 中已有的
echo ""
echo "=== Agents ==="
for dst in "$CANNBOT_DIR"/agents/pypto-*.md; do
    [ -f "$dst" ] || continue
    name=$(basename "$dst")
    src="$PYPTO_DIR/.opencode/agents/$name"
    if [ -f "$src" ]; then
        cp "$src" "$dst"
        echo "  ✅ $name"
    else
        echo "  ⚠️  $name not found in pypto"
    fi
done

# Orchestrator: AGENTS.md
echo ""
src="$1/.opencode/agents/pypto-op-orchestrator.md"
dst="$(cd "$SCRIPT_DIR" && pwd)/AGENTS.md"
if [ -f "$src" ]; then
    cp "$src" "$dst"
    echo "=== AGENTS.md ← pypto-op-orchestrator.md ✅ ==="
else
    echo "=== pypto-op-orchestrator.md not found, skipped ==="
fi

echo ""
echo "Done."
