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

为反映真实使用场景，每次 query 在独立沙箱中运行，沙箱内显式注入目标 skill +
若干干扰 skill；除验证目标命中率外，还检测是否误触发其他干扰 skill。

输入：tests/system/cases/<skill_name>_triggers.md
格式：YAML frontmatter 定义 trigger_threshold / runs_per_query /
distractor_count / distractor_skills / leak_tolerance；每条 query 以
`# Query <id>: <name>` 标题开头，含 `## Query` 与 `## Should Trigger` 两段。
解析逻辑见 triggers_parser.parse_triggers_md。
"""

import json
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import pytest

from conftest import (
    EVALS_CASES_DIR,
    FRAMEWORK_DIR,
    REPO_ROOT,
    get_all_skills,
    get_skill_path,
)
from opencode_runner import OpencodeRunner
from sandbox_manager import SandboxManager
from triggers_parser import parse_triggers_md


logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s", stream=sys.stderr)
logger = logging.getLogger(__name__)

DEFAULT_DISTRACTOR_COUNT = 5
DEFAULT_LEAK_TOLERANCE = 0.0


def get_skills_with_triggers() -> List[str]:
    """扫描 cases/ 目录，返回拥有 *_triggers.md 的 skill 列表"""
    if not EVALS_CASES_DIR.exists():
        return []
    skills = []
    for f in EVALS_CASES_DIR.iterdir():
        if f.is_file() and f.name.endswith("_triggers.md"):
            skill_name = f.name[: -len("_triggers.md")]
            skills.append(skill_name)
    return sorted(skills)


def load_triggers_md(skill_name: str) -> Optional[Dict[str, Any]]:
    """从 cases/<skill_name>_triggers.md 加载触发用例"""
    path = EVALS_CASES_DIR / f"{skill_name}_triggers.md"
    return parse_triggers_md(path)


@dataclass
class TriggerOutcome:
    """单次触发探测结果"""
    triggered: bool
    triggered_skills: List[str] = field(default_factory=list)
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
    known_skills: Set[str]
    leak_tolerance: float


def _resolve_skill_dir_rel(skill_path: Path) -> str:
    """从 skill 绝对路径推导 skill_dirs 中的父目录名（如 ops/ascendc-env-check → ops）"""
    return str(skill_path.resolve().relative_to(REPO_ROOT).parent)


def _select_distractors(target_skill: str, count: int,
                        explicit: Optional[List[str]]) -> List[Tuple[str, str, Path]]:
    """选择干扰 skill，返回 [(name, skill_dir_rel, src_path), ...]。

    优先选取与目标 skill 同 skill_dir_rel 目录下的（区分难度更高、更贴近真实场景）；
    若显式指定 distractor_skills 列表，则按其顺序解析、忽略 count。
    """
    if explicit:
        candidates = [s for s in explicit if s != target_skill]
    else:
        all_skills = [s for s in get_all_skills() if s != target_skill]
        target_path = get_skill_path(target_skill)
        if target_path:
            target_dir_rel = _resolve_skill_dir_rel(target_path)
            same_dir = [s for s in all_skills
                        if get_skill_path(s) and _resolve_skill_dir_rel(get_skill_path(s)) == target_dir_rel]
            others = [s for s in all_skills if s not in same_dir]
            candidates = same_dir + others
        else:
            candidates = all_skills
        candidates = candidates[:count]

    result: List[Tuple[str, str, Path]] = []
    for s in candidates:
        p = get_skill_path(s)
        if p:
            result.append((s, _resolve_skill_dir_rel(p), p))
    return result


def _match_skill_in_skill_tool(tool_input: Any, known_skills: Set[str]) -> Optional[str]:
    """从 skill 工具的 input 中识别命中的 skill 名"""
    tool_input_str = str(tool_input)
    return next((s for s in known_skills if s in tool_input_str), None)


def _match_skill_in_read_tool(tool_input: Dict[str, Any], known_skills: Set[str]) -> Optional[str]:
    """从 read 工具的 input（filePath/file_path）中识别命中的 skill 名"""
    file_path = tool_input.get("filePath", "") or tool_input.get("file_path", "")
    if "SKILL.md" not in file_path:
        return None
    parts = Path(file_path).parts
    if len(parts) < 2 or parts[-1] != "SKILL.md":
        return None
    candidate = parts[-2]
    return candidate if candidate in known_skills else None


def _extract_skill_from_event(event: Dict[str, Any],
                              known_skills: Set[str]) -> Optional[str]:
    """从单个 OpenCode 事件中识别被触发的 skill 名。无触发返回 None。"""
    if event.get("type") != "tool_use":
        return None
    part = event.get("part", {})
    raw_tool = part.get("tool", "")
    tool_input = part.get("state", {}).get("input", {})

    if raw_tool == "skill":
        return _match_skill_in_skill_tool(tool_input, known_skills)
    if raw_tool == "read":
        return _match_skill_in_read_tool(tool_input, known_skills)
    return None


def _detect_trigger_from_stream(runner: OpencodeRunner, query: str,
                                target_skill: str, known_skills: Set[str],
                                session_name: str) -> TriggerOutcome:
    """运行单条 query 并检测哪些 skill 被触发"""
    triggered: Set[str] = set()
    outcome = TriggerOutcome(triggered=False)
    for chunk in runner.run_stream(prompt=query, session_name=session_name):
        chunk_type = chunk.get("type")
        if chunk_type == "json_output":
            event = chunk.get("data", {})
            hit = _extract_skill_from_event(event, known_skills)
            if hit:
                triggered.add(hit)
        elif chunk_type in ("error", "exception"):
            outcome.error = chunk.get("data", "")
            logger.error("[TRIGGER %s] %s", chunk_type.upper(), outcome.error)

    outcome.triggered_skills = sorted(triggered)
    outcome.triggered = target_skill in triggered
    outcome.skill_leaked = bool(triggered - {target_skill})
    return outcome


def _evaluate_query(ctx: TriggerEvalContext) -> Dict[str, Any]:
    """对单个 query 重复运行 N 次，统计触发率与误触发率"""
    query = ctx.query_item["query"]
    should_trigger = ctx.query_item["should_trigger"]

    triggers = 0
    leaks = 0
    leaked_skills_all: Set[str] = set()
    errors: List[str] = []
    for i in range(ctx.runs_per_query):
        session_name = f"{ctx.skill_name}_trigger_{abs(hash(query)) % 10**6}_{i}"
        outcome = _detect_trigger_from_stream(
            ctx.runner, query, ctx.skill_name, ctx.known_skills, session_name,
        )
        if outcome.error:
            errors.append(outcome.error)
        if outcome.triggered:
            triggers += 1
        if outcome.skill_leaked:
            leaks += 1
            leaked_skills_all.update(set(outcome.triggered_skills) - {ctx.skill_name})

    runs = ctx.runs_per_query if ctx.runs_per_query else 1
    rate = triggers / runs
    leak_rate = leaks / runs

    if should_trigger:
        target_ok = rate >= ctx.threshold
    else:
        target_ok = rate <= (1.0 - ctx.threshold)
    leak_ok = leak_rate <= ctx.leak_tolerance

    return {
        "query": query,
        "should_trigger": should_trigger,
        "triggers": triggers,
        "leaks": leaks,
        "leaked_skills": sorted(leaked_skills_all),
        "runs": ctx.runs_per_query,
        "rate": round(rate, 3),
        "leak_rate": round(leak_rate, 3),
        "leak_tolerance": ctx.leak_tolerance,
        "distractors": sorted(ctx.known_skills - {ctx.skill_name}),
        "pass": target_ok and leak_ok,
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
        data = load_triggers_md(skill)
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
                "distractor_count": data.get("distractor_count", DEFAULT_DISTRACTOR_COUNT),
                "distractor_skills": data.get("distractor_skills"),
                "leak_tolerance": data.get("leak_tolerance", DEFAULT_LEAK_TOLERANCE),
            })
            ids.append(f"{skill}::trig_{abs(hash(q['query'])) % 10**6}")

    metafunc.parametrize("trigger_case", cases, ids=ids, scope="function")


def test_skill_trigger(trigger_case: Dict[str, Any]):
    """触发评测主用例：沙箱中注入干扰 skill 后运行 query"""
    skill_name = trigger_case["skill_name"]
    target_skill_dir = trigger_case["skill_dir"]
    target_dir_rel = _resolve_skill_dir_rel(target_skill_dir)

    distractors = _select_distractors(
        skill_name,
        trigger_case["distractor_count"],
        trigger_case.get("distractor_skills"),
    )
    known_skills: Set[str] = {skill_name} | {s for s, _, _ in distractors}

    sm = SandboxManager(FRAMEWORK_DIR)
    sm.ensure_sandbox_root()
    query_hash = abs(hash(trigger_case["query_item"]["query"])) % 10**6
    sandbox_path = sm.create_sandbox(f"{skill_name}_trigger", query_hash)
    SandboxManager.create_skills_tree(
        sandbox_path,
        [(skill_name, target_dir_rel, target_skill_dir)] + distractors,
    )

    runner = OpencodeRunner(
        keep_session=False,
        verbose=True,
        workdir=str(sandbox_path),
    )

    ctx = TriggerEvalContext(
        runner=runner,
        query_item=trigger_case["query_item"],
        skill_name=skill_name,
        skill_dir=sandbox_path / target_dir_rel / skill_name,
        runs_per_query=trigger_case["runs_per_query"],
        threshold=trigger_case["trigger_threshold"],
        known_skills=known_skills,
        leak_tolerance=trigger_case["leak_tolerance"],
    )
    result = _evaluate_query(ctx)

    logger.info("[TRIGGER RESULT] %s", json.dumps(result, ensure_ascii=False))

    assert result["pass"], (
        f"Trigger check failed for skill={skill_name}\n"
        f"  query: {result['query']}\n"
        f"  should_trigger={result['should_trigger']} "
        f"actual_rate={result['rate']} ({result['triggers']}/{result['runs']})\n"
        f"  leak_rate={result['leak_rate']} tolerance={result['leak_tolerance']} "
        f"leaked_skills={result['leaked_skills']}\n"
        f"  distractors={result['distractors']}"
    )
