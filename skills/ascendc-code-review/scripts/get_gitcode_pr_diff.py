#!/usr/bin/env python3
"""获取 GitCode PR Diff（无 token）

用法:
    python get_gitcode_pr_diff.py --repo <url> --pr <num> [--output <file>] [--stat] [--file-filter <pattern>]

支持的仓库:
    - cann/ops-transformer
    - cann/ops-math
    - cann/ops-nn
    - cann/ops-cv
    - 其他 gitcode.com/cann/* 下的仓库

示例:
    # ops-transformer 仓库
    python get_gitcode_pr_diff.py --repo https://gitcode.com/cann/ops-transformer --pr 3228

    # ops-math 仓库
    python get_gitcode_pr_diff.py --repo https://gitcode.com/cann/ops-math --pr 123 --stat

    # ops-nn 仓库
    python get_gitcode_pr_diff.py --repo https://gitcode.com/cann/ops-nn --pr 456 --file-filter "*.asc" --output diff.txt

与 ascendc-ops-reviewer 集成:
    python skills/ascendc-code-review/scripts/get_gitcode_pr_diff.py --repo <url> --pr <num>
"""

import argparse
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import tempfile

# 常量定义
ALLOWED_GITCODE_DOMAIN = "gitcode.com"
TEMP_DIR_PREFIX = "gitcode_pr_"


def parse_repo_url(url: str) -> tuple[str, str]:
    """解析仓库链接，返回 (owner, repo)

    支持格式:
        - https://gitcode.com/owner/repo
        - https://gitcode.com/owner/repo.git
        - https://gitcode.com/owner/repo/pulls/123

    Args:
        url: 仓库链接

    Returns:
        tuple[str, str]: (owner, repo)

    Raises:
        ValueError: 当 URL 格式不正确时抛出
    """
    # 验证 URL 格式 - 只允许 https://gitcode.com 开头
    if not url.startswith(f"https://{ALLOWED_GITCODE_DOMAIN}/"):
        raise ValueError(f"只支持 {ALLOWED_GITCODE_DOMAIN} 仓库，当前 URL: {url}")

    url = url.rstrip("/")

    # 使用更精确的正则移除末尾的 .git 和 /pulls/xxx
    url = re.sub(r"/pulls/\d+$", "", url)
    url = re.sub(r"\.git$", "", url)

    # 提取 owner/repo
    match = re.search(r"gitcode\.com/([^/]+)/([^/]+)", url)
    if not match:
        raise ValueError(f"无法从 URL 解析 owner/repo: {url}")

    owner = match.group(1)
    repo = match.group(2)

    return owner, repo


def run_git_command(
    cmd: list[str], cwd: str | None = None, check: bool = True
) -> subprocess.CompletedProcess:
    """执行 git 命令

    Args:
        cmd: git 命令列表
        cwd: 工作目录
        check: 是否检查返回码

    Returns:
        subprocess.CompletedProcess: 命令执行结果

    Raises:
        subprocess.CalledProcessError: 当命令执行失败且 check=True 时抛出
    """
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            check=check,
        )
        return result
    except subprocess.CalledProcessError as e:
        print(f"Git 命令失败: {' '.join(cmd)}", file=sys.stderr)
        print(f"工作目录: {cwd or '当前目录'}", file=sys.stderr)
        print(f"错误信息: {e.stderr}", file=sys.stderr)
        raise


