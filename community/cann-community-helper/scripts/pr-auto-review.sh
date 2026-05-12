#!/bin/bash
# PR 自动检视辅助脚本
# 用于自动化 worktree 管理、Gist 上传等流程

set -e

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# 参数验证
if [ -z "$1" ]; then
    echo -e "${RED}[错误]${NC} 缺少PR号参数"
    echo "用法: $0 <PR号> <命令> [参数]"
    exit 1
fi

# 配置
PR_NUMBER=$1
PROJECT_ROOT="$(git rev-parse --show-toplevel)"
WORKTREE_PATH="${PROJECT_ROOT}/.claude/worktrees/pr-review-${PR_NUMBER}"

# 函数：创建 worktree
create_worktree() {
    echo -e "${YELLOW}[步骤 1]${NC} 创建 worktree..."

    if [ -d "$WORKTREE_PATH" ]; then
        echo -e "${YELLOW}[警告]${NC} worktree 已存在: ${WORKTREE_PATH}"
        read -p "是否删除并重新创建？(y/N): " confirm
        if [ "$confirm" = "y" ]; then
            rm -rf "$WORKTREE_PATH"
            git worktree remove "$WORKTREE_PATH" 2>/dev/null || true
        else
            echo "使用现有 worktree"
            return 0
        fi
    fi

    mkdir -p "${PROJECT_ROOT}/.claude/worktrees"
    git worktree add "$WORKTREE_PATH"

    cd "$WORKTREE_PATH"
    git fetch upstream pull/${PR_NUMBER}/head:pr-${PR_NUMBER}-head || {
        echo -e "${RED}[错误]${NC} fetch PR 失败，请检查 upstream 配置"
        exit 1
    }
    git checkout pr-${PR_NUMBER}-head

    echo -e "${GREEN}[完成]${NC} worktree 创建成功: ${WORKTREE_PATH}"
}

# 函数：清理 worktree
cleanup_worktree() {
    echo -e "${YELLOW}[清理]${NC} 清理 worktree..."

    cd "$PROJECT_ROOT"

    # 删除临时分支
    git branch -D pr-${PR_NUMBER}-head 2>/dev/null || true

    # 删除 worktree
    git worktree remove "$WORKTREE_PATH" 2>/dev/null || true

    # 清理目录
    rm -rf "$WORKTREE_PATH"

    echo -e "${GREEN}[完成]${NC} worktree 已清理"
}

# 函数：上传 Gist
upload_gist() {
    local content=$1
    local description="PR #${PR_NUMBER} 代码检视报告"

    if [ -z "$GITCODE_TOKEN" ]; then
        echo -e "${RED}[错误]${NC} GITCODE_TOKEN 未配置"
        return 1
    fi

    RESPONSE=$(curl -s -X POST "https://api.gitcode.com/api/v5/gists" \
        -H "Authorization: Bearer ${GITCODE_TOKEN}" \
        -H "Content-Type: application/json" \
        --data-urlencode "files[review-report.md][content]=${content}" \
        -d "description=${description}")

    GIST_URL=$(echo "$RESPONSE" | grep -o '"html_url":"https://gitcode.com/snippets/[0-9]*"' | sed 's/"html_url":"//;s/"//' || true)

    if [ -n "$GIST_URL" ]; then
        echo "$GIST_URL"
        return 0
    else
        echo -e "${RED}[错误]${NC} Gist 上传失败"
        return 1
    fi
}

# 主逻辑
case "$2" in
    "create")
        create_worktree
        ;;
    "cleanup")
        cleanup_worktree
        ;;
    "upload-gist")
        upload_gist "$3"
        ;;
    *)
        echo "用法: $0 <PR号> <命令> [参数]"
        echo "命令: create | cleanup | upload-gist <内容>"
        exit 1
        ;;
esac