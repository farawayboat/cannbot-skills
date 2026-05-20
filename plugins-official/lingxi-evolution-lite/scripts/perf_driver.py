#!/usr/bin/env python3
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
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
"""性能评测驱动脚本 — 对比 reference 和 ascendc 实现的性能。

用法:
    python perf_driver.py --output_dir <task_dir> [--warmup 5] [--active 20]

输出: task_dir/perf_result.json
"""
import argparse
import json
import logging
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

logger = logging.getLogger(__name__)


def run_python(script_path, cwd=None, env=None, timeout=300):
    """运行 Python 脚本，返回 (returncode, stdout, stderr, elapsed_ms)."""
    env = {**os.environ, **(env or {})}
    start = time.perf_counter()
    try:
        result = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=cwd, capture_output=True, text=True,
            env=env, timeout=timeout
        )
        elapsed = (time.perf_counter() - start) * 1000
        return result.returncode, result.stdout, result.stderr, elapsed
    except subprocess.TimeoutExpired:
        return -1, "", f"Timeout after {timeout}s", timeout * 1000
    except Exception as e:
        return -1, "", str(e), 0


def _collect_times(perf_script, task_dir, npu, target, active):
    """收集指定目标的性能数据，返回时间列表."""
    times = []
    env = {"TEST_TARGET": target, "ASCEND_RT_VISIBLE_DEVICES": npu}
    for _ in range(active):
        rc, out, _, _ = run_python(perf_script, cwd=task_dir, env=env, timeout=60)
        if rc != 0:
            continue
        t = _extract_time(out)
        if t is not None:
            times.append(t)
    return times


def measure_perf(task_dir, warmup=5, active=20):
    """测量任务目录中 reference 和 ascendc 实现的性能."""
    task_dir = Path(task_dir).resolve()
    model_file = task_dir / "model.py"
    gen_file = task_dir / "model_new_ascendc.py"

    if not model_file.exists() or not gen_file.exists():
        return {"error": "model.py 或 model_new_ascendc.py 不存在"}

    npu = os.environ.get("ASCEND_RT_VISIBLE_DEVICES", "0").split(",")[0]

    perf_script = task_dir / ".tmp_perf.py"
    perf_script.write_text(_generate_perf_script(warmup, active))

    try:
        ref_times = _collect_times(perf_script, task_dir, npu, "ref", active)
        gen_times = _collect_times(perf_script, task_dir, npu, "gen", active)
    finally:
        perf_script.unlink(missing_ok=True)

    if not ref_times or not gen_times:
        return {"error": "性能测试未收集到有效数据"}

    ref_median = statistics.median(ref_times)
    gen_median = statistics.median(gen_times)
    speedup = ref_median / gen_median if gen_median > 0 else 0

    return {
        "ref_time_ms": round(ref_median, 3),
        "gen_time_ms": round(gen_median, 3),
        "speedup": round(speedup, 3),
        "ref_samples": len(ref_times),
        "gen_samples": len(gen_times),
    }


def _generate_perf_script(warmup, active):
    return f'''
import os, sys, time, json
from pathlib import Path

task_dir = Path(__file__).parent
target = os.environ.get("TEST_TARGET", "ref")

sys.path.insert(0, str(task_dir))

if target == "ref":
    from model import forward as fn
else:
    from model_new_ascendc import forward as fn

# 加载第一个测试用例
case_file = list(task_dir.glob("*.json"))[0]
case = None
with open(case_file, "r") as f:
    for line in f:
        line = line.strip()
        if line:
            case = json.loads(line)
            break

if case is None:
    print("ERROR: no case found")
    sys.exit(1)

import torch
inputs = [torch.tensor(x, device="npu") if isinstance(x, list) else x for x in case["inputs"]]

# Warmup
for _ in range({warmup}):
    _ = fn(*inputs)
    torch.npu.synchronize()

# Active measurement
start = time.perf_counter()
for _ in range({active}):
    _ = fn(*inputs)
    torch.npu.synchronize()
elapsed = (time.perf_counter() - start) * 1000

avg_time = elapsed / {active}
print(f"time_ms={{avg_time:.4f}}")
'''


def _extract_time(text):
    m = re.search(r"time_ms[=:]\s*([\d.]+)", text)
    if m:
        return float(m.group(1))
    return None


def main():
    parser = argparse.ArgumentParser(description="性能评测驱动")
    parser.add_argument("--output_dir", required=True, help="任务目录")
    parser.add_argument("--warmup", type=int, default=5, help="Warmup 次数")
    parser.add_argument("--active", type=int, default=20, help="正式测量次数")
    parser.add_argument("--baseline", action="store_true", help="标记为基线测试")
    args = parser.parse_args()

    result = measure_perf(args.output_dir, args.warmup, args.active)

    output_file = Path(args.output_dir) / "perf_result.json"
    if args.baseline:
        output_file = Path(args.output_dir) / "baseline_perf.json"

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    if "error" in result:
        logger.error("[性能测试失败] %s", result["error"])
        sys.exit(1)
    logger.info("[性能测试完成] speedup=%sx (ref=%sms, gen=%sms)",
                result["speedup"], result["ref_time_ms"], result["gen_time_ms"])
    sys.exit(0)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
