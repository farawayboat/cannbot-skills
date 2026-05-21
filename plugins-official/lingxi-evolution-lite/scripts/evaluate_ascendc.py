#!/usr/bin/env python3
# Copyright 2026 Huawei Technologies Co., Ltd.
# All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""AscendC 功能验证脚本 — 编译并运行 model_new_ascendc.py 验证正确性。

用法:
    python evaluate_ascendc.py <task_dir>

验证步骤:
    1. 编译 AscendC kernel（调用 build.sh 或 cmake）
    2. 运行 model_new_ascendc.py 对比 model.py 输出
    3. 计算精度指标（atol/rtol）
"""
import argparse
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


_VERIFY_SCRIPT = '''
import torch
import json
import sys
from pathlib import Path

# 导入参考实现和 AscendC 实现
sys.path.insert(0, str(Path(__file__).parent))
from model import forward as ref_forward
from model_new_ascendc import forward as gen_forward

# 加载测试用例
task_dir = Path(__file__).parent
case_file = task_dir / f"{task_dir.name}.json"
if not case_file.exists():
    json_files = list(task_dir.glob("*.json"))
    if json_files:
        case_file = json_files[0]

if not case_file.exists():
    print("[FAIL] 未找到测试用例文件")
    sys.exit(1)

cases = []
with open(case_file, "r") as f:
    for line in f:
        line = line.strip()
        if line:
            cases.append(json.loads(line))

atol = 1e-3
rtol = 1e-3
all_pass = True
results = []

for i, case in enumerate(cases):
    inputs = [torch.tensor(x, device="npu") if isinstance(x, list) else x for x in case["inputs"]]
    try:
        ref_out = ref_forward(*inputs)
        gen_out = gen_forward(*inputs)
        if not isinstance(ref_out, (list, tuple)):
            ref_out = [ref_out]
        if not isinstance(gen_out, (list, tuple)):
            gen_out = [gen_out]
        match = all(torch.allclose(r, g, atol=atol, rtol=rtol) for r, g in zip(ref_out, gen_out))
        results.append({"case": i, "match": match})
        if not match:
            all_pass = False
    except Exception as e:
        results.append({"case": i, "match": False, "error": str(e)})
        all_pass = False

match_count = sum(1 for r in results if r["match"])
total = len(results)
match_rate = match_count / total * 100 if total else 0

if all_pass:
    print(f"[PASS] 精度验证通过 ({match_count}/{total}, {match_rate:.1f}%)")
    print(f'precision_passed=true match_rate={match_rate:.1f}')
else:
    print(f"[FAIL] 精度验证失败 ({match_count}/{total}, {match_rate:.1f}%)")
    print(f'precision_passed=false match_rate={match_rate:.1f}')
    for r in results:
        if not r.get("match"):
            print(f"  Case {r['case']}: {'错误' + r.get('error', '') if 'error' in r else '不匹配'}")
'''


def run_cmd(cmd, cwd=None, timeout=300):
    """运行命令，返回 (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            cmd, shell=False, cwd=cwd, capture_output=True, text=True,
            timeout=timeout
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", f"Command timed out after {timeout}s"
    except Exception as e:
        return -1, "", str(e)


def _compile(task_dir):
    """编译 AscendC kernel，返回 (success, error_msg)."""
    if (task_dir / "build.sh").exists():
        rc, _, stderr = run_cmd(["bash", "build.sh"], cwd=task_dir, timeout=600)
        return rc == 0, stderr
    if (task_dir / "CMakeLists.txt").exists():
        build_dir = task_dir / "build"
        build_dir.mkdir(exist_ok=True)
        rc, _, stderr = run_cmd(["cmake", ".."], cwd=build_dir, timeout=300)
        if rc != 0:
            return False, stderr
        rc, _, stderr = run_cmd(["make"], cwd=build_dir, timeout=300)
        return rc == 0, stderr
    return True, ""


def _verify(task_dir):
    """运行验证，返回 (rc, stdout, stderr, is_tmp, verify_script)."""
    verify_script = task_dir / "verify.py"
    is_tmp = False
    if not verify_script.exists():
        verify_script = task_dir / ".tmp_verify.py"
        verify_script.write_text(_VERIFY_SCRIPT)
        is_tmp = True
    rc, stdout, stderr = run_cmd(
        [sys.executable, str(verify_script)], cwd=task_dir, timeout=300
    )
    return rc, stdout, stderr, is_tmp, verify_script


def evaluate(task_dir):
    """评估任务目录中的 AscendC 实现."""
    task_dir = Path(task_dir).resolve()
    model_file = task_dir / "model_new_ascendc.py"
    ref_file = task_dir / "model.py"

    if not model_file.exists():
        return {"compilation_success": False, "precision_passed": False,
                "error": f"model_new_ascendc.py not found in {task_dir}"}

    if not ref_file.exists():
        return {"compilation_success": False, "precision_passed": False,
                "error": f"model.py not found in {task_dir}"}

    compilation_success, build_error = _compile(task_dir)
    if not compilation_success:
        return {
            "compilation_success": False,
            "precision_passed": False,
            "error": f"编译失败: {build_error[:500]}",
        }

    rc, stdout, stderr, is_tmp, verify_script = _verify(task_dir)
    if is_tmp:
        verify_script.unlink(missing_ok=True)

    if rc != 0:
        return {
            "compilation_success": True,
            "precision_passed": False,
            "error": f"运行失败: {stderr or stdout}",
        }

    precision_passed = "[PASS]" in stdout or "precision_passed" in stdout.lower()
    match_rate = _extract_match_rate(stdout)

    return {
        "compilation_success": True,
        "precision_passed": precision_passed,
        "match_rate": match_rate,
        "output": stdout[:2000],
    }


def _extract_match_rate(text):
    """从输出中提取 match_rate."""
    m = re.search(r"match_rate[=:]\s*([\d.]+)", text)
    if m:
        return float(m.group(1))
    return None


def main():
    parser = argparse.ArgumentParser(description="AscendC 功能验证")
    parser.add_argument("task_dir", help="任务目录路径")
    parser.add_argument("-o", "--output", help="输出 JSON 文件路径")
    args = parser.parse_args()

    result = evaluate(args.task_dir)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    else:
        logger.info(json.dumps(result, ensure_ascii=False, indent=2))

    sys.exit(0 if result.get("precision_passed") else 1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
