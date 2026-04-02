#!/bin/bash
# Ascend C Agent 环境配置脚本
# 用法: ./references/setup/configure.sh
#
# 功能: 交互式收集环境路径，生成 config.yaml
# 注意: 本脚本只生成配置文件，不修改任何源码

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TEAM_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
CONFIG_FILE="$TEAM_DIR/config.yaml"

echo "========================================"
echo " Ascend C Agent 环境配置"
echo "========================================"
echo ""

# --- 1. 收集配置 ---

# 工作空间根目录
DEFAULT_WORKSPACE="$(dirname "$TEAM_DIR")"
read -rp "工作空间根目录 (包含 ops-math 等仓库的父目录) [$DEFAULT_WORKSPACE]: " WORKSPACE_ROOT
WORKSPACE_ROOT="${WORKSPACE_ROOT:-$DEFAULT_WORKSPACE}"

# 验证 ops 仓库
echo ""
echo "检测算子仓库..."
REPOS=("ops-math" "ops-nn" "ops-cv" "ops-transformer")
for repo in "${REPOS[@]}"; do
    if [ -d "$WORKSPACE_ROOT/$repo" ]; then
        echo "  ✓ $repo"
    else
        echo "  ✗ $repo (未找到，后续可手动配置)"
    fi
done

# CANN 路径
echo ""
DEFAULT_CANN="${ASCEND_HOME_PATH:-}"
if [ -z "$DEFAULT_CANN" ]; then
    for candidate in \
        /usr/local/Ascend/ascend-toolkit/latest \
        "$HOME/Ascend/ascend-toolkit/latest" \
        /usr/local/Ascend/latest; do
        if [ -d "$candidate" ]; then
            DEFAULT_CANN="$candidate"
            break
        fi
    done
fi
if [ -z "$DEFAULT_CANN" ]; then
    DEFAULT_CANN="/usr/local/Ascend/ascend-toolkit/latest"
fi
read -rp "CANN 安装路径 [$DEFAULT_CANN]: " CANN_HOME
CANN_HOME="${CANN_HOME:-$DEFAULT_CANN}"

if [ -d "$CANN_HOME" ]; then
    echo "  ✓ CANN 路径有效"
else
    echo "  ⚠ 路径不存在，请确认 CANN 已安装"
fi

# 可选: benchmark CANN
echo ""
read -rp "基准测试 CANN 路径 (可选，直接回车跳过): " CANN_BENCHMARK
CANN_BENCHMARK="${CANN_BENCHMARK:-}"

# 可选: opstest
echo ""
read -rp "OpTest/TBEToolkits 路径 (可选，直接回车跳过): " OPSTEST
OPSTEST="${OPSTEST:-}"

# 可选: opencode
echo ""
read -rp "OpenCode CLI 路径 (可选，直接回车跳过): " OPENCODE_BIN
OPENCODE_BIN="${OPENCODE_BIN:-}"

# --- 2. 生成 config.yaml ---

cat > "$CONFIG_FILE" << YAML
# 自动生成 - $(date +%Y-%m-%d)
# 重新运行 ./references/setup/configure.sh 可更新

workspace_root: $WORKSPACE_ROOT

repos:
  ops_math: ops-math
  ops_nn: ops-nn
  ops_cv: ops-cv
  ops_transformer: ops-transformer

cann:
  home: $CANN_HOME
  benchmark: "$CANN_BENCHMARK"

tools:
  opstest: "$OPSTEST"
  opencode_bin: "$OPENCODE_BIN"
YAML

echo ""
echo "========================================"
echo " 配置完成！"
echo "========================================"
echo ""
echo "  config.yaml:  $CONFIG_FILE"
echo "  工作空间:     $WORKSPACE_ROOT"
echo "  CANN 路径:    $CANN_HOME"
echo ""
echo "Python 脚本通过 scripts/fusion_ops/config.py 自动加载 config.yaml。"
echo "Agent prompts 中的路径由 Claude 在运行时从 config.yaml 解析。"
echo "如需修改配置，编辑 config.yaml 或重新运行 ./references/setup/configure.sh"
