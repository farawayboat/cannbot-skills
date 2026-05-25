# -----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

"""Generator script for skill test cases.

Reads SKILL.md and uses OpenCode CLI to produce both:
- <skill>_evals.json  (functional eval cases conforming to tests/system schema)
- <skill>_triggers.md (trigger detection cases in MD format)

Files are written to tests/system/cases/ relative to repo root.
"""

import argparse
import json
import logging
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from _skill_eval_shared import parse_skill_md
from conftest import EVALS_CASES_DIR, REPO_ROOT, get_skill_path


logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s", stream=sys.stderr)
logger = logging.getLogger(__name__)


TRIGGER_PROMPT_TEMPLATE = (
    "你是 skill 测试用例编写专家。请基于下方 skill 描述，编写一组高质量的触发测试用例，\n"
    "用于验证：当用户提问匹配 skill 触发条件时 AI 必须读取/调用该 skill；当用户提问\n"
    "不匹配时 AI 不应读取/调用该 skill。\n\n"
    "## Skill 信息\n"
    "Skill 名称：{name}\n"
    "Skill 描述：\n{description}\n\n"
    "## 编写要求\n\n"
    "### 总量要求\n"
    "- 共 20 条用例：正向 14 条（should_trigger=true）+ 负向 6 条（should_trigger=false）；\n"
    "- 严禁少于 20 条，也不要超过 20 条。\n\n"
    "### 正向用例（should_trigger=true，写 14 条）\n"
    "1. 必须**逐条覆盖**skill 描述中提到的所有典型触发场景、关键命令、关键环境变量、\n"
    "   关键文件路径或脚本——同一场景不要写超过 2 条；\n"
    "2. 每条 query 要使用真实开发者的口吻：含具体算子名（如 Add/Softmax/LayerNorm/MatMul）、\n"
    "   具体硬件平台（如昇腾 NPU/910B/310P/910Pro）、具体版本号（如 CANN 8.0.RC1/RC2）、\n"
    "   具体文件路径或环境变量符号；\n"
    "3. 覆盖不同表述形式：直接命令（\"请帮我创建\"）、提问（\"怎么做\"）、问题描述\n"
    "   （\"我遇到了 xxx 错误\"）、状态汇报（\"我刚装好 xxx\"），同一表述形式不要超过 5 条；\n"
    "4. 包含至少 3 条边界场景（与 skill 描述有部分语义重叠、表述间接但仍应触发）；\n"
    "5. 覆盖以下子类别（每类至少 2 条）：典型新建/检查、状态复查/重做、多设备或多模块、\n"
    "   错误驱动的排查、综合复合场景。\n\n"
    "### 负向用例（should_trigger=false，写 6 条）\n"
    "1. 2 条完全无关领域（如 Python 排序算法、前端 React 组件、数据库 SQL 查询）；\n"
    "2. 4 条关键词重合但不属于该 skill 范围的混淆用例——必须分别对应不同的邻近 skill\n"
    "   领域，例如该 skill 是\"环境检查\"则负向覆盖：算子接口文档查询、Tiling 设计、\n"
    "   精度调试、Runtime 崩溃调试等不同方向，避免负向之间内容重复。\n\n"
    "### 质量门槛\n"
    "- query 不少于 12 个中文字，不超过 60 个字；\n"
    "- 描述具体场景，禁止空泛短语（如\"帮我做点事\"）；\n"
    "- 不重复，不可只改 1-2 个字得到\"伪不同\"的用例；任意两条 query 的字面相似度\n"
    "  必须低于 70%。\n\n"
    "## 输出格式（严格遵守，不要 markdown 围栏，不要解释文字）\n"
    "{{\n"
    "  \"queries\": [\n"
    "    {{\"query\": \"...\", \"should_trigger\": true}},\n"
    "    {{\"query\": \"...\", \"should_trigger\": false}}\n"
    "  ]\n"
    "}}"
)


