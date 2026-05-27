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

格式说明（与 evals.md 结构对齐，但保留独立文件以分离 Phase 2 / Phase 3 用例）：
  - YAML frontmatter 只定义 skill_name
  - frontmatter 之后、首条 `# Case` 之前的 `## Config` 段定义 skill 维度默认值：
    trigger_threshold / runs_per_query / distractor_count / leak_tolerance /
    distractor_skills
  - 每条触发用例以 `# Case <id>: <name>` 标题开头
  - 用例内可选 `## Config` 段（case 维度覆盖 skill 维度），常用键：
      - Should Trigger: true / false（默认 true）
      - Max Tokens: <int>
      - Distractor Skills: a；b；c
  - `## Prompt` / `## Expected Output` / `## Expectations` 三个内容章节，
    与 evals.md 完全一致；Expectations 可省略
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

# distractor skills 字段允许的分隔符（中文全角分号 / 英文半角分号 / 中英文逗号）
_DISTRACTOR_SEP_RE = re.compile(r"[；;,，]")
# Config 行支持 `- Key: value` 与 `Key: value` 两种语法
_CONFIG_LINE_RE = re.compile(r"^(?:-\s*)?([^:]+?)\s*:\s*(.+)\s*$")


def _parse_frontmatter(content: str) -> dict:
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


def _strip_frontmatter(content: str) -> str:
    if not content.startswith("---"):
        return content
    end = content.find("---", 3)
    if end == -1:
        return content
    return content[end + 3:].lstrip("\n")


def _strip_block_separator(text: str) -> str:
    return re.sub(r'\n\s*-{3,}\s*$', '', text).strip()


def _parse_sections(block: str) -> Dict[str, str]:
    """将块按 ## <Section> 标题分割为 {section_name_lower: content}"""
    sections: Dict[str, str] = {}
    parts = re.split(r'^## ', block, flags=re.MULTILINE)
    for part in parts:
        part = part.strip()
        if not part:
            continue
        lines = part.split("\n", 1)
        section_name = lines[0].strip().lower()
        content = lines[1].strip() if len(lines) > 1 else ""
        sections[section_name] = _strip_block_separator(content)
    return sections


def _parse_config_lines(content: str) -> Dict[str, str]:
    """解析 ## Config 段键值对，兼容 `- Key: value` 与 `Key: value`"""
    config: Dict[str, str] = {}
    for line in content.strip().split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = _CONFIG_LINE_RE.match(stripped)
        if m:
            config[m.group(1).strip().lower()] = m.group(2).strip()
    return config


def _split_distractor_skills(raw: Any) -> Optional[List[str]]:
    """归一化 distractor_skills：字符串（多种分隔符）或列表"""
    if raw is None:
        return None
    if isinstance(raw, list):
        items = [str(x).strip() for x in raw]
    else:
        items = [s.strip() for s in _DISTRACTOR_SEP_RE.split(str(raw))]
    items = [s for s in items if s]
    return items or None


def _parse_bool(raw: Any, default: bool) -> bool:
    if raw is None:
        return default
    s = str(raw).strip().lower()
    if s in ("true", "yes", "1"):
        return True
    if s in ("false", "no", "0"):
        return False
    return default


def _parse_float(raw: Any, default: float) -> float:
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def _parse_int(raw: Any, default: int) -> int:
    if raw is None or raw == "":
        return default
    try:
        return int(float(raw))
    except (TypeError, ValueError):
        return default


def _split_case_blocks(body: str) -> List[str]:
    """按 # Case <id>: <name> 标题拆分正文为单个用例块。

    re.split 的首段始终是第一个 `# Case` 之前的内容（含 skill-level Config），
    必须显式丢弃，否则后续 case 与标题的索引会全部错位一格。
    """
    blocks = re.split(r'^# Case \d+:.*$', body, flags=re.MULTILINE)
    return [b.strip() for b in blocks[1:]]


def _extract_skill_config(body: str) -> Dict[str, str]:
    """frontmatter 之后、首条 `# Case` 之前的 `## Config` 块"""
    first_case = re.search(r'^# Case \d+:', body, flags=re.MULTILINE)
    head = body[:first_case.start()] if first_case else body
    sections = _parse_sections(head)
    return _parse_config_lines(sections.get("config", ""))


def _resolve_skill_defaults(skill_cfg: Dict[str, str], frontmatter: dict) -> Dict[str, Any]:
    """合并 frontmatter 与 skill-level Config 为默认值（Config 优先）"""
    src = {**frontmatter, **skill_cfg}
    distractor_raw = src.get("distractor_skills") if "distractor_skills" in src \
        else src.get("distractor skills")
    return {
        "trigger_threshold": _parse_float(
            src.get("trigger_threshold") or src.get("trigger threshold"),
            DEFAULT_TRIGGER_THRESHOLD,
        ),
        "runs_per_query": _parse_int(
            src.get("runs_per_query") or src.get("runs per query"),
            DEFAULT_RUNS_PER_QUERY,
        ),
        "distractor_count": _parse_int(
            src.get("distractor_count") or src.get("distractor count"),
            DEFAULT_DISTRACTOR_COUNT,
        ),
        "leak_tolerance": _parse_float(
            src.get("leak_tolerance") or src.get("leak tolerance"),
            DEFAULT_LEAK_TOLERANCE,
        ),
        "distractor_skills": _split_distractor_skills(distractor_raw),
    }


