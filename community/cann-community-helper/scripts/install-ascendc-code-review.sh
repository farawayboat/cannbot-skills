#!/bin/bash
# Copyright (c) 2026 CANN MCP Contributors
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.
#
# AscendC Code Review Skill 安装脚本
# 从 gitcode.com/cann/skills 仓库安装 ascendc-code-review skill

set -e

# 配置
SKILL_NAME="ascendc-code-review"
REMOTE_REPO="https://gitcode.com/cann/skills.git"
TEMP_DIR="/tmp/cann-skills-temp-${SKILL_NAME}"
PROJECT_ROOT="$(git rev-parse --show-toplevel)"
TARGET_DIR="${PROJECT_ROOT}/.claude/skills/${SKILL_NAME}"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "========================================"
echo "AscendC Code Review Skill 安装脚本"
echo "========================================"
echo ""

# 检查是否已安装
if [ -d "$TARGET_DIR" ]; then
    echo -e "${YELLOW}[警告]${NC} ${SKILL_NAME} 已安装在: ${TARGET_DIR}"
    echo "如需重新安装，请先删除现有目录"
    echo ""
    read -p "是否删除并重新安装？(y/N): " confirm
    if [ "$confirm" = "y" ] || [ "$confirm" = "Y" ]; then
        rm -rf "$TARGET_DIR"
        echo -e "${GREEN}[完成]${NC} 已删除现有安装"
    else
        echo "安装取消"
        exit 0
    fi
fi

# 克隆远程仓库
echo -e "${YELLOW}[步骤 1]${NC} 克隆远程仓库..."
if [ -d "$TEMP_DIR" ]; then
    rm -rf "$TEMP_DIR"
fi
git clone --depth 1 "$REMOTE_REPO" "$TEMP_DIR"
echo -e "${GREEN}[完成]${NC} 仓库克隆成功"

# 检查源目录是否存在
SOURCE_DIR="${TEMP_DIR}/ops/skills/${SKILL_NAME}"
if [ ! -d "$SOURCE_DIR" ]; then
    echo -e "${RED}[错误]${NC} 未找到 ${SKILL_NAME} skill"
    echo "源目录不存在: ${SOURCE_DIR}"
    rm -rf "$TEMP_DIR"
    exit 1
fi

# 创建目标目录
echo -e "${YELLOW}[步骤 2]${NC} 创建目标目录..."
mkdir -p "${PROJECT_ROOT}/.claude/skills"
echo -e "${GREEN}[完成]${NC} 目录创建成功: ${PROJECT_ROOT}/.claude/skills"

# 复制 skill
echo -e "${YELLOW}[步骤 3]${NC} 复制 skill 文件..."
cp -r "$SOURCE_DIR" "$TARGET_DIR"
echo -e "${GREEN}[完成]${NC} Skill 复制成功"

# 清理临时目录
echo -e "${YELLOW}[步骤 4]${NC} 清理临时文件..."
rm -rf "$TEMP_DIR"
echo -e "${GREEN}[完成]${NC} 临时目录清理成功"

# 显示安装结果
echo ""
echo "========================================"
echo -e "${GREEN}安装完成！${NC}"
echo "========================================"
echo ""
echo "安装位置: ${TARGET_DIR}"
echo ""
echo "目录结构:"
ls -la "$TARGET_DIR"
echo ""
echo "使用方式: 在 Claude Code 中调用 /ascendc-code-review skill"