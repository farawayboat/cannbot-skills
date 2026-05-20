#!/bin/bash
# Lingxi Evolution Lite Session Start Hook
# 在 session 启动时设置环境提示

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

HOOK_NAME="$1"

case "$HOOK_NAME" in
    session-start-lingxi)
        echo ""
        echo "=================================="
        echo "  Lingxi Evolution Lite"
        echo "  AscendC Operator Design → Translate → Evolve"
        echo "=================================="
        echo ""
        echo "Available Subagents:"
        echo "  - lingxi-designer    : TileLang design"
        echo "  - lingxi-translator  : AscendC translation"
        echo "  - lingxi-evolver     : Evolution variant execution"
        echo ""
        echo "Quick Start:"
        echo "  'Generate and optimize AscendC operator for /path/to/elu.py'"
        echo ""
        ;;
    *)
        echo "Unknown hook: $HOOK_NAME"
        exit 1
        ;;
esac
