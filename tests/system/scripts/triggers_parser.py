# -----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

"""
Triggers Markdown Parser — 将 MD 格式的触发用例文件解析为 dict

格式说明:
  - 文件使用 YAML frontmatter 定义 skill_name / trigger_threshold / runs_per_query
    / distractor_count / distractor_skills / leak_tolerance 等配置
  - 每条触发用例以 # Query <id>: <name> 标题开头
  - ## Query / ## Should Trigger 两个章节
  - Should Trigger 段内容为 true / false (大小写不敏感)
"""

import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

logger = logging.getLogger(__name__)

DEFAULT_TRIGGER_THRESHOLD = 0.5
DEFAULT_RUNS_PER_QUERY = 3
DEFAULT_DISTRACTOR_COUNT = 5
DEFAULT_LEAK_TOLERANCE = 0.0


def _parse_frontmatter(content: str) -> dict:
    """从 MD 内容中提取 YAML frontmatter"""
    if not content.startswith("---"):
        return {}
    end = content.find("---", 3)
    if end == -1:
        return {}
    try:
        return yaml.safe_load(content[3:end]) or {}
    except yaml.YAMLError:
        logger.warning("Failed to parse triggers frontmatter YAML")
        return {}


def _split_query_blocks(content: str) -> List[str]:
    """按 # Query <id>: <name> 标题拆分内容为单条 query 块"""
    body = content
    if content.startswith("---"):
        end = content.find("---", 3)
        if end != -1:
            body = content[end + 3:].lstrip("\n")

    blocks = re.split(r'^# Query \d+:.*$', body, flags=re.MULTILINE)
    return [b.strip() for b in blocks if b.strip()]


def _parse_query_title(line: str) -> tuple:
    """从 '# Query 1: 用例名称' 中提取 (id, name)"""
    m = re.match(r'^# Query (\d+): (.+)$', line.strip())
    if not m:
        return (0, "")
    return (int(m.group(1)), m.group(2).strip())


def _strip_block_separator(text: str) -> str:
    """去除块末尾的 markdown 水平分隔线 ---"""
    return re.sub(r'\n\s*-{3,}\s*$', '', text).strip()


def _parse_sections(block: str) -> Dict[str, str]:
    """将用例块按 ## <Section> 标题分割为 {section_name: content}"""
    sections = {}
    parts = re.split(r'^## ', block, flags=re.MULTILINE)
    for part in parts:
        part = part.strip()
        if not part:
            continue
        lines = part.split("\n", 1)
        section_name = lines[0].strip().lower()
        section_content = lines[1].strip() if len(lines) > 1 else ""
        sections[section_name] = _strip_block_separator(section_content)
    return sections


def _parse_should_trigger(raw: str) -> bool:
    """解析 should trigger 段：true / false (大小写不敏感)，取首个非空行做匹配"""
    if not raw:
        return False
    first_line = next((ln for ln in raw.splitlines() if ln.strip()), "").strip().lower()
    return first_line in ("true", "yes", "1")


def _parse_single_query(block: str, query_id: int, query_name: str) -> Optional[Dict[str, Any]]:
    """解析单条 trigger query 块"""
    sections = _parse_sections(block)
    query_text = sections.get("query", "").strip()
    should_raw = sections.get("should trigger", "")
    if not query_text:
        logger.warning("Skipping Query %d (%s): empty 'Query' section", query_id, query_name)
        return None
    return {
        "id": query_id,
        "name": query_name,
        "query": query_text,
        "should_trigger": _parse_should_trigger(should_raw),
    }


def parse_triggers_md(file_path: Path) -> Optional[Dict[str, Any]]:
    """
    解析 MD 触发用例文件

    Returns:
        {
            "skill_name": "...",
            "trigger_threshold": 0.5,
            "runs_per_query": 3,
            "distractor_count": 5,
            "distractor_skills": [...] | None,
            "leak_tolerance": 0.0,
            "queries": [
                {"id": 1, "name": "...", "query": "...", "should_trigger": True}
            ]
        }
        解析失败返回 None
    """
    if not file_path.exists():
        return None

    try:
        content = file_path.read_text(encoding="utf-8")
    except IOError as e:
        logger.error("Error reading %s: %s", file_path, e)
        return None

    frontmatter = _parse_frontmatter(content)
    skill_name = frontmatter.get("skill_name", "")
    if not skill_name:
        logger.warning("triggers.md missing skill_name: %s", file_path)

    titles = re.findall(r'^# Query (\d+): (.+)$', content, re.MULTILINE)
    blocks = _split_query_blocks(content)

    queries: List[Dict[str, Any]] = []
    for idx, block in enumerate(blocks):
        qid = int(titles[idx][0]) if idx < len(titles) else (idx + 1)
        qname = titles[idx][1] if idx < len(titles) else ""
        parsed = _parse_single_query(block, qid, qname)
        if parsed:
            queries.append(parsed)

    return {
        "skill_name": skill_name,
        "trigger_threshold": frontmatter.get("trigger_threshold", DEFAULT_TRIGGER_THRESHOLD),
        "runs_per_query": frontmatter.get("runs_per_query", DEFAULT_RUNS_PER_QUERY),
        "distractor_count": frontmatter.get("distractor_count", DEFAULT_DISTRACTOR_COUNT),
        "distractor_skills": frontmatter.get("distractor_skills"),
        "leak_tolerance": frontmatter.get("leak_tolerance", DEFAULT_LEAK_TOLERANCE),
        "queries": queries,
    }
