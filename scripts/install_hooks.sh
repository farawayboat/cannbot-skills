#!/usr/bin/env bash
#
# install_hooks.sh — 将仓库内的 git hooks 安装到 .git/hooks/
#
# 使用方式：
#   bash scripts/install_hooks.sh
#
# 此脚本会在 .git/hooks/ 创建符号链接指向 scripts/git-hooks/ 下的脚本，
# 从而让团队共享同一份可版本化的 hook 源码。

set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || {
    echo "Error: not inside a git repository" >&2
    exit 1
}

HOOK_SRC_DIR="$REPO_ROOT/scripts/git-hooks"
HOOK_DST_DIR="$REPO_ROOT/.git/hooks"

if [[ ! -d "$HOOK_SRC_DIR" ]]; then
    echo "Error: hook source directory not found: $HOOK_SRC_DIR" >&2
    exit 1
fi

mkdir -p "$HOOK_DST_DIR"

installed=0
for src in "$HOOK_SRC_DIR"/*; do
    [[ -f "$src" ]] || continue
    hook_name="$(basename "$src")"
    dst="$HOOK_DST_DIR/$hook_name"

    # 确保源文件可执行
    chmod +x "$src"

    # 如果目标已存在且非符号链接，备份
    if [[ -e "$dst" && ! -L "$dst" ]]; then
        backup="$dst.backup.$(date +%Y%m%d%H%M%S)"
        echo "  ! existing hook backed up: $hook_name -> $(basename "$backup")"
        mv "$dst" "$backup"
    fi

    # 用相对路径符号链接（.git/hooks -> ../../scripts/git-hooks/<hook>）
    ln -sf "../../scripts/git-hooks/$hook_name" "$dst"
    echo "  ✓ installed: $hook_name"
    installed=$((installed + 1))
done

echo ""
echo "Installed $installed hook(s) from $HOOK_SRC_DIR"
echo "To uninstall, remove the symlinks in $HOOK_DST_DIR"
