#!/usr/bin/env python3
"""
generate_knowledge_index.py — 生成 evolution-knowledge skill 的 INDEX.json

不像 evolution-strategies 有 frontmatter，evolution-knowledge 是纯文档库，
INDEX.json 仅记录路径、kind、所属 category，方便 source_key 反查和 LLM 导航。
"""

import json
from pathlib import Path

def _find_skill_root() -> Path:
    """探测 evolution-knowledge 目录（支持多种工具配置目录或本地路径）。"""
    # 优先检查本地路径（脚本在 skill 内部运行时）
    local = Path(__file__).resolve().parent.parent / "references"
    if local.exists():
        return local
    for root in [
        ".claude/skills", ".opencode/skills", ".trae/skills", ".trae-cn/skills",
        ".marscode/skills", ".cursor/skills", ".codex/skills", ".copilot/skills",
    ]:
        p = Path(root) / "evolution-knowledge/references"
        if p.exists():
            return p
    return local


SKILL_ROOT = _find_skill_root()
INDEX_PATH = SKILL_ROOT / "INDEX.json"

SKILL = "evolution-knowledge"

KIND_DIRS = {
    "dav2201": SKILL_ROOT / "dav2201",
    "dav3510": SKILL_ROOT / "dav3510",
}

# 已废弃、不再作为查询路径的目录（文件保留但不出现在索引中）
DEPRECATED_CATEGORIES = {"algorithm_insights"}


def discover():
    entries = []
    for kind, root in KIND_DIRS.items():
        if not root.exists():
            continue
        for md in sorted(root.rglob("*.md")):
            if md.name == "SOURCE_KEY.md":
                continue
            rel = md.relative_to(SKILL_ROOT).as_posix()
            # 排除已废弃目录
            if any(dep in rel for dep in DEPRECATED_CATEGORIES):
                continue
            # source_key 用不带后缀的相对路径作为标识
            key_path = rel[:-3]  # strip ".md"
            # 跳过 dav2201 / dav3510 顶层 INDEX.md 自身
            entry = {
                "source_key": f"{SKILL}#{key_path}",
                "kind": kind,
                "category": md.parent.name if md.parent != root else None,
                "is_index": md.name == "INDEX.md",
                "is_guide": md.name == "guide.md",
                "doc_path": rel,
            }
            entries.append(entry)
    return entries


def main():
    entries = discover()
    by_kind = {}
    for e in entries:
        by_kind.setdefault(e["kind"], 0)
        by_kind[e["kind"]] += 1

    index = {
        "skill": SKILL,
        "version": "1.0",
        "architectures": ["dav2201", "dav3510"],
        "categories": {
            "dav2201": ["proven_solutions"],
            "dav3510": ["hardware", "regbase_api", "vf_programming",
                   "optimization_patterns", "translation_rules"],
        },
        "stats": {**by_kind, "total": len(entries)},
        "entries": entries,
    }
    INDEX_PATH.write_text(
        json.dumps(index, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {INDEX_PATH}: total={len(entries)} ({by_kind})")


if __name__ == "__main__":
    main()
