#!/usr/bin/env python3
"""
仓库管理简化脚本 - 自动清理重复内容、补全 agents 声明并同步依赖

等价 Python 移植版，零外部依赖。
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import json
from datetime import datetime
from pathlib import Path

# ===== 颜色输出 =====
RED = "\033[0;31m"
GREEN = "\033[0;32m"
YELLOW = "\033[1;33m"
BLUE = "\033[0;34m"
NC = "\033[0m"


def cprint(color: str, msg: str) -> None:
    print(f"{color}{msg}{NC}")


# ===== 全局配置 =====
SCRIPT_DIR = Path(__file__).resolve().parent
PUBLIC_REPO_URL = os.environ.get(
    "PUBLIC_REPO_URL", "https://gitcode.com/cann/skills.git"
)
PUBLIC_REPO_CACHE = Path(
    os.environ.get("PUBLIC_REPO_CACHE", str(SCRIPT_DIR / ".public-repo-cache"))
)
PUBLIC_REPO = Path(os.environ.get("PUBLIC_REPO", str(PUBLIC_REPO_CACHE)))
PRIVATE_REPO = Path(os.environ.get("PRIVATE_REPO", "."))

TEAM_AGENTS = {
    "ascendc-review-team": ["ascendc-ops-reviewer"],
    "ops-registry-invoke": [
        "ascendc-ops-architect",
        "ascendc-ops-developer",
        "ascendc-ops-reviewer",
        "ascendc-ops-tester",
    ],
    "ops-direct-invoke": [
        "ascendc-kernel-architect",
        "ascendc-kernel-developer",
        "ascendc-kernel-reviewer",
    ],
}


# ===== 工具函数 =====
def log(status: str, message: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cprint(BLUE, f"[{ts}] [{status}] {message}")


def is_protected(dep_name: str, dep_type: str) -> bool:
    whitelist_path = os.environ.get(
        "PRIVATE_PROTECT_LIST", str(SCRIPT_DIR / "private-protect.list")
    )
    whitelist = Path(whitelist_path)
    if not whitelist.is_file():
        return True
    try:
        text = whitelist.read_text(encoding="utf-8")
    except OSError:
        return False
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if re.match(
            rf"^\s*{re.escape(dep_type)}\s*:\s*{re.escape(dep_name)}\s*$", line
        ):
            return True
        if re.match(rf"^\s*{re.escape(dep_name)}\s*$", line):
            return True
    return False


def compute_dir_hash(dirpath: Path) -> str:
    if not dirpath.is_dir():
        return ""
    h = hashlib.sha256()
    files = sorted(
        f for f in dirpath.rglob("*") if f.is_file() and ".git" not in f.parts
    )
    for f in files:
        try:
            rel = str(f.relative_to(dirpath))
            h.update(rel.encode())
            h.update(f.read_bytes())
        except OSError:
            continue
    return h.hexdigest()


def parse_yaml_list(file_path: Path, key: str) -> list[str]:
    if not file_path.is_file():
        return []
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError:
        return []
    pattern = re.compile(rf"^{re.escape(key)}:\s*$")
    items: list[str] = []
    in_section = False
    for line in text.splitlines():
        if pattern.match(line):
            in_section = True
            continue
        if in_section:
            m = re.match(r"^  - (.+)$", line)
            if m:
                items.append(m.group(1).strip())
            elif line and not line[0].isspace():
                in_section = False
    return [i for i in items if i]


def _dep_path(base: Path, dep_name: str, dep_type: str) -> Path:
    p = base / f"{dep_type}s" / dep_name
    if p.is_dir() or p.is_file():
        return p
    f = base / f"{dep_type}s" / f"{dep_name}.md"
    if f.is_file():
        return f
    return p


def check_exists(dep_name: str, dep_type: str) -> bool:
    p = _dep_path(PRIVATE_REPO, dep_name, dep_type)
    return p.is_dir() or p.is_file()


def check_public_update(dep_name: str, dep_type: str) -> str:
    public_path = _dep_path(PUBLIC_REPO, dep_name, dep_type)
    private_path = _dep_path(PRIVATE_REPO, dep_name, dep_type)
    if not public_path.exists():
        return "NOT_IN_PUBLIC"
    if not private_path.exists():
        return "NOT_IN_PRIVATE"
    if public_path.is_dir() and private_path.is_dir():
        pub_hash = compute_dir_hash(public_path)
        prv_hash = compute_dir_hash(private_path)
        if pub_hash != prv_hash:
            return "UPDATED"
        return "NO_CHANGE"
    if public_path.is_file() and private_path.is_file():
        if public_path.read_bytes() != private_path.read_bytes():
            return "UPDATED"
        return "NO_CHANGE"
    return "UPDATED"


def parse_agent_skills(agent_name: str) -> list[str]:
    candidates = [
        PRIVATE_REPO / "agents" / agent_name / "AGENT.md",
        PRIVATE_REPO / "agents" / agent_name / f"{agent_name}.md",
        PRIVATE_REPO / "agents" / f"{agent_name}.md",
        PUBLIC_REPO / "agents" / agent_name / "AGENT.md",
        PUBLIC_REPO / "agents" / agent_name / f"{agent_name}.md",
        PUBLIC_REPO / "agents" / f"{agent_name}.md",
    ]
    for c in candidates:
        if c.is_file():
            return parse_yaml_list(c, "skills")
    return []


# ===== 核心业务 =====
def ensure_public_repo() -> None:
    global PUBLIC_REPO
    user_overrode = os.environ.get("PUBLIC_REPO") is not None
    if user_overrode and PUBLIC_REPO != PUBLIC_REPO_CACHE:
        if not PUBLIC_REPO.is_dir():
            cprint(RED, f"错误: 手动指定的开源仓路径不存在: {PUBLIC_REPO}")
            sys.exit(1)
        _detect_category_subdir()
        return

    cprint(BLUE, "=========================================")
    cprint(BLUE, "检查/拉取开源仓...")
    cprint(BLUE, f"仓库地址: {PUBLIC_REPO_URL}")
    cprint(BLUE, f"缓存路径: {PUBLIC_REPO_CACHE}")
    cprint(BLUE, "=========================================")

    cache = PUBLIC_REPO_CACHE
    if (cache / ".git").is_dir():
        cprint(BLUE, "发现本地缓存，正在拉取最新代码...")
        try:
            subprocess.run(
                ["git", "pull", "--rebase", "--quiet"],
                cwd=str(cache),
                capture_output=True,
                check=False,
            )
            cprint(GREEN, "\u2705 开源仓缓存已更新")
        except Exception:
            cprint(YELLOW, "\u26a0\ufe0f  git pull 失败，继续使用本地缓存")
    else:
        cprint(BLUE, "首次使用，正在克隆开源仓...")
        if cache.exists():
            shutil.rmtree(str(cache), ignore_errors=True)
        ret = subprocess.run(
            ["git", "clone", "--quiet", PUBLIC_REPO_URL, str(cache)],
            capture_output=True,
        )
        if ret.returncode != 0:
            cprint(RED, f"错误: 克隆开源仓失败: {PUBLIC_REPO_URL}")
            sys.exit(1)
        cprint(GREEN, "\u2705 开源仓克隆完成")

    PUBLIC_REPO = cache

    # Auto-detect new repo structure: skills/agents moved under ops/ subdirectory
    _detect_category_subdir()


def _detect_category_subdir() -> None:
    """If PUBLIC_REPO has a subdir (e.g. ops/) with significantly more skills/agents, redirect to it."""
    global PUBLIC_REPO

    # Count items in top-level skills/ and agents/
    top_skills = _names_in_dir(PUBLIC_REPO / "skills")
    top_agents = _names_in_dir(PUBLIC_REPO / "agents")
    top_total = len(top_skills) + len(top_agents)

    # Try well-known category subdirectories, pick the one with the most content
    best_subdir = None
    best_count = 0
    for subdir in ("ops", "model"):
        candidate = PUBLIC_REPO / subdir
        if not candidate.is_dir():
            continue
        sub_skills = _names_in_dir(candidate / "skills")
        sub_agents = _names_in_dir(candidate / "agents")
        sub_total = len(sub_skills) + len(sub_agents)
        if sub_total > best_count:
            best_count = sub_total
            best_subdir = subdir

    if best_subdir is not None and best_count > top_total:
        PUBLIC_REPO = PUBLIC_REPO / best_subdir
        cprint(BLUE, f"检测到新仓结构，使用子目录: {best_subdir}/ "
               f"(顶层 {top_total} 项 vs 子目录 {best_count} 项)")


def _names_in_dir(d: Path) -> set[str]:
    names: set[str] = set()
    if not d.is_dir():
        return names
    for item in d.iterdir():
        if item.is_dir():
            names.add(item.name)
        elif item.is_file() and item.suffix == ".md":
            names.add(item.stem)
    return names


def scan_duplicates() -> dict[str, list[str]]:
    result: dict[str, list[str]] = {"skill": [], "agent": [], "team": []}
    for dep_type in ("skill", "agent", "team"):
        priv_dir = PRIVATE_REPO / f"{dep_type}s"
        pub_dir = PUBLIC_REPO / f"{dep_type}s"
        priv_names = _names_in_dir(priv_dir)
        pub_names = _names_in_dir(pub_dir)
        result[dep_type] = sorted(priv_names & pub_names)
    return result


def clean_duplicates(dry_run: bool) -> None:
    cprint(BLUE, "=========================================")
    cprint(BLUE, "清理模式 - 删除重复内容")
    cprint(BLUE, "=========================================")

    if not PUBLIC_REPO.is_dir():
        cprint(RED, f"错误: 开源仓路径不存在: {PUBLIC_REPO}")
        sys.exit(1)

    dupes = scan_duplicates()
    total = sum(len(v) for v in dupes.values())
    if total == 0:
        cprint(GREEN, "\u2713 未发现重复内容")
        return

    cprint(YELLOW, "=== 发现重复内容 ===")
    print()
    for dep_type, names in dupes.items():
        if names:
            cprint(YELLOW, f"{dep_type.capitalize()}s ({len(names)} 个):")
            for n in names:
                print(f"  - {n}")
            print()

    cprint(YELLOW, f"总计: {total} 个重复项")
    print()

    cprint(BLUE, "开始处理...")
    deleted = 0
    protected = 0

    for dep_type, names in dupes.items():
        for name in names:
            target_dir = PRIVATE_REPO / f"{dep_type}s" / name
            target_file = PRIVATE_REPO / f"{dep_type}s" / f"{name}.md"
            if target_dir.is_dir():
                target = target_dir
            elif target_file.is_file():
                target = target_file
            else:
                continue
            if is_protected(name, dep_type):
                log("PROTECTED", f"{dep_type}/{name} (白名单保护)")
                cprint(GREEN, f"  \U0001f512 保留 {dep_type}/{name} (白名单保护)")
                protected += 1
            else:
                if dry_run:
                    cprint(YELLOW, f"  [dry-run] 将删除 {dep_type}/{name}")
                else:
                    if target.is_dir():
                        shutil.rmtree(str(target))
                    else:
                        target.unlink()
                    log("DELETED", f"{dep_type}/{name}")
                    cprint(GREEN, f"  \u2705 已删除 {dep_type}/{name}")
                deleted += 1

    print()
    cprint(GREEN, "=========================================")
    cprint(GREEN, f"清理完成！已删除 {deleted} 个，保护 {protected} 个")
    cprint(GREEN, "=========================================")


def sync_dependency(dep_name: str, dep_type: str, dry_run: bool) -> None:
    src_dir = PUBLIC_REPO / f"{dep_type}s" / dep_name
    src_file = PUBLIC_REPO / f"{dep_type}s" / f"{dep_name}.md"
    dst_dir = PRIVATE_REPO / f"{dep_type}s" / dep_name
    dst_file = PRIVATE_REPO / f"{dep_type}s" / f"{dep_name}.md"
    if dry_run:
        cprint(YELLOW, f"  [dry-run] 将同步 {dep_type}/{dep_name}")
        return
    if dst_dir.is_dir():
        shutil.rmtree(str(dst_dir))
    if dst_file.is_file():
        dst_file.unlink()
    dst_dir.parent.mkdir(parents=True, exist_ok=True)
    if src_dir.is_dir():
        shutil.copytree(str(src_dir), str(dst_dir))
    elif src_file.is_file():
        shutil.copy2(str(src_file), str(dst_file))
    log("SYNCED", f"{dep_type}/{dep_name}: -> {dst_dir}")
    if dep_type == "agent":
        sync_agent_skills(dep_name, dry_run)


def sync_agent_skills(agent_name: str, dry_run: bool) -> None:
    skills = parse_agent_skills(agent_name)
    if not skills:
        return
    for skill in skills:
        if not skill:
            continue
        skill_dir = PRIVATE_REPO / "skills" / skill
        if skill_dir.is_dir():
            status = check_public_update(skill, "skill")
            if status == "UPDATED":
                if is_protected(skill, "skill"):
                    cprint(
                        GREEN,
                        f"    \U0001f512  skill/{skill} (agent\u4f9d\u8d56) "
                        "\u767d\u540d\u5355\u4fdd\u62a4\uff0c\u8df3\u8fc7\u540c\u6b65",
                    )
                else:
                    cprint(
                        YELLOW,
                        f"    \u26a0\ufe0f  skill/{skill} "
                        "(agent\u4f9d\u8d56) \u5df2\u5b58\u5728\uff0c"
                        "\u5f00\u6e90\u4ed3\u6709\u66f4\u65b0 \u2192 \u81ea\u52a8\u8986\u76d6",
                    )
                    sync_dependency(skill, "skill", dry_run)
                    cprint(
                        GREEN,
                        f"    \u2705 skill/{skill} (agent\u4f9d\u8d56) \u5df2\u66f4\u65b0",
                    )
            else:
                cprint(
                    GREEN,
                    f"    \u2713  skill/{skill} (agent\u4f9d\u8d56) \u5df2\u5b58\u5728\uff0c\u65e0\u66f4\u65b0",
                )
        else:
            pub_skill = PUBLIC_REPO / "skills" / skill
            if pub_skill.is_dir():
                sync_dependency(skill, "skill", dry_run)
                cprint(
                    GREEN,
                    f"    \u2705 skill/{skill} (agent\u4f9d\u8d56) \u5df2\u540c\u6b65",
                )
            else:
                cprint(
                    BLUE,
                    f"    \u2139\ufe0f  skill/{skill} "
                    "(agent\u4f9d\u8d56) \u5f00\u6e90\u4ed3\u4e0d\u5b58\u5728\uff0c\u8df3\u8fc7",
                )


def process_dependencies(
    deps_json: dict, dep_type: str, team_name: str, dry_run: bool
) -> None:
    items = deps_json.get(f"{dep_type}s", [])
    if not items:
        cprint(BLUE, f"  \u65e0{dep_type}\u4f9d\u8d56")
        return
    for name in items:
        if not name:
            continue
        if check_exists(name, dep_type):
            status = check_public_update(name, dep_type)
            if status == "UPDATED":
                if is_protected(name, dep_type):
                    cprint(
                        GREEN,
                        f"  \U0001f512  {dep_type}/{name} "
                        "\u767d\u540d\u5355\u4fdd\u62a4\uff0c\u8df3\u8fc7\u540c\u6b65",
                    )
                else:
                    cprint(
                        YELLOW,
                        f"  \u26a0\ufe0f  {dep_type}/{name} "
                        "\u5df2\u5b58\u5728\uff0c\u5f00\u6e90\u4ed3\u6709\u66f4\u65b0 \u2192 \u81ea\u52a8\u8986\u76d6",
                    )
                    sync_dependency(name, dep_type, dry_run)
                    cprint(GREEN, f"  \u2705 {dep_type}/{name} \u5df2\u66f4\u65b0")
            elif status == "NO_CHANGE":
                cprint(
                    GREEN,
                    f"  \u2713  {dep_type}/{name} \u5df2\u5b58\u5728\uff0c\u65e0\u66f4\u65b0",
                )
            else:
                cprint(
                    BLUE,
                    f"  \u2139\ufe0f  {dep_type}/{name} \u79c1\u4ed3\u7279\u6709\uff0c\u8df3\u8fc7\u540c\u6b65",
                )
                if dep_type == "agent":
                    sync_agent_skills(name, dry_run)
        else:
            pub_path = _dep_path(PUBLIC_REPO, name, dep_type)
            if pub_path.is_dir() or pub_path.is_file():
                sync_dependency(name, dep_type, dry_run)
                cprint(GREEN, f"  \u2705 {dep_type}/{name} \u5df2\u540c\u6b65")
            else:
                priv_path = _dep_path(PRIVATE_REPO, name, dep_type)
                if dep_type == "agent" and (priv_path.is_dir() or priv_path.is_file()):
                    cprint(
                        BLUE,
                        f"  \u2139\ufe0f  {dep_type}/{name} "
                        "\u5f00\u6e90\u4ed3\u4e0d\u5b58\u5728\uff08\u79c1\u4ed3\u7279\u6709\uff09\uff0c"
                        "\u8df3\u8fc7 agent \u540c\u6b65",
                    )
                    sync_agent_skills(name, dry_run)
                else:
                    cprint(
                        BLUE,
                        f"  \u2139\ufe0f  {dep_type}/{name} "
                        "\u5f00\u6e90\u4ed3\u4e0d\u5b58\u5728\uff0c\u8df3\u8fc7",
                    )


def parse_all_dependencies(team_dir: Path) -> dict:
    agents_file = team_dir / "AGENTS.md"
    if not agents_file.is_file():
        return {"skills": [], "agents": [], "teams": []}
    return {
        "skills": parse_yaml_list(agents_file, "skills"),
        "agents": parse_yaml_list(agents_file, "agents"),
        "teams": parse_yaml_list(agents_file, "teams"),
    }


def check_agents_exist(agents: list[str]) -> bool:
    all_exist = True
    for agent in agents:
        priv = _dep_path(PRIVATE_REPO, agent, "agent")
        pub = _dep_path(PUBLIC_REPO, agent, "agent")
        if not priv.exists() and not pub.exists():
            cprint(
                RED,
                f"    \u274c {agent} \u4e0d\u5b58\u5728\u4e8e\u79c1\u4ed3\u6216\u5f00\u6e90\u4ed3",
            )
            all_exist = False
    if all_exist:
        cprint(GREEN, "    \u2705 \u6240\u6709 agents \u90fd\u5b58\u5728")
    return all_exist


def add_agents_to_team(team_dir: Path, agents: list[str], dry_run: bool) -> bool:
    agents_file = team_dir / "AGENTS.md"
    if not agents_file.is_file():
        cprint(RED, "    \u274c AGENTS.md \u4e0d\u5b58\u5728")
        return False

    try:
        content = agents_file.read_text(encoding="utf-8")
    except OSError:
        cprint(RED, "    \u274c \u65e0\u6cd5\u8bfb\u53d6 AGENTS.md")
        return False

    if re.search(r"^agents:", content, re.MULTILINE):
        cprint(
            YELLOW,
            "    \u26a0\ufe0f  \u5df2\u5b58\u5728 agents \u4f9d\u8d56\uff0c\u8df3\u8fc7",
        )
        return False

    if dry_run:
        cprint(YELLOW, f"    [dry-run] \u5c06\u6dfb\u52a0 agents: {', '.join(agents)}")
        return True

    lines = content.splitlines(keepends=True)
    new_lines: list[str] = []
    in_skills = False
    agents_inserted = False

    for line in lines:
        stripped = line.rstrip("\n").rstrip("\r")
        if re.match(r"^skills:", stripped):
            in_skills = True
            new_lines.append(line)
            continue
        if in_skills and not agents_inserted:
            if re.match(r"^  - ", stripped):
                new_lines.append(line)
                continue
            else:
                agents_block = "agents:\n"
                for a in agents:
                    agents_block += f"  - {a}\n"
                agents_block += "\n"
                new_lines.append(agents_block)
                agents_inserted = True
                in_skills = False
                new_lines.append(line)
                continue
        new_lines.append(line)

    if not agents_inserted:
        agents_block = "\nagents:\n"
        for a in agents:
            agents_block += f"  - {a}\n"
        new_lines.append(agents_block)

    try:
        agents_file.write_text("".join(new_lines), encoding="utf-8")
    except OSError as e:
        cprint(RED, f"    \u274c \u5199\u5165\u5931\u8d25: {e}")
        return False

    cprint(GREEN, "    \u2705 \u5df2\u6dfb\u52a0 agents \u4f9d\u8d56")
    return True


def add_agents_dependencies(target_team: str, dry_run: bool) -> None:
    cprint(BLUE, "=========================================")
    cprint(BLUE, "\u81ea\u52a8\u8865\u5168 Teams agents \u4f9d\u8d56")
    cprint(BLUE, "=========================================")

    changed = 0
    teams_dir = PRIVATE_REPO / "teams"
    if not teams_dir.is_dir():
        cprint(RED, "\u9519\u8bef: teams \u76ee\u5f55\u4e0d\u5b58\u5728")
        return

    for team_path in sorted(teams_dir.iterdir()):
        if not team_path.is_dir():
            continue
        team_name = team_path.name
        if target_team and team_name != target_team:
            continue

        cprint(BLUE, f"\U0001f4c2 Team: {team_name}")
        agents = TEAM_AGENTS.get(team_name)
        if agents is None:
            cprint(
                YELLOW,
                "  \u26a0\ufe0f  \u672a\u5b9a\u4e49 agents \u6620\u5c04\uff0c\u8df3\u8fc7",
            )
            print()
            continue

        cprint(BLUE, "  \u6620\u5c04\u7684 agents:")
        for a in agents:
            print(f"    - {a}")

        agents_md = team_path / "AGENTS.md"
        if agents_md.is_file():
            try:
                text = agents_md.read_text(encoding="utf-8")
                if re.search(r"^agents:", text, re.MULTILINE):
                    cprint(
                        GREEN,
                        "  \u2713  AGENTS.md \u5df2\u5305\u542b agents \u58f0\u660e\uff0c\u8df3\u8fc7",
                    )
                    print()
                    continue
            except OSError:
                pass

        check_agents_exist(agents)
        add_agents_to_team(team_path, agents, dry_run)
        changed += 1
        print()

    if changed > 0:
        cprint(
            GREEN,
            f"\u2705 \u5df2\u8865\u5168 {changed} \u4e2a Team \u7684 agents \u4f9d\u8d56",
        )
    else:
        cprint(
            GREEN,
            "\u2713  \u6240\u6709 Teams \u7684 agents \u4f9d\u8d56\u5df2\u5c31\u7eea",
        )
    print()


def sync_public_only(dry_run: bool) -> None:
    cprint(
        BLUE, "\n\U0001f4cb \u540c\u6b65\u5f00\u6e90\u4ed3\u72ec\u6709\u5185\u5bb9..."
    )
    synced = 0
    for dep_type in ("skill", "agent", "team"):
        pub_dir = PUBLIC_REPO / f"{dep_type}s"
        priv_dir = PRIVATE_REPO / f"{dep_type}s"
        if not pub_dir.is_dir():
            continue
        pub_names = _names_in_dir(pub_dir)
        priv_names = _names_in_dir(priv_dir)
        for name in sorted(pub_names - priv_names):
            sync_dependency(name, dep_type, dry_run)
            cprint(
                GREEN,
                f"  \u2705 {dep_type}/{name} \u5df2\u4ece\u5f00\u6e90\u4ed3\u540c\u6b65",
            )
            synced += 1
    if synced > 0:
        cprint(
            GREEN,
            f"  \u2705 \u65b0\u540c\u6b65 {synced} \u4e2a\u5f00\u6e90\u4ed3\u72ec\u6709\u9879",
        )
    else:
        cprint(
            GREEN,
            "  \u2713  \u65e0\u65b0\u589e\u5f00\u6e90\u4ed3\u72ec\u6709\u5185\u5bb9",
        )


def sync_dependencies(target_team: str, dry_run: bool) -> None:
    cprint(BLUE, "=========================================")
    cprint(
        BLUE,
        "\u540c\u6b65\u6a21\u5f0f - \u8865\u5168 Teams agents \u4f9d\u8d56 + \u540c\u6b65 Team \u4f9d\u8d56",
    )
    cprint(BLUE, "=========================================")
    print(f"\u5f00\u6e90\u4ed3: {PUBLIC_REPO}")
    print(f"\u79c1\u4ed3: {PRIVATE_REPO}")
    print(
        "\u66f4\u65b0\u7b56\u7565: \u68c0\u6d4b\u66f4\u65b0\u5e76\u63d0\u793a + \u81ea\u52a8\u8986\u76d6\uff08\u767d\u540d\u5355\u4fdd\u62a4\u9879\u8df3\u8fc7\uff09"
    )
    cprint(BLUE, "=========================================")

    if not PUBLIC_REPO.is_dir():
        cprint(
            RED,
            f"\u9519\u8bef: \u5f00\u6e90\u4ed3\u8def\u5f84\u4e0d\u5b58\u5728: {PUBLIC_REPO}",
        )
        sys.exit(1)

    teams_dir = PRIVATE_REPO / "teams"
    if not teams_dir.is_dir():
        cprint(RED, "\u9519\u8bef: \u672a\u627e\u5230 teams \u76ee\u5f55")
        sys.exit(1)

    team_dirs: list[Path] = []
    if target_team:
        p = teams_dir / target_team
        if p.is_dir():
            team_dirs.append(p)
    else:
        for d in sorted(teams_dir.iterdir()):
            if d.is_dir():
                team_dirs.append(d)

    if not team_dirs:
        cprint(RED, "\u9519\u8bef: \u672a\u627e\u5230 teams \u76ee\u5f55")
        sys.exit(1)

    for team_dir in team_dirs:
        if not (team_dir / "AGENTS.md").is_file():
            continue
        cprint(BLUE, f"\n\U0001f4c2 \u5904\u7406 Team: {team_dir.name}")
        deps = parse_all_dependencies(team_dir)

        cprint(BLUE, "  Skills:")
        process_dependencies(deps, "skill", team_dir.name, dry_run)

        cprint(BLUE, "  Agents:")
        process_dependencies(deps, "agent", team_dir.name, dry_run)

        cprint(BLUE, "  Teams:")
        process_dependencies(deps, "team", team_dir.name, dry_run)

    cprint(BLUE, "\n=========================================")
    cprint(GREEN, "\u540c\u6b65\u5b8c\u6210\uff01")
    cprint(BLUE, "=========================================")
    print()
    cprint(BLUE, "\U0001f4cb \u540c\u6b65\u6458\u8981:")
    print(
        "\uff08\u4ee5\u4e0a\u8f93\u51fa\u5df2\u5305\u542b\u5168\u90e8\u540c\u6b65\u8bb0\u5f55\uff09"
    )
    sync_public_only(dry_run)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="\u4ed3\u5e93\u7ba1\u7406\u7b80\u5316\u811a\u672c - \u81ea\u52a8\u6e05\u7406\u91cd\u590d\u5185\u5bb9\u3001\u8865\u5168 agents \u58f0\u660e\u5e76\u540c\u6b65\u4f9d\u8d56",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
\u73af\u5883\u53d8\u91cf:
  PUBLIC_REPO_URL    \u5f00\u6e90\u4ed3 Git \u5730\u5740\uff08\u9ed8\u8ba4: https://gitcode.com/cann/skills.git\uff09
  PUBLIC_REPO_CACHE  \u672c\u5730\u7f13\u5b58\u8def\u5f84\uff08\u9ed8\u8ba4: \u811a\u672c\u76ee\u5f55/.public-repo-cache\uff09
  PUBLIC_REPO        \u8986\u76d6\u5f00\u6e90\u4ed3\u672c\u5730\u8def\u5f84\uff08\u9ed8\u8ba4: \u4f7f\u7528\u7f13\u5b58\u8def\u5f84\uff09
  PRIVATE_REPO       \u79c1\u4ed3\u8def\u5f84\uff08\u9ed8\u8ba4: .)

\u793a\u4f8b:
  %(prog)s --clean             # \u6e05\u7406\u91cd\u590d\u5185\u5bb9
  %(prog)s --sync              # \u540c\u6b65\u4f9d\u8d56\uff08\u9ed8\u8ba4\uff09
  %(prog)s --all               # \u5b8c\u6574\u6d41\u7a0b
  %(prog)s --dry-run           # \u9884\u89c8\u6a21\u5f0f
  %(prog)s --team ops-registry-invoke  # \u53ea\u5904\u7406\u6307\u5b9a team
""",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--clean",
        action="store_true",
        help="\u6e05\u7406\u6a21\u5f0f\uff1a\u5220\u9664\u79c1\u4ed3\u4e2d\u4e0e\u5f00\u6e90\u4ed3\u91cd\u590d\u7684\u5185\u5bb9",
    )
    group.add_argument(
        "--sync",
        action="store_true",
        help="\u540c\u6b65\u6a21\u5f0f\uff1a\u81ea\u52a8\u8865\u5168 agents \u58f0\u660e + \u540c\u6b65 Team \u4f9d\u8d56\u7684\u5f00\u6e90\u5185\u5bb9\uff08\u9ed8\u8ba4\uff09",
    )
    group.add_argument(
        "--all",
        action="store_true",
        help="\u5b8c\u6574\u6a21\u5f0f\uff1a\u5148\u6e05\u7406\u91cd\u590d\uff0c\u518d\u8865\u5168 agents \u58f0\u660e\uff0c\u6700\u540e\u540c\u6b65\u4f9d\u8d56",
    )
    parser.add_argument(
        "--team",
        metavar="<name>",
        default="",
        help="\u53ea\u5904\u7406\u6307\u5b9a team",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="\u9884\u89c8\u6a21\u5f0f\uff0c\u4e0d\u5b9e\u9645\u4fee\u6539\u6587\u4ef6",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    mode = "sync"
    if args.clean:
        mode = "clean"
    elif args.all:
        mode = "all"
    elif args.sync:
        mode = "sync"

    ensure_public_repo()

    cprint(BLUE, "=========================================")
    cprint(BLUE, "\u4ed3\u5e93\u7ba1\u7406\u7b80\u5316\u811a\u672c")
    cprint(BLUE, "=========================================")
    print(f"\u5f00\u6e90\u4ed3: {PUBLIC_REPO}")
    print(f"\u79c1\u4ed3: {PRIVATE_REPO}")
    print(f"\u6a21\u5f0f: {mode}")
    if args.dry_run:
        print("\u9884\u89c8\u6a21\u5f0f: \u662f")
    if args.team:
        print(f"\u6307\u5b9a Team: {args.team}")
    cprint(BLUE, "=========================================")
    print()

    if mode == "clean":
        clean_duplicates(args.dry_run)
    elif mode == "sync":
        add_agents_dependencies(args.team, args.dry_run)
        sync_dependencies(args.team, args.dry_run)
    elif mode == "all":
        clean_duplicates(args.dry_run)
        print()
        add_agents_dependencies(args.team, args.dry_run)
        sync_dependencies(args.team, args.dry_run)

    print()
    cprint(GREEN, "=========================================")
    cprint(GREEN, "\u64cd\u4f5c\u5b8c\u6210\uff01")
    cprint(GREEN, "=========================================")


if __name__ == "__main__":
    main()
