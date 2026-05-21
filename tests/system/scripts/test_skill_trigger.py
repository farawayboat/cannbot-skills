# -----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

"""Phase 3: Skill 触发评测

验证 skill 的 description 是否能让 OpenCode 在相关用户提问时正确触发（读取 SKILL.md
或调用 skill 工具），以及在无关提问时不会被误触发。

输入：tests/system/cases/<skill_name>_triggers.json
格式：
{
  "skill_name": "...",
  "trigger_threshold": 0.5,
  "runs_per_query": 3,
  "queries": [
    {"query": "...", "should_trigger": true},
    {"query": "...", "should_trigger": false}
  ]
}
"""

import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from conftest import (
    EVALS_CASES_DIR,
    REPO_ROOT,
    get_skill_path,
    get_skills_with_evals,
)
from opencode_runner import OpencodeRunner


logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s", stream=sys.stderr)
logger = logging.getLogger(__name__)


def get_skills_with_triggers() -> List[str]:
    """扫描 cases/ 目录，返回拥有 *_triggers.json 的 skill 列表"""
    if not EVALS_CASES_DIR.exists():
        return []
    skills = []
    for f in EVALS_CASES_DIR.iterdir():
        if f.is_file() and f.name.endswith("_triggers.json"):
            skill_name = f.name[: -len("_triggers.json")]
            skills.append(skill_name)
    return sorted(skills)


def load_triggers_json(skill_name: str) -> Optional[Dict[str, Any]]:
    """从 cases/<skill_name>_triggers.json 加载触发用例"""
    path = EVALS_CASES_DIR / f"{skill_name}_triggers.json"
    if not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        logger.error("Failed to load %s: %s", path, e)
        return None


@dataclass
class TriggerOutcome:
    """单次触发探测结果"""
    triggered: bool
    skill_leaked: bool = False
    error: str = ""


@dataclass
class TriggerEvalContext:
    """单条 trigger query 的评测上下文"""
    runner: OpencodeRunner
    query_item: Dict[str, Any]
    skill_name: str
    skill_dir: Path
    runs_per_query: int
    threshold: float


def _check_event_for_trigger(event: Dict[str, Any], skill_name: str,
                             skill_dir: Path) -> Optional[bool]:
    """检查单个 OpenCode 事件是否构成 skill 触发。

    返回 True 表示明确触发；None 表示该事件不提供结论。
    """
    if event.get("type") != "tool_use":
        return None
    part = event.get("part", {})
    raw_tool = part.get("tool", "")
    state = part.get("state", {})
    tool_input = state.get("input", {})

    if raw_tool == "skill":
        if skill_name in str(tool_input):
            return True

    if raw_tool == "read":
        file_path = tool_input.get("filePath", "") or tool_input.get("file_path", "")
        if "SKILL.md" in file_path and str(skill_dir) in str(file_path):
            return True
    return None


def _detect_trigger_from_stream(runner: OpencodeRunner, query: str,
                                skill_name: str, skill_dir: Path,
                                session_name: str) -> TriggerOutcome:
    """运行单条 query 并检测 skill 是否被触发"""
    outcome = TriggerOutcome(triggered=False)
    for chunk in runner.run_stream(prompt=query, session_name=session_name):
        chunk_type = chunk.get("type")
        if chunk_type == "json_output":
            event = chunk.get("data", {})
            hit = _check_event_for_trigger(event, skill_name, skill_dir)
            if hit:
                outcome.triggered = True
        elif chunk_type in ("error", "exception"):
            outcome.error = chunk.get("data", "")
            logger.error("[TRIGGER %s] %s", chunk_type.upper(), outcome.error)
    return outcome


def _evaluate_query(ctx: TriggerEvalContext) -> Dict[str, Any]:
    """对单个 query 重复运行 N 次，统计触发率"""
    query = ctx.query_item["query"]
    should_trigger = ctx.query_item["should_trigger"]

    triggers = 0
    errors: List[str] = []
    for i in range(ctx.runs_per_query):
        session_name = f"{ctx.skill_name}_trigger_{abs(hash(query)) % 10**6}_{i}"
        outcome = _detect_trigger_from_stream(
            ctx.runner, query, ctx.skill_name, ctx.skill_dir, session_name
        )
        if outcome.error:
            errors.append(outcome.error)
        if outcome.triggered:
            triggers += 1

    rate = triggers / ctx.runs_per_query if ctx.runs_per_query else 0.0
    if should_trigger:
        passed = rate >= ctx.threshold
    else:
        passed = rate <= (1.0 - ctx.threshold)

    return {
        "query": query,
        "should_trigger": should_trigger,
        "triggers": triggers,
        "runs": ctx.runs_per_query,
        "rate": round(rate, 3),
        "pass": passed,
        "errors": errors,
    }


def pytest_generate_tests(metafunc):
    """参数化注入 trigger 用例。"""
    if "trigger_case" not in metafunc.fixturenames:
        return

    skill_name = metafunc.config.getoption("--skill", None)
    skills = get_skills_with_triggers()

    cases = []
    ids = []
    for skill in skills:
        if skill_name and skill != skill_name:
            continue
        data = load_triggers_json(skill)
        if not data:
            continue
        skill_dir = get_skill_path(skill)
        if not skill_dir:
            continue
        for q in data.get("queries", []):
            cases.append({
                "skill_name": skill,
                "skill_dir": skill_dir,
                "query_item": q,
                "runs_per_query": data.get("runs_per_query", 3),
                "trigger_threshold": data.get("trigger_threshold", 0.5),
            })
            ids.append(f"{skill}::trig_{abs(hash(q['query'])) % 10**6}")

    metafunc.parametrize("trigger_case", cases, ids=ids, scope="function")


@pytest.fixture
def trigger_runner():
    runner = OpencodeRunner(
        keep_session=False,
        verbose=True,
        workdir=str(REPO_ROOT),
    )
    yield runner


def test_skill_trigger(trigger_case: Dict[str, Any], trigger_runner: OpencodeRunner):
    """触发评测主用例"""
    ctx = TriggerEvalContext(
        runner=trigger_runner,
        query_item=trigger_case["query_item"],
        skill_name=trigger_case["skill_name"],
        skill_dir=trigger_case["skill_dir"],
        runs_per_query=trigger_case["runs_per_query"],
        threshold=trigger_case["trigger_threshold"],
    )
    result = _evaluate_query(ctx)

    logger.info("[TRIGGER RESULT] %s", json.dumps(result, ensure_ascii=False))

    assert result["pass"], (
        f"Trigger check failed for skill={trigger_case['skill_name']}\n"
        f"  query: {result['query']}\n"
        f"  should_trigger={result['should_trigger']} "
        f"actual_rate={result['rate']} ({result['triggers']}/{result['runs']})"
    )
