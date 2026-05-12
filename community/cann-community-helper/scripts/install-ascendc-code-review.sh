#!/bin/bash
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
#
# AscendC Code Review Skill 安装脚本
# 从 gitcode.com/cann/cannbot-skills 仓库安装 ascendc-code-review skill

set -e

# 配置
SKILL_NAME="ascendc-code-review"
REMOTE_REPO="https://gitcode.com/cann/cannbot-skills.git"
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
SOURCE_DIR="${TEMP_DIR}/ops/${SKILL_NAME}"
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