EVAL_PROMPT_TEMPLATE = (
    "你是 skill 功能评测用例编写专家。请基于下方 skill 描述，编写一组高质量的\n"
    "功能评测用例，用于验证 AI 在加载该 skill 后是否按 skill 规定的契约产出正确结果。\n\n"
    "## Skill 信息\n"
    "Skill 名称：{name}\n"
    "Skill 描述：\n{description}\n\n"
    "## 编写要求（一定要严格执行，否则用例会被丢弃）\n\n"
    "### 1. 用例数量与多样性\n"
    "- 共 6 条用例（id 从 1 开始连续递增）；\n"
    "- 至少覆盖以下 4 种场景：\n"
    "  a. 首次创建/初始化（最典型的使用方式）；\n"
    "  b. 状态更新/中间态（用户已完成部分步骤后的二次调用）；\n"
    "  c. 反例/边界（不符合 skill 触发条件时 AI 应主动拒绝创建副作用）；\n"
    "  d. 复杂场景（多阶段、多参数、含具体数据如误差值 2.3e-2、batch=32）；\n"
    "- 每条 prompt 必须代入具体业务上下文：算子名、平台、数值、错误信息等，\n"
    "  禁止泛泛的\"帮我做 xxx\"。\n\n"
    "### 2. prompt 字段（用户原话）\n"
    "- 用中文，使用真实开发者的口吻；\n"
    "- 长度 30~120 字；\n"
    "- 必须显式说明用户当前的状态、想要的产出形式（如\"在回复中展示完整内容\"）。\n\n"
    "### 3. expected_output 字段（验收契约）\n"
    "- 用中文详细列出 AI 回复中**必须包含的结构性内容**：\n"
    "  - 必须出现的 Markdown 标题（如 `## 进度`）；\n"
    "  - 必须出现的格式标记（如 `- [ ]`、`- [x]`）；\n"
    "  - 必须出现的数值/分数（如 `0/5`、`7/7`、`100%`）；\n"
    "  - 必须出现的业务关键词（如\"调试计数\"、\"误差分析\"、\"阻塞\"）；\n"
    "- 长度 60~200 字，必须比 prompt 更具体；\n"
    "- 禁止只写\"回复应该正确\"或\"应该回答用户问题\"这种空话。\n\n"
    "### 4. expectations 字段（自动断言）\n"
    "- 每条用例至少 3 条断言，至多 8 条；\n"
    "- 全部使用 {{\"type\": \"contains\", \"pattern\": \"...\"}} 或\n"
    "  {{\"type\": \"not_contains\", \"pattern\": \"...\"}} 格式；\n"
    "- pattern 必须是会**逐字出现**在 AI 回复中的短串，例如：\n"
    "  Markdown 标题（`## 待办事项`）、格式标记（`- [ ]`、`- [x]`）、\n"
    "  数值（`0/5`、`100%`）、领域关键词（`误差分析`、`调试计数`、`下一步`）；\n"
    "- pattern 必须与 expected_output 的描述对齐：expected_output 提到的关键章节、\n"
    "  数值、格式都要在 expectations 中体现；\n"
    "- 反例用例（场景 c）应至少有 2 条 not_contains 断言，明确禁止某些副作用输出。\n\n"
    "### 5. files 字段固定为空数组 []\n\n"
    "## 输出格式（严格遵守，不要 markdown 围栏，不要解释文字）\n"
    "{{\n"
    "  \"skill_name\": \"{name}\",\n"
    "  \"evals\": [\n"
    "    {{\n"
    "      \"id\": 1,\n"
    "      \"prompt\": \"...\",\n"
    "      \"expected_output\": \"...\",\n"
    "      \"files\": [],\n"
    "      \"expectations\": [\n"
    "        {{\"type\": \"contains\", \"pattern\": \"...\"}},\n"
    "        {{\"type\": \"contains\", \"pattern\": \"...\"}}\n"
    "      ]\n"
    "    }}\n"
    "  ]\n"
    "}}"
)


def _extract_json_object(text: str) -> Optional[Dict[str, Any]]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned).strip()
    for i, ch in enumerate(cleaned):
        if ch != "{":
            continue
        for j in range(len(cleaned), i, -1):
            try:
                return json.loads(cleaned[i:j])
            except json.JSONDecodeError:
                continue
    return None


def _extract_text_from_opencode_jsonl(stdout: str) -> str:
    """Concatenate text from OpenCode stream-json output."""
    pieces: List[str] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            evt = json.loads(line)
        except json.JSONDecodeError:
            continue
        if evt.get("type") == "text":
            t = evt.get("part", {}).get("text", "") or evt.get("text", "")
            if t:
                pieces.append(t)
    return "\n".join(pieces)


def _run_llm(prompt: str, workdir: Path, timeout: int = 180) -> Optional[str]:
    """Invoke OpenCode CLI and return the LLM text output."""
    cmd = [
        "opencode", "run", "--format", "json",
        "--dir", str(workdir),
        prompt,
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            timeout=timeout, cwd=str(workdir),
        )
    except subprocess.TimeoutExpired:
        logger.error("opencode call timed out (%ds)", timeout)
        return None
    if result.returncode != 0:
        logger.error("opencode call failed: %s", result.stderr[:400])
        return None
    return _extract_text_from_opencode_jsonl(result.stdout)


