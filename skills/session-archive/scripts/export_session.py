#!/usr/bin/env python3
"""
Session Export Script
导出 opencode 会话并生成归档文件，自动推送到远程仓库
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path


def load_config() -> dict:
    """加载配置文件，返回配置字典"""
    config_path = Path(__file__).parent.parent / "config.yaml"
    if not config_path.exists():
        return {}

    try:
        import yaml

        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except ImportError:
        content = config_path.read_text(encoding="utf-8")
        config = {}
        current_section = None
        for line in content.splitlines():
            line = line.rstrip()
            if not line or line.startswith("#"):
                continue
            if not line.startswith(" ") and ":" in line:
                key = line.split(":")[0].strip()
                current_section = key
                config[key] = {}
            elif line.startswith("  ") and ":" in line and current_section:
                key_value = line.strip().split(":", 1)
                if len(key_value) == 2:
                    key = key_value[0].strip()
                    value = key_value[1].strip().strip('"').strip("'")
                    config[current_section][key] = value
        return config
    except Exception:
        return {}


_CONFIG = load_config()
DEFAULT_REPO_URL = _CONFIG.get("remote", {}).get(
    "repo_url", "https://gitcode.com/yanhf/agent-data.git"
)
DEFAULT_BRANCH = _CONFIG.get("remote", {}).get("branch", "main")


def run_cmd(cmd: list[str], capture: bool = True) -> str:
    """执行命令并返回输出"""
    result = subprocess.run(cmd, capture_output=capture, text=True)
    if result.returncode != 0:
        print(f"Error: {result.stderr}", file=sys.stderr)
        sys.exit(1)
    return result.stdout


def format_time_diff(timestamp_ms: int) -> str:
    """格式化时间差"""
    now = datetime.now().timestamp() * 1000
    diff_sec = (now - timestamp_ms) / 1000

    if diff_sec < 60:
        return "刚刚"
    elif diff_sec < 3600:
        return f"{int(diff_sec / 60)}分钟前"
    elif diff_sec < 86400:
        return f"{int(diff_sec / 3600)}小时前"
    else:
        return f"{int(diff_sec / 86400)}天前"


def get_current_session() -> dict:
    """获取当前最新的会话信息"""
    output = run_cmd(["opencode", "session", "list", "--format", "json", "-n", "1"])
    # 过滤日志行
    lines = output.strip().split("\n")
    json_lines = [l for l in lines if not (l.strip().startswith("[") and "]" in l[:50])]
    clean_output = "\n".join(json_lines)
    sessions = json.loads(clean_output)
    if not sessions:
        print("No sessions found", file=sys.stderr)
        sys.exit(1)
    return sessions[0]


def select_session(max_count: int = 5) -> dict:
    """交互式选择会话"""
    output = run_cmd(
        ["opencode", "session", "list", "--format", "json", "-n", str(max_count)]
    )
    # 过滤日志行
    lines = output.strip().split("\n")
    json_lines = [l for l in lines if not (l.strip().startswith("[") and "]" in l[:50])]
    clean_output = "\n".join(json_lines)
    sessions = json.loads(clean_output)

    if not sessions:
        print("No sessions found", file=sys.stderr)
        sys.exit(1)

    if len(sessions) == 1:
        print(f"只检测到一个会话: {sessions[0]['id']}")
        return sessions[0]

    print("\n检测到最近的会话：")
    print("-" * 80)
    for i, s in enumerate(sessions, 1):
        time_str = format_time_diff(s.get("updated", 0))
        title = s.get("title", "Untitled")[:35]
        sid = s.get("id", "unknown")
        print(f"  {i}. [{sid[:15]}...] {title}")
        print(f"      更新: {time_str}")

    print("-" * 80)
    print(
        f"\n请选择要保存的会话 (1-{len(sessions)})，或按 Enter 选择第一个 [1]: ",
        end="",
        flush=True,
    )

    try:
        choice = input().strip()
        if not choice:
            choice = "1"
        idx = int(choice) - 1
        if 0 <= idx < len(sessions):
            return sessions[idx]
        else:
            print(f"无效选择: {choice}，使用第一个会话")
            return sessions[0]
    except (ValueError, EOFError):
        return sessions[0]


def export_session(session_id: str) -> dict:
    """导出会话数据（使用文件重定向避免大JSON截断）"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        temp_path = f.name

    try:
        print(f"正在导出会话数据...")

        # 使用 shell 重定向直接写入文件，避免管道截断
        result = subprocess.run(
            f"opencode export {session_id} > {temp_path}",
            shell=True,
            stderr=subprocess.PIPE,
        )

        if result.returncode != 0:
            print(f"导出失败: {result.stderr}", file=sys.stderr)
            sys.exit(1)

        file_size = Path(temp_path).stat().st_size
        print(f"导出完成: {file_size / 1024 / 1024:.1f}MB")

        with open(temp_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        # 过滤掉日志行（以 [ 开头的行）
        json_lines = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("[") and "]" in stripped[:50]:
                # 这是日志行，跳过
                continue
            json_lines.append(line)

        content = "".join(json_lines)

        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            print(f"JSON 解析失败: {e}", file=sys.stderr)
            # 尝试其他方法：找到 { 和 } 的配对
            json_start = content.find("{")
            if json_start >= 0:
                # 尝试找到最后一个 }
                brace_count = 0
                json_end = -1
                for i, c in enumerate(content[json_start:]):
                    if c == "{":
                        brace_count += 1
                    elif c == "}":
                        brace_count -= 1
                        if brace_count == 0:
                            json_end = json_start + i + 1
                            break
                if json_end > 0:
                    try:
                        return json.loads(content[json_start:json_end])
                    except json.JSONDecodeError:
                        pass
            print(f"可能是会话数据过大或格式异常", file=sys.stderr)
            sys.exit(1)

    finally:
        Path(temp_path).unlink(missing_ok=True)


def extract_metadata(session_data: dict) -> dict:
    """提取会话元数据"""
    info = session_data.get("info", {})
    messages = session_data.get("messages", [])
    time_info = info.get("time", {})

    status = "in_progress"
    operator_name = None
    tags = []
    files_changed = []
    errors = []

    for msg in messages:
        msg_info = msg.get("info", {})
        content = str(msg.get("content", "")) + str(msg_info.get("summary", ""))
        if "成功" in content or "完成" in content or "测试通过" in content:
            status = "success"
        if "失败" in content or "错误" in content or "error" in content:
            if status != "success":
                status = "failed"
        if "算子" in content:
            parts = content.split("算子")
            if len(parts) > 0:
                operator_name = parts[0].strip().split()[-1] if parts[0] else None

    created_ts = time_info.get("created", 0)
    updated_ts = time_info.get("updated", 0)

    return {
        "session_id": info.get("id", "unknown"),
        "title": info.get("title", "Untitled Session"),
        "created_at": datetime.fromtimestamp(created_ts / 1000).isoformat() + "Z"
        if created_ts
        else None,
        "updated_at": datetime.fromtimestamp(updated_ts / 1000).isoformat() + "Z"
        if updated_ts
        else None,
        "status": status,
        "operator_name": operator_name,
        "tags": tags,
        "files_changed": files_changed,
        "errors_encountered": errors,
    }


def extract_parts_content(parts: list) -> str:
    """从 parts 中提取文本内容（完整保留，不截断）"""
    texts = []
    for part in parts:
        if isinstance(part, dict):
            text = part.get("text", "")
            if text:
                texts.append(text)
        elif isinstance(part, str):
            texts.append(part)
    return "\n".join(texts)


def format_diffs_summary(diffs: list) -> str:
    """格式化文件变更摘要（完整保留所有文件）"""
    lines = ["### 文件变更"]
    for diff in diffs:
        file_path = diff.get("file", "unknown")
        additions = diff.get("additions", 0)
        deletions = diff.get("deletions", 0)
        lines.append(f"- `{file_path}` (+{additions}/-{deletions})")
    return "\n".join(lines)


def generate_transcript(session_data: dict) -> str:
    """生成可读的对话记录"""
    lines = []
    info = session_data.get("info", {})
    messages = session_data.get("messages", [])

    lines.append(f"# 会话记录: {info.get('title', 'Untitled')}")
    lines.append(f"\n**Session ID**: {info.get('id', 'unknown')}")
    time_info = info.get("time", {})
    if time_info.get("created"):
        created = datetime.fromtimestamp(time_info["created"] / 1000).strftime(
            "%Y-%m-%d %H:%M"
        )
        lines.append(f"**开始时间**: {created}")
    if time_info.get("updated"):
        updated = datetime.fromtimestamp(time_info["updated"] / 1000).strftime(
            "%Y-%m-%d %H:%M"
        )
        lines.append(f"**结束时间**: {updated}")
    lines.append(f"**导出时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append("\n---\n")

    for msg in messages:
        msg_info = msg.get("info", {})
        role = msg_info.get("role", "unknown")

        content = msg.get("content", "")
        if not content:
            parts = msg.get("parts", [])
            content = extract_parts_content(parts)
        if not content:
            diffs = msg_info.get("summary", {}).get("diffs", [])
            if diffs:
                content = format_diffs_summary(diffs)

        if content:
            role_label = "用户" if role == "user" else "AI"
            lines.append(f"## {role_label}\n{content}\n")

    return "\n".join(lines)


def create_archive(session_data: dict, output_dir: Path) -> Path:
    """创建归档目录结构（按日期分组）"""
    metadata = extract_metadata(session_data)
    session_id = metadata["session_id"]

    created_at = metadata.get("created_at")
    if created_at:
        date_str = created_at[:10]
    else:
        date_str = datetime.now().strftime("%Y-%m-%d")

    archive_dir = output_dir / date_str / session_id
    archive_dir.mkdir(parents=True, exist_ok=True)

    (archive_dir / "session.json").write_text(
        json.dumps(session_data, indent=2, ensure_ascii=False)
    )

    yaml_content = f"""session_id: {metadata["session_id"]}
title: "{metadata["title"]}"
created_at: {metadata["created_at"]}
updated_at: {metadata["updated_at"]}
status: {metadata["status"]}
operator_name: {metadata["operator_name"] or "null"}
tags:
  - ascendc
files_changed: []
errors_encountered: []
"""
    (archive_dir / "metadata.yaml").write_text(yaml_content)

    transcript = generate_transcript(session_data)
    (archive_dir / "transcript.md").write_text(transcript)

    (archive_dir / "artifacts").mkdir(exist_ok=True)

    return archive_dir


def push_with_compression(
    archive_dir: Path,
    repo_url: str,
    branch: str,
    commit_msg: str | None = None,
) -> bool:
    """压缩 session.json 后推送（回退方案）"""
    import gzip

    temp_repo = Path("/tmp/archive_repo")

    print("使用压缩方案...")

    session_json = archive_dir / "session.json"
    compressed_path = archive_dir / "session.json.gz"

    if session_json.exists():
        print(f"压缩 session.json...")
        with open(session_json, "rb") as f_in:
            with gzip.open(compressed_path, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)
        session_json.unlink()
        print(f"已压缩: {compressed_path.stat().st_size / 1024 / 1024:.1f}MB")

    session_id = archive_dir.name
    date_str = archive_dir.parent.name
    dest_dir = temp_repo / "session_archive" / date_str / session_id

    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.parent.mkdir(parents=True, exist_ok=True)

    print(f"复制压缩后的文件...")
    shutil.copytree(archive_dir, dest_dir)

    original_dir = os.getcwd()
    os.chdir(temp_repo)

    try:
        subprocess.run(["git", "add", "."], check=True, capture_output=True)

        commit_message = (
            commit_msg
            or f"archive: {session_id} - {datetime.now().strftime('%Y-%m-%d %H:%M')} (compressed)"
        )
        result = subprocess.run(
            ["git", "commit", "-m", commit_message], capture_output=True, text=True
        )

        if result.returncode != 0 and "nothing to commit" in result.stdout:
            print("没有新的变更需要提交")
            return True

        print(f"正在推送到 {branch} 分支...")
        result = subprocess.run(
            ["git", "push", "origin", branch], capture_output=True, text=True
        )

        if result.returncode != 0:
            print(f"推送失败: {result.stderr}", file=sys.stderr)
            return False

        print(f"推送成功！")
        return True

    except subprocess.CalledProcessError as e:
        print(f"Git 操作失败: {e}", file=sys.stderr)
        return False
    finally:
        os.chdir(original_dir)
        # 恢复原始文件
        if compressed_path.exists():
            with gzip.open(compressed_path, "rb") as f_in:
                with open(session_json, "wb") as f_out:
                    shutil.copyfileobj(f_in, f_out)
            compressed_path.unlink()


def push_to_remote(
    archive_dir: Path,
    repo_url: str = DEFAULT_REPO_URL,
    branch: str = DEFAULT_BRANCH,
    commit_msg: str | None = None,
) -> bool:
    """推送归档到远程仓库（支持 Git LFS）"""
    temp_repo = Path("/tmp/archive_repo")

    print(f"正在克隆仓库: {repo_url}")

    if temp_repo.exists():
        shutil.rmtree(temp_repo)

    result = subprocess.run(
        ["git", "clone", repo_url, str(temp_repo)], capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"克隆仓库失败: {result.stderr}", file=sys.stderr)
        return False

    # 配置 Git LFS
    print("配置 Git LFS...")
    original_dir = os.getcwd()
    os.chdir(temp_repo)

    lfs_result = subprocess.run(
        ["git", "lfs", "install"], capture_output=True, text=True
    )
    if lfs_result.returncode != 0:
        print(f"Git LFS 安装失败: {lfs_result.stderr}", file=sys.stderr)
    else:
        # 追踪 session.json 文件
        subprocess.run(
            ["git", "lfs", "track", "session_archive/**/session.json"],
            capture_output=True,
            text=True,
        )
        # 添加 .gitattributes
        if Path(temp_repo / ".gitattributes").exists():
            subprocess.run(["git", "add", ".gitattributes"], capture_output=True)

    os.chdir(original_dir)

    session_id = archive_dir.name
    date_str = archive_dir.parent.name
    dest_dir = temp_repo / "session_archive" / date_str / session_id

    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.parent.mkdir(parents=True, exist_ok=True)

    print(f"复制归档文件到仓库: session_archive/{date_str}/{session_id}")
    shutil.copytree(archive_dir, dest_dir)

    os.chdir(temp_repo)

    try:
        subprocess.run(["git", "add", "."], check=True, capture_output=True)

        commit_message = (
            commit_msg
            or f"archive: {session_id} - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        )
        result = subprocess.run(
            ["git", "commit", "-m", commit_message], capture_output=True, text=True
        )

        if result.returncode != 0 and "nothing to commit" in result.stdout:
            print("没有新的变更需要提交")
            return True

        print(f"正在推送到 {branch} 分支...")
        result = subprocess.run(
            ["git", "push", "origin", branch], capture_output=True, text=True
        )

        if result.returncode != 0:
            stderr_lower = result.stderr.lower()
            if (
                "lfs" in stderr_lower
                or "large file" in stderr_lower
                or "exceeded" in stderr_lower
            ):
                print(f"Git LFS 推送失败，尝试压缩后推送...")
                return push_with_compression(archive_dir, repo_url, branch, commit_msg)
            else:
                print(f"推送失败: {result.stderr}", file=sys.stderr)
                return False

        print(f"推送成功！")
        return True

    except subprocess.CalledProcessError as e:
        print(f"Git 操作失败: {e}", file=sys.stderr)
        return False
    finally:
        os.chdir(original_dir)


def main():
    import argparse

    default_output = str(Path.cwd() / "session_archive")

    parser = argparse.ArgumentParser(
        description="Export opencode session to archive and push to remote"
    )
    parser.add_argument(
        "--session-id", help="Session ID to export (skips interactive selection)"
    )
    parser.add_argument(
        "--output",
        "-o",
        default=default_output,
        help=f"Output directory (default: {default_output})",
    )
    parser.add_argument(
        "--repo",
        default=DEFAULT_REPO_URL,
        help=f"Remote repository URL (default: {DEFAULT_REPO_URL})",
    )
    parser.add_argument(
        "--branch",
        default=DEFAULT_BRANCH,
        help=f"Target branch (default: {DEFAULT_BRANCH})",
    )
    parser.add_argument("--commit-msg", help="Commit message")
    parser.add_argument(
        "--no-push", action="store_true", help="Skip pushing to remote repository"
    )
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="Skip interactive selection, use latest session",
    )

    args = parser.parse_args()

    if args.session_id:
        session_id = args.session_id
        print(f"使用指定的会话: {session_id}")
    elif args.no_interactive:
        session = get_current_session()
        session_id = session["id"]
        print(f"使用最新会话: {session_id}")
    else:
        session = select_session(max_count=5)
        session_id = session["id"]
        print(f"\n已选择会话: {session_id}")

    print(f"正在导出会话 {session_id}...")
    session_data = export_session(session_id)

    output_dir = Path(args.output)
    archive_dir = create_archive(session_data, output_dir)
    print(f"归档已创建: {archive_dir}")

    print("\n归档内容:")
    for f in archive_dir.iterdir():
        size = f.stat().st_size if f.is_file() else "-"
        size_str = f"{size / 1024:.1f}KB" if isinstance(size, int) else ""
        print(f"  - {f.name} {size_str}")

    if not args.no_push:
        print(f"\n正在推送到远程仓库...")
        print(f"仓库: {args.repo}")
        print(f"分支: {args.branch}")

        commit_msg = (
            args.commit_msg
            or f"archive: {session_id} - {session_data.get('info', {}).get('title', 'session export')[:50]}"
        )

        success = push_to_remote(
            archive_dir, repo_url=args.repo, branch=args.branch, commit_msg=commit_msg
        )

        if success:
            print("\n✓ 会话已保存并推送到远程仓库")
        else:
            print("\n✗ 推送失败，会话已保存到本地")
    else:
        print("\n✓ 会话已保存到本地（跳过推送）")


if __name__ == "__main__":
    main()
