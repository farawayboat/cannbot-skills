#!/bin/bash
# Ascend C Fusion-Ops Team 环境初始化脚本
# 用法: ./references/setup/init.sh
#
# 功能: 自动检测环境，生成 config.yaml 到团队目录
# 注意: 本脚本只生成配置文件，不修改任何源码

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TEAM_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
CONFIG_FILE="$TEAM_DIR/config.yaml"

echo "========================================"
echo " Ascend C Fusion-Ops Team 环境初始化"
echo "========================================"
echo ""

# --- 1. 自动检测 ---

# 工作空间根目录 (teams 的上两级)
WORKSPACE_ROOT="$(cd "$TEAM_DIR/../.." && pwd)"

# 检测 ops 仓库
echo "检测算子仓库..."
REPOS=("ops-math" "ops-nn" "ops-cv" "ops-transformer")
OPS_MATH=""
OPS_NN=""
OPS_CV=""
OPS_TRANSFORMER=""
for repo in "${REPOS[@]}"; do
    # 搜索工作空间同级目录
    for search_dir in "$WORKSPACE_ROOT/.." "$WORKSPACE_ROOT"; do
        candidate="$(cd "$search_dir" 2>/dev/null && pwd)/$repo"
        if [ -d "$candidate" ]; then
            echo "  found $repo -> $candidate"
            case "$repo" in
                ops-math) OPS_MATH="$candidate" ;;
                ops-nn) OPS_NN="$candidate" ;;
                ops-cv) OPS_CV="$candidate" ;;
                ops-transformer) OPS_TRANSFORMER="$candidate" ;;
            esac
            break
        fi
    done
done

# 检测 CANN
echo ""
echo "检测 CANN 安装..."
CANN_HOME="${ASCEND_HOME_PATH:-}"
if [ -z "$CANN_HOME" ]; then
    for candidate in \
        /usr/local/Ascend/ascend-toolkit/latest \
        "$HOME/Ascend/ascend-toolkit/latest" \
        /usr/local/Ascend/latest; do
        if [ -d "$candidate" ]; then
            CANN_HOME="$candidate"
            break
        fi
    done
fi
if [ -n "$CANN_HOME" ] && [ -d "$CANN_HOME" ]; then
    echo "  found CANN -> $CANN_HOME"
else
    CANN_HOME="/usr/local/Ascend/ascend-toolkit/latest"
    echo "  CANN not found, using default: $CANN_HOME"
fi

# 检测 Python
echo ""
echo "检测 Python..."
PYTHON_BIN=""
for py in python3 python; do
    if command -v "$py" &>/dev/null; then
        PYTHON_BIN="$(command -v "$py")"
        PY_VERSION="$($py --version 2>&1)"
        echo "  found $PY_VERSION -> $PYTHON_BIN"
        break
    fi
done

# 安装 pyyaml
if [ -n "$PYTHON_BIN" ]; then
    echo ""
    echo "检查 pyyaml..."
    if $PYTHON_BIN -c "import yaml" 2>/dev/null; then
        echo "  pyyaml already installed"
    else
        echo "  installing pyyaml..."
        $PYTHON_BIN -m pip install pyyaml -q 2>/dev/null || \
            echo "  warning: failed to install pyyaml, please install manually"
    fi
fi

# --- 2. 生成 config.yaml ---

cat > "$CONFIG_FILE" << YAML
# 自动生成 - $(date +%Y-%m-%d)
# 重新运行 ./references/setup/init.sh 可更新

workspace_root: $WORKSPACE_ROOT

repos:
  ops_math: "${OPS_MATH:-}"
  ops_nn: "${OPS_NN:-}"
  ops_cv: "${OPS_CV:-}"
  ops_transformer: "${OPS_TRANSFORMER:-}"

cann:
  home: $CANN_HOME

python:
  bin: ${PYTHON_BIN:-python3}
YAML

# --- 3. Agent 注册（Claude Code 可选）---
echo ""
echo "注册 Claude 子 Agent（可选）..."
CLAUDE_AGENTS_DIR="$TEAM_DIR/.claude/agents"
AGENT_SOURCE_DIR="$WORKSPACE_ROOT/agents/ascendc-fusion-ops"

if [ -d "$AGENT_SOURCE_DIR" ]; then
    mkdir -p "$CLAUDE_AGENTS_DIR"
    LINKED=0
    for agent_file in "$AGENT_SOURCE_DIR"/ascendc-fusion-ops-*.md; do
        [ -f "$agent_file" ] || continue
        target="$CLAUDE_AGENTS_DIR/$(basename "$agent_file")"
        ln -sf "$agent_file" "$target"
        echo "  linked $(basename "$agent_file")"
        LINKED=$((LINKED + 1))
    done
    echo "  $LINKED agents registered to .claude/agents/ for Claude Code"
else
    echo "  agents/ascendc-fusion-ops/ not found, skipping agent registration"
fi

echo ""
echo "========================================"
echo " 初始化完成！"
echo "========================================"
echo ""
echo "  config.yaml:  $CONFIG_FILE"
echo "  工作空间:     $WORKSPACE_ROOT"
echo "  CANN 路径:    $CANN_HOME"
echo ""
echo "启动方式:"
echo "  Codex（推荐）:  cd $TEAM_DIR && codex"
echo "  Claude Code:    cd $TEAM_DIR && claude"
echo ""
echo "说明: Codex 直接读取当前目录 AGENTS.md，无需额外注册。"
echo "注意: 如果当前已在 Claude Code 会话中，请退出后重新启动以加载注册的 Agent。"
