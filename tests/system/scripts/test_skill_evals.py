# -----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

import json
import logging
import pytest
import sys
from pathlib import Path

logging.basicConfig(level=logging.DEBUG, format="%(levelname)s: %(message)s", stream=sys.stderr)
logger = logging.getLogger(__name__)
from typing import Dict, Any, List, Optional
from conftest import (
    get_skill_path, get_skills_with_evals, load_evals_json, REPO_ROOT,
    _get_opencode_text, _strip_markdown_fence
)

from opencode_runner import OpencodeRunner

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def extract_ai_text(full_output: str) -> str:
    """从 full_output 的 JSON 行中提取 AI 文本回复，便于问题定位"""
    texts = []
    for line in full_output.split("\n"):
        try:
            data = json.loads(line)
            if data.get("type") == "text":
                text = _get_opencode_text(data)
                if text:
                    texts.append(text)
        except json.JSONDecodeError:
            pass
    return "\n".join(texts) if texts else "(no text output extracted)"


def extract_reasoning(full_output: str) -> str:
    """从 full_output 的 JSON 事件中提取 AI 思考过程和工具调用"""
    parts = []
    for line in full_output.split("\n"):
        try:
            data = json.loads(line)
            if data.get("type") == "tool_use":
                tool = data.get("part", {}).get("tool", "")
                state = data.get("part", {}).get("state", {})
                status = state.get("status", "completed")
                parts.append(f"[调用工具: {tool}, 状态: {status}]")
            elif data.get("type") == "reasoning":
                text = _get_opencode_text(data)
                if text:
                    parts.append(f"[思考] {text[:500]}")
        except (json.JSONDecodeError, KeyError):
            pass
    return "\n".join(parts) if parts else "(无工具调用)"


REVIEW_RUBRIC = """
## 评分标准（总分 100，≥ 60 为通过）

### 信息覆盖度（0-40 分）
- 是否完整覆盖了预期回复中的所有关键要点
- 每遗漏一个重要要点扣 10-20 分

### 技术准确性（0-30 分）
- 技术信息是否正确，无错误或误导
- 命令、参数、版本号等信息是否准确

### 回复质量（0-20 分）
- 结构清晰、逻辑连贯
- 表达简洁、直接回应用户问题
- 无冗余或无关内容

### Token 消耗（0-10 分）
- 回复长度合理，无冗余啰嗦
- 思考过程中的工具调用是否必要、高效
- 过多冗余内容或无效工具调用应扣分

## 评审注意事项
- 不要求逐字匹配，语义覆盖即可
- 额外提供的合理信息不扣分
- reason 字段必须填写，逐一说明各维度的得分和扣分依据
"""


def create_review_prompt(
    original_prompt: str,
    ai_response: str,
    reasoning: str,
    expected_output: str
) -> str:
    """构造评测 session 的完整 prompt（评分机制 + 动态数据）"""
    return f"""你是一个技能测试评审员。请对以下 AI 对话进行评分和评审。
{REVIEW_RUBRIC}
## 待评审对话

### 用户原始问题
{original_prompt}

### AI 的思考过程与工具调用
{reasoning}

### AI 的最终回复
{ai_response}

### 预期回复应覆盖的要点
{expected_output}

请以 JSON 格式回复（只输出 JSON，不要其他内容）：
{{"status": "pass", "score": 85, "reason": "覆盖度(40/40): 完整覆盖预期要点; 准确性(25/30): 命令正确; 质量(12/20): 回复简洁; Token(8/10): 无冗余"}}
或
{{"status": "fail", "score": 35, "reason": "覆盖度(10/40): 遗漏要点...; 准确性(10/30): ...; 质量(10/20): ...; Token(5/10): ..."}}"""


def _extract_json_from_text(text: str) -> Optional[Dict[str, Any]]:
    """从混合文本中提取 JSON 评测结果，支持 markdown 代码块和裸 JSON"""
    import re

    # 策略1: 提取 markdown ```json ... ``` 代码块中的 JSON
    fence_pattern = re.compile(r'```(?:json)?\s*\n?(.*?)\n?```', re.DOTALL)
    for match in fence_pattern.finditer(text):
        try:
            result = json.loads(match.group(1).strip())
            if result.get("status") in ("pass", "fail"):
                return result
        except (json.JSONDecodeError, KeyError, TypeError):
            continue

    # 策略2: 查找文本中所有 JSON 对象，匹配包含 "status" 的
    brace_pattern = re.compile(r'\{[^{}]*"status"\s*:\s*"(?:pass|fail)"[^{}]*\}', re.DOTALL)
    for match in brace_pattern.finditer(text):
        try:
            result = json.loads(match.group())
            if result.get("status") in ("pass", "fail"):
                return result
        except (json.JSONDecodeError, KeyError, TypeError):
            continue

    # 策略3: 尝试将整个文本去 markdown 包裹后解析
    cleaned = _strip_markdown_fence(text)
    if cleaned != text:
        try:
            result = json.loads(cleaned)
            if result.get("status") in ("pass", "fail"):
                return result
        except (json.JSONDecodeError, KeyError, TypeError):
            pass

    return None