def _build_trigger_cases(name: str, description: str, workdir: Path) -> Optional[Dict[str, Any]]:
    prompt = TRIGGER_PROMPT_TEMPLATE.format(name=name, description=description)
    text = _run_llm(prompt, workdir)
    if not text:
        return None
    data = _extract_json_object(text)
    if not data or "queries" not in data:
        logger.error("Failed to parse trigger JSON from LLM output")
        return None
    return {
        "skill_name": name,
        "trigger_threshold": 0.5,
        "runs_per_query": 3,
        "queries": data["queries"],
    }


def _build_eval_cases(name: str, description: str, workdir: Path) -> Optional[Dict[str, Any]]:
    prompt = EVAL_PROMPT_TEMPLATE.format(name=name, description=description)
    text = _run_llm(prompt, workdir)
    if not text:
        return None
    data = _extract_json_object(text)
    if not data or "evals" not in data:
        logger.error("Failed to parse evals JSON from LLM output")
        return None
    data.setdefault("skill_name", name)
    return data


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    logger.info("Wrote %s", path)


def _derive_query_name(query: str, max_len: int = 24) -> str:
    """从 query 文本生成简短的 case 标题"""
    cleaned = re.sub(r'\s+', ' ', query.strip())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[:max_len].rstrip() + "…"


def _write_triggers_md(path: Path, data: Dict[str, Any]) -> None:
    """将 trigger 用例写入 MD 文件（YAML frontmatter + # Query N: name 段落）"""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = ["---", f"skill_name: {data['skill_name']}"]
    for key in ("trigger_threshold", "runs_per_query", "distractor_count", "leak_tolerance"):
        if key in data:
            lines.append(f"{key}: {data[key]}")
    if data.get("distractor_skills"):
        lines.append("distractor_skills:")
        for s in data["distractor_skills"]:
            lines.append(f"  - {s}")
    lines.append("---")
    lines.append("")

    for idx, q in enumerate(data.get("queries", []), start=1):
        query_text = q.get("query", "").strip()
        should = "true" if q.get("should_trigger") else "false"
        name = q.get("name") or _derive_query_name(query_text)
        lines.append(f"# Query {idx}: {name}")
        lines.append("")
        lines.append("## Query")
        lines.append("")
        lines.append(query_text)
        lines.append("")
        lines.append("## Should Trigger")
        lines.append("")
        lines.append(should)
        lines.append("")
        lines.append("---")
        lines.append("")

    # 去掉末尾多余的分隔线
    while lines and lines[-1] in ("", "---"):
        lines.pop()
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Wrote %s", path)


def generate_for_skill(skill_name: str, *, do_trigger: bool, do_eval: bool,
                       overwrite: bool) -> int:
    """Generate cases for one skill. Returns 0 on success, non-zero on failure."""
    skill_dir = get_skill_path(skill_name)
    if not skill_dir:
        logger.error("Skill not found: %s", skill_name)
        return 2

    name, description, _ = parse_skill_md(skill_dir)
    if not description:
        logger.error("Skill %s has empty description", skill_name)
        return 2

    if do_eval:
        eval_path = EVALS_CASES_DIR / f"{skill_name}_evals.json"
        if eval_path.exists() and not overwrite:
            logger.info("Skip existing %s (use --overwrite to regenerate)", eval_path)
        else:
            evals = _build_eval_cases(name, description, REPO_ROOT)
            if not evals:
                return 1
            _write_json(eval_path, evals)

    if do_trigger:
        trig_path = EVALS_CASES_DIR / f"{skill_name}_triggers.md"
        if trig_path.exists() and not overwrite:
            logger.info("Skip existing %s (use --overwrite to regenerate)", trig_path)
        else:
            triggers = _build_trigger_cases(name, description, REPO_ROOT)
            if not triggers:
                return 1
            _write_triggers_md(trig_path, triggers)

    return 0


def main():
    parser = argparse.ArgumentParser(description="Generate skill test cases via LLM")
    parser.add_argument("--skill", required=True, help="Target skill name")
    parser.add_argument("--trigger-only", action="store_true",
                        help="Only generate triggers MD")
    parser.add_argument("--evals-only", action="store_true",
                        help="Only generate evals JSON")
    parser.add_argument("--overwrite", action="store_true",
                        help="Regenerate even if target files exist")
    args = parser.parse_args()

    do_trigger = not args.evals_only
    do_eval = not args.trigger_only
    sys.exit(generate_for_skill(
        args.skill, do_trigger=do_trigger,
        do_eval=do_eval, overwrite=args.overwrite,
    ))


if __name__ == "__main__":
    main()