def get_pr_diff_git(
    repo_url: str,
    pr_number: int,
    file_filter: str | None = None,
    stat_only: bool = False,
) -> str:
    """通过 git 命令获取 PR diff

    使用 GitCode 的 merge 引用获取正确的 PR diff：
    - refs/merge-requests/{PR}/merge 指向虚拟合并提交
    - 使用 git show merge_commit 获取 PR 实际变更

    Args:
        repo_url: 仓库链接（.git 格式）
        pr_number: PR 编号
        file_filter: 文件路径过滤模式（可选）
        stat_only: 是否仅返回统计信息

    Returns:
        str: PR diff 内容

    Raises:
        subprocess.CalledProcessError: 当 git 命令执行失败时抛出
    """
    # 参数验证
    if not isinstance(pr_number, int) or pr_number <= 0:
        raise ValueError(f"PR 编号必须是正整数，当前值: {pr_number}")

    temp_dir = tempfile.mkdtemp(prefix=TEMP_DIR_PREFIX)
    repo_dir = os.path.join(temp_dir, "repo")

    try:
        print("正在克隆仓库...", file=sys.stderr)
        run_git_command(
            [
                "git",
                "clone",
                "--bare",
                repo_url,
                repo_dir,
            ]
        )

        # 获取 PR merge 引用（虚拟合并提交）
        print(f"正在获取 PR #{pr_number} merge 引用...", file=sys.stderr)
        merge_ref = f"mr_{pr_number}_merge"
        run_git_command(
            [
                "git",
                "fetch",
                "origin",
                f"refs/merge-requests/{pr_number}/merge:{merge_ref}",
            ],
            cwd=repo_dir,
        )

        # 使用 git show 获取 PR diff（显示 merge 提交的变更）
        # 这会自动显示 PR 分支相对于 target 分支的实际变更
        print("正在生成 diff...", file=sys.stderr)

        if stat_only:
            result = run_git_command(
                ["git", "show", "-m", "--stat", merge_ref],
                cwd=repo_dir,
            )
        else:
            result = run_git_command(
                ["git", "show", "-m", merge_ref],
                cwd=repo_dir,
            )

        diff_content = result.stdout

        # git show -m 会为每个 parent 生成一个 diff
        # merge commit 有两个 parent：base 和 PR branch
        # 第一个 diff 是 merge^ (base) → merge，这是 PR 的实际变更
        # 第二个 diff 是 merge^2 (PR branch) → merge，这不是我们需要的
        # 我们只需要第一个 diff 部分
        if diff_content:
            # 按空行分割，第一个块是第一个 commit 的完整信息
            # 找到第二个 "commit " 开头的行，截断之前的内容
            lines = diff_content.splitlines(keepends=True)
            first_diff_lines: list[str] = []

            for line in lines:
                # 如果遇到第二个 commit 开头，停止
                if line.startswith("commit ") and first_diff_lines:
                    break
                first_diff_lines.append(line)

            if len(first_diff_lines) < len(lines):
                diff_content = "".join(first_diff_lines)

        # 应用文件过滤
        if file_filter and diff_content and not stat_only:
            filtered_lines: list[str] = []
            current_file: str | None = None
            include_file = False

            for line in diff_content.splitlines(keepends=True):
                if line.startswith("diff --git"):
                    # 新文件开始
                    match = re.search(r"diff --git a/(.*?) b/(.*)", line)
                    if match:
                        current_file = match.group(2)
                        include_file = bool(
                            current_file and fnmatch.fnmatch(current_file, file_filter)
                        )
                    else:
                        current_file = None
                        include_file = False

                if include_file:
                    filtered_lines.append(line)

            diff_content = "".join(filtered_lines)

        return diff_content

    finally:
        # 清理临时目录
        try:
            shutil.rmtree(temp_dir)
        except OSError as e:
            print(f"警告: 清理临时目录失败: {e}", file=sys.stderr)


def main() -> None:
    """主函数 - 解析命令行参数并获取 PR diff"""
    parser = argparse.ArgumentParser(
        description="获取 GitCode PR 的 diff 内容（无需 token）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # ops-transformer 仓库
  %(prog)s --repo https://gitcode.com/cann/ops-transformer --pr 3228
  %(prog)s --repo https://gitcode.com/cann/ops-transformer --pr 3228 --stat

  # ops-math 仓库
  %(prog)s --repo https://gitcode.com/cann/ops-math --pr 123 --output pr_123.diff

  # ops-nn 仓库
  %(prog)s --repo https://gitcode.com/cann/ops-nn --pr 456 --file-filter "*.asc"

  # ops-cv 仓库
  %(prog)s --repo https://gitcode.com/cann/ops-cv --pr 789 --stat --verbose
        """,
    )

    parser.add_argument(
        "--repo", required=True, help="仓库链接，如 https://gitcode.com/owner/repo"
    )
    parser.add_argument("--pr", required=True, type=int, help="PR 编号")
    parser.add_argument("--output", help="输出文件路径（默认输出到 stdout）")
    parser.add_argument(
        "--file-filter", help="文件路径过滤，支持通配符（如 *.asc、**/*.py）"
    )
    parser.add_argument("--stat", action="store_true", help="仅显示变更统计信息")
    parser.add_argument("--verbose", action="store_true", help="显示详细信息")

    args = parser.parse_args()

    # 解析仓库信息
    try:
        owner, repo = parse_repo_url(args.repo)
        repo_url = f"https://{ALLOWED_GITCODE_DOMAIN}/{owner}/{repo}.git"
    except ValueError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)

    if args.verbose:
        print(f"仓库: {owner}/{repo}", file=sys.stderr)
        print(f"PR: #{args.pr}", file=sys.stderr)

    # 获取 PR diff
    try:
        diff_content = get_pr_diff_git(
            repo_url=repo_url,
            pr_number=args.pr,
            file_filter=args.file_filter,
            stat_only=args.stat,
        )

        if not diff_content:
            print("未找到变更或 diff 为空", file=sys.stderr)
            sys.exit(0)

        # 输出结果
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(diff_content)
            if args.verbose:
                print(f"已写入: {args.output}", file=sys.stderr)
        else:
            print(diff_content)

    except Exception as e:
        print(f"获取 diff 失败: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
