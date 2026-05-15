import json
import pytest
import re
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional
from opencode_runner import OpencodeRunner

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def create_check_prompt(expected_output: str) -> str:
    prompt = f"""请检查你刚才执行的操作结果。

**预期结果**: {expected_output}

请判断实际结果是否符合预期，并以JSON格式回复（只输出JSON，不要其他内容）：

{{"status": "pass", "reason": ""}}
或
{{"status": "fail", "reason": "具体失败原因"}}


注意：
1. status 只能是 "pass" 或 "fail"
2. pass 时 reason 可为空
3. 只输出JSON，不要执行任何额外操作"""

    return prompt


def parse_check_response(response: str) -> Dict[str, Any]:
    try:
        response_json = json.loads(response)
        return response_json['part']['text']
        # result = json.loads(response_json['part']['text'])
        # if result.get("status") in ("pass", "fail"):
        #     return result
    except json.JSONDecodeError:
        return {"status": "fail", "reason": f"无法解析检查结果: {response}"}


def validate_output(
        opencode_runner: OpencodeRunner,
        session_name: str,
        full_output: str,
        expected_output: Optional[str] = None,
        expectations: Optional[List[Dict[str, Any]]] = None,
        skill_dir: Optional[Path] = None,
        eval_id: Optional[str] = None,
        truncate_len: int = 500
) -> None:
    """
    通用输出验证函数
    
    Args:
        opencode_runner: OpencodeRunner实例，用于继续对话检查结果
        full_output: 完整的输出内容
        expected_output: 期望包含的输出字符串
        expectations: 期望列表，支持 contains/file_exists/not_contains 类型
        skill_dir: skill目录路径，用于 file_exists 检查
        eval_id: eval ID，用于错误信息
        truncate_len: 截断输出长度
    """
    if expected_output:
        prompt = create_check_prompt(expected_output)
        check_output_lines = []

        for chunk in opencode_runner.run_streaming(
                prompt=prompt,
                session_name=session_name,
                resume_session_id=opencode_runner.opencode_session_id
        ):

            chunk_type = chunk.get("type")

            if chunk_type == "json_output":
                data = chunk.get("data", {})
                print(f"[JSON] {json.dumps(data, ensure_ascii=False)}")
                check_output_lines.append(json.dumps(data))
            elif chunk_type == "raw_output":
                raw_data = chunk.get("data", "")
                print(f"[RAW] {raw_data}")
                check_output_lines.append(raw_data)
            elif chunk_type == "text":
                raw_data = chunk.get("text", "")
                print(f"[RAW] {raw_data}")
                check_output_lines.append(raw_data)
            elif chunk_type == "error":
                error_msg = chunk.get("data", "")
                print(f"[ERROR] {error_msg}")
            elif chunk_type == "exception":
                error_output = chunk.get("data", "")
                print(f"[EXCEPTION] {error_output}")

        result = parse_check_response(check_output_lines[-2])

        if "fail" in result:
            assert False, f"Eval {eval_id}: expected output check failed\nReason: {result}\nExpected: {expected_output}"

    if expectations:
        for exp in expectations:
            exp_type = exp.get("type")
            if exp_type == "contains":
                pattern = exp.get("pattern", "")
                assert pattern in full_output, \
                    f"Eval {eval_id}: expected pattern not found: {pattern}"
            elif exp_type == "file_exists":
                if skill_dir is None:
                    raise ValueError("skill_dir is required for file_exists expectation")
                file_path = skill_dir / exp.get("path", "")
                assert file_path.exists(), \
                    f"Eval {eval_id}: expected file not found: {file_path}"
            elif exp_type == "not_contains":
                pattern = exp.get("pattern", "")
                assert pattern not in full_output, \
                    f"Eval {eval_id}: unexpected pattern found: {pattern}"


SKILLS_DIR = Path(__file__).parent.parent.parent


def pytest_generate_tests(metafunc):
    if "eval_case" not in metafunc.fixturenames:
        return

    skill_name = metafunc.config.getoption("--skill", None)
    eval_id = metafunc.config.getoption("--eval-id", None)

    test_cases = []
    ids = []

    skills = _get_skills_with_evals()

    for skill in skills:
        if skill_name and skill != skill_name:
            continue

        evals_data = _load_evals_json(skill)
        if not evals_data:
            continue

        for eval_item in evals_data.get("evals", []):
            if eval_id and str(eval_item.get("id")) != str(eval_id):
                continue

            test_cases.append({
                "skill_name": skill,
                "eval": eval_item,
                "skill_dir": SKILLS_DIR / skill
            })
            ids.append(f"{skill}::eval_{eval_item.get('id')}")

    metafunc.parametrize("eval_case", test_cases, ids=ids, scope="function")


def _get_skills_with_evals() -> List[str]:
    skills = []
    if SKILLS_DIR.exists():
        for item in SKILLS_DIR.iterdir():
            if item.is_dir():
                evals_path = item / "evals" / "evals.json"
                if evals_path.exists():
                    skills.append(item.name)
    return sorted(skills)


def _load_evals_json(skill_name: str) -> Optional[Dict[str, Any]]:
    evals_path = SKILLS_DIR / skill_name / "evals" / "evals.json"
    if not evals_path.exists():
        return None
    try:
        with open(evals_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


@pytest.fixture
def opencode_runner():
    runner = OpencodeRunner(
        keep_session=True,
        verbose=True,
        workdir=str(SKILLS_DIR)
    )
    yield runner
    # 执行后session日志处理
    runner.export_session_data()
    runner.cleanup_session()


def test_eval_case(eval_case: Dict[str, Any], opencode_runner: OpencodeRunner):
    skill_name = eval_case["skill_name"]
    eval_data = eval_case["eval"]
    skill_dir = eval_case["skill_dir"]

    eval_id = eval_data.get("id")
    prompt = eval_data.get("prompt", "")
    expected_output = eval_data.get("expected_output", "")
    expectations = eval_data.get("expectations", [])
    files = eval_data.get("files", [])

    assert prompt, f"Eval {eval_id}: prompt is required"

    session_name = f"{skill_name}_case_{eval_id}"

    output_lines = []
    error_output = ""
    session_file = None
    success = True

    for chunk in opencode_runner.run_stream(
            prompt=prompt,
            skill=skill_name,
            session_name=session_name
    ):
        chunk_type = chunk.get("type")

        if chunk_type == "json_output":
            data = chunk.get("data", {})
            # print(f"[JSON] {json.dumps(data, ensure_ascii=False)}")
            output_lines.append(json.dumps(data))
        elif chunk_type == "raw_output":
            raw_data = chunk.get("data", "")
            # print(f"[RAW] {raw_data}")
            output_lines.append(raw_data)
        elif chunk_type == "error":
            error_msg = chunk.get("data", "")
            print(f"[ERROR] {error_msg}")
            error_output = error_msg
            success = False
        elif chunk_type == "complete":
            session_file = chunk.get("session_file")
            success = chunk.get("returncode", 0) == 0
        elif chunk_type == "exception":
            error_output = chunk.get("data", "")
            print(f"[EXCEPTION] {error_output}")
            success = False

    full_output = "\n".join(output_lines)

    assert success, f"Eval {eval_id}: opencode run failed - {error_output}"

    validate_output(
        opencode_runner=opencode_runner,
        session_name=session_name,
        full_output=full_output,
        expected_output=expected_output,
        expectations=expectations,
        skill_dir=skill_dir,
        eval_id=eval_id
    )
    print(f"Session file: {session_file}")