def parse_check_response(lines: List[str]) -> Dict[str, Any]:
    """从评测 session 的输出行中提取 status/reason，兼容 markdown 代码块包裹"""
    # 第一轮：按原有方式逐行解析
    for line in reversed(lines):
        try:
            data = json.loads(line)
            text = _get_opencode_text(data)
            if text and ("pass" in text or "fail" in text):
                result = _extract_json_from_text(text)
                if result:
                    return result
        except (json.JSONDecodeError, KeyError, TypeError):
            continue

    # 第二轮：汇总所有文本行后整体搜索 JSON
    all_text = ""
    for line in reversed(lines):
        try:
            data = json.loads(line)
            text = _get_opencode_text(data)
            if text:
                all_text = text + "\n" + all_text
        except (json.JSONDecodeError, KeyError, TypeError):
            continue

    if all_text:
        result = _extract_json_from_text(all_text)
        if result:
            return result

    return {"status": "error", "reason": "无法从评测 session 输出中解析判定结果"}


def validate_output(
        opencode_runner: OpencodeRunner,
        session_name: str,
        full_output: str,
        original_prompt: str = "",
        expected_output: Optional[str] = None,
        expectations: Optional[List[Dict[str, Any]]] = None,
        skill_dir: Optional[Path] = None,
        eval_id: Optional[str] = None,
        ai_text: str = "",
        truncate_len: int = 2000
) -> None:
    """
    通用输出验证函数

    Args:
        opencode_runner: OpencodeRunner实例
        session_name: 执行 session 名称
        full_output: 执行 session 的完整输出（JSON 行）
        original_prompt: 原始用户问题
        expected_output: 预期回复应覆盖的要点
        expectations: 期望列表，支持 contains/file_exists/not_contains
        skill_dir: skill目录路径，用于 file_exists 检查
        eval_id: eval ID，用于错误信息
        ai_text: 预提取的 AI 文本回复（避免重复解析）
        truncate_len: 截断输出长度
    """
    if not ai_text:
        ai_text = extract_ai_text(full_output)

    if expected_output:
        reasoning = extract_reasoning(full_output)

        logger.debug("--- AI REASONING ---")
        logger.debug(reasoning[:2000] if reasoning else "(无思考过程)")
        logger.debug("--- END AI REASONING ---")

        review_prompt = create_review_prompt(
            original_prompt=original_prompt,
            ai_response=ai_text[:truncate_len],
            reasoning=reasoning[:truncate_len],
            expected_output=expected_output
        )

        # 启动独立评测 session（不传 resume_session_id）
        logger.debug("--- REVIEW PROMPT ---")
        logger.debug(review_prompt)
        logger.debug("--- END REVIEW PROMPT ---")

        review_lines = []
        review_error = ""

        for chunk in opencode_runner.run_streaming(
                prompt=review_prompt,
                session_name=f"{session_name}_review"
        ):
            chunk_type = chunk.get("type")
            if chunk_type == "json_output":
                data = chunk.get("data", {})
                review_lines.append(json.dumps(data, ensure_ascii=False))
            elif chunk_type == "raw_output":
                review_lines.append(chunk.get("data", ""))
            elif chunk_type == "text":
                review_lines.append(chunk.get("text", ""))
            elif chunk_type == "error":
                review_error = chunk.get("data", "")
                logger.error("[REVIEW ERROR] %s", review_error)
            elif chunk_type == "exception":
                review_error = chunk.get("data", "")
                logger.error("[REVIEW EXCEPTION] %s", review_error)

        assert not review_error, f"Eval {eval_id}: review session error - {review_error}"

        opencode_runner.export_session_data(
            output_file=str(opencode_runner.session_dir / f"{session_name}_review_ses.json")
        )

        result = parse_check_response(review_lines)
        logger.info("[REVIEW RESULT] %s", json.dumps(result, ensure_ascii=False))

        if not result.get("reason"):
            assert False, (
                f"Eval {eval_id}: review result missing reason\n"
                f"Review output: {json.dumps(result, ensure_ascii=False)}"
            )

        if result.get("status") != "pass":
            reason = result["reason"]
            assert False, (
                f"Eval {eval_id}: expected_output check failed\n"
                f"Reviewer reason: {reason}\n"
                f"--- AI Response (by execution session) ---\n"
                f"{ai_text[:truncate_len]}\n"
                f"--- End AI Response ---"
            )

    if expectations:
        for exp in expectations:
            exp_type = exp.get("type")
            if exp_type == "contains":
                pattern = exp.get("pattern", "")
                if pattern not in full_output:
                    msg = (
                        f"Eval {eval_id}: expected pattern not found: '{pattern}'\n"
                        f"--- AI Response ---\n"
                        f"{ai_text[:truncate_len]}\n"
                        f"--- End AI Response ---"
                    )
                    assert False, msg
            elif exp_type == "file_exists":
                if skill_dir is None:
                    raise ValueError("skill_dir is required for file_exists expectation")
                file_path = skill_dir / exp.get("path", "")
                assert file_path.exists(), \
                    f"Eval {eval_id}: expected file not found: {file_path}"
            elif exp_type == "not_contains":
                pattern = exp.get("pattern", "")
                if pattern in full_output:
                    msg = (
                        f"Eval {eval_id}: unexpected pattern found: '{pattern}'\n"
                        f"--- AI Response ---\n"
                        f"{ai_text[:truncate_len]}\n"
                        f"--- End AI Response ---"
                    )
                    assert False, msg