def _resolve_case_overrides(case_cfg: Dict[str, str],
                            skill_defaults: Dict[str, Any]) -> Dict[str, Any]:
    """case-level Config 覆盖 skill-level 默认值"""
    distractor_raw = case_cfg.get("distractor_skills") or case_cfg.get("distractor skills")
    case_distractors = _split_distractor_skills(distractor_raw)
    return {
        "should_trigger": _parse_bool(
            case_cfg.get("should_trigger") or case_cfg.get("should trigger"),
            default=True,
        ),
        "trigger_threshold": _parse_float(
            case_cfg.get("trigger_threshold") or case_cfg.get("trigger threshold"),
            skill_defaults["trigger_threshold"],
        ),
        "runs_per_query": _parse_int(
            case_cfg.get("runs_per_query") or case_cfg.get("runs per query"),
            skill_defaults["runs_per_query"],
        ),
        "leak_tolerance": _parse_float(
            case_cfg.get("leak_tolerance") or case_cfg.get("leak tolerance"),
            skill_defaults["leak_tolerance"],
        ),
        "distractor_skills": case_distractors if case_distractors is not None
                              else skill_defaults["distractor_skills"],
    }


def _parse_expectation_line(line: str) -> Optional[Dict[str, str]]:
    line = line.strip()
    m = re.match(r'^- *\[([a-z_]+)\] (.+)$', line)
    if not m:
        return None
    return {"type": m.group(1), "pattern": m.group(2).strip()}


def _parse_expectations(exp_raw: str) -> List[Dict[str, str]]:
    expectations: List[Dict[str, str]] = []
    for line in exp_raw.split("\n"):
        parsed = _parse_expectation_line(line)
        if parsed:
            expectations.append(parsed)
        elif line.strip():
            logger.debug("Unparseable expectation line: %s", line.strip())
    return expectations


def _parse_single_case(block: str, case_id: int, case_name: str,
                       skill_defaults: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """解析单条 trigger case 块"""
    sections = _parse_sections(block)
    prompt = sections.get("prompt", "").strip()
    if not prompt:
        logger.warning("Skipping Case %d (%s): empty 'Prompt' section", case_id, case_name)
        return None

    case_config = _parse_config_lines(sections.get("config", ""))
    overrides = _resolve_case_overrides(case_config, skill_defaults)

    item: Dict[str, Any] = {
        "id": case_id,
        "name": case_name,
        # 兼容历史字段名 `query`，便于 test_skill_trigger 使用
        "query": prompt,
        "prompt": prompt,
        "expected_output": sections.get("expected output", ""),
        "expectations": _parse_expectations(sections.get("expectations", "")),
    }
    item.update(overrides)
    return item


def parse_triggers_md(file_path: Path) -> Optional[Dict[str, Any]]:
    """
    解析 triggers.md 文件

    Returns:
        {
            "skill_name": "...",
            "trigger_threshold": 0.5,
            "runs_per_query": 3,
            "distractor_count": 5,
            "distractor_skills": [...] | None,
            "leak_tolerance": 0.0,
            "queries": [
                {"id": 1, "name": "...", "query": "...", "prompt": "...",
                 "should_trigger": True, "expected_output": "...",
                 "expectations": [...], "trigger_threshold": 0.5,
                 "runs_per_query": 3, "leak_tolerance": 0.0,
                 "distractor_skills": [...] | None}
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

    body = _strip_frontmatter(content)
    skill_cfg = _extract_skill_config(body)
    skill_defaults = _resolve_skill_defaults(skill_cfg, frontmatter)

    titles = re.findall(r'^# Case (\d+): (.+)$', body, re.MULTILINE)
    blocks = _split_case_blocks(body)

    queries: List[Dict[str, Any]] = []
    for idx, block in enumerate(blocks):
        cid = int(titles[idx][0]) if idx < len(titles) else (idx + 1)
        cname = titles[idx][1] if idx < len(titles) else ""
        parsed = _parse_single_case(block, cid, cname, skill_defaults)
        if parsed:
            queries.append(parsed)

    return {
        "skill_name": skill_name,
        "trigger_threshold": skill_defaults["trigger_threshold"],
        "runs_per_query": skill_defaults["runs_per_query"],
        "distractor_count": skill_defaults["distractor_count"],
        "distractor_skills": skill_defaults["distractor_skills"],
        "leak_tolerance": skill_defaults["leak_tolerance"],
        "queries": queries,
    }