def pytest_generate_tests(metafunc):
    if "eval_case" not in metafunc.fixturenames:
        return

    skill_name = metafunc.config.getoption("--skill", None)
    eval_id = metafunc.config.getoption("--eval-id", None)

    test_cases = []
    ids = []

    skills = get_skills_with_evals()

    for skill in skills:
        if skill_name and skill != skill_name:
            continue

        evals_data = load_evals_json(skill)
        if not evals_data:
            continue

        skill_dir = get_skill_path(skill)

        for eval_item in evals_data.get("evals", []):
            if eval_id and str(eval_item.get("id")) != str(eval_id):
                continue

            test_cases.append({
                "skill_name": skill,
                "eval": eval_item,
                "skill_dir": skill_dir
            })
            ids.append(f"{skill}::eval_{eval_item.get('id')}")

    metafunc.parametrize("eval_case", test_cases, ids=ids, scope="function")


@pytest.fixture
def opencode_runner():
    runner = OpencodeRunner(
        keep_session=False,
        verbose=True,
        workdir=str(REPO_ROOT)
    )
    yield runner


def test_eval_case(eval_case: Dict[str, Any], opencode_runner: OpencodeRunner):
    skill_name = eval_case["skill_name"]
    eval_data = eval_case["eval"]
    skill_dir = eval_case["skill_dir"]

    eval_id = eval_data.get("id")
    prompt = eval_data.get("prompt", "")
    expected_output = eval_data.get("expected_output", "")
    expectations = eval_data.get("expectations", [])

    assert prompt, f"Eval {eval_id}: prompt is required"

    logger.info("=" * 60)
    logger.info("[%s] 评测用例 %s 开始执行", skill_name, eval_id)
    logger.info("=" * 60)

    logger.debug("--- INPUT PROMPT ---")
    logger.debug(prompt)
    logger.debug("--- END INPUT PROMPT ---")
    if expected_output:
        logger.debug("--- EXPECTED OUTPUT ---")
        logger.debug(expected_output)
        logger.debug("--- END EXPECTED OUTPUT ---")

    session_name = f"{skill_name}_case_{eval_id}"

    output_lines = []
    error_output = ""
    session_file = None
    success = True

    for chunk in opencode_runner.run_stream(
            prompt=prompt,
            skill=str(skill_dir),
            session_name=session_name
    ):
        chunk_type = chunk.get("type")

        if chunk_type == "json_output":
            data = chunk.get("data", {})
            output_lines.append(json.dumps(data, ensure_ascii=False))
        elif chunk_type == "raw_output":
            output_lines.append(chunk.get("data", ""))
        elif chunk_type == "error":
            error_msg = chunk.get("data", "")
            logger.error("[ERROR] %s", error_msg)
            error_output = error_msg
            success = False
        elif chunk_type == "complete":
            session_file = chunk.get("session_file")
            success = chunk.get("returncode", 0) == 0
        elif chunk_type == "exception":
            error_output = chunk.get("data", "")
            logger.error("[EXCEPTION] %s", error_output)
            success = False

    full_output = "\n".join(output_lines)

    assert success, f"Eval {eval_id}: opencode run failed - {error_output}"

    ai_text = extract_ai_text(full_output)
    logger.debug("--- AI Response (eval %s) ---", eval_id)
    logger.debug(ai_text[:1000])
    logger.debug("--- End AI Response ---")

    # 导出执行 session 完整对话
    opencode_runner.export_session_data(
        output_file=str(opencode_runner.session_dir / f"{session_name}_ses.json")
    )

    validate_output(
        opencode_runner=opencode_runner,
        session_name=session_name,
        full_output=full_output,
        original_prompt=prompt,
        expected_output=expected_output,
        expectations=expectations,
        skill_dir=skill_dir,
        eval_id=eval_id,
        ai_text=ai_text
    )
    logger.info("Session file: %s", session_file)
