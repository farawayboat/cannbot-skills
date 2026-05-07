#!/usr/bin/env python3
# =============================================================================
# Test: Skill Evaluation (Trigger + Functional)
# =============================================================================
# This script follows skill-creator's workflow exactly:
# 1. Generate trigger test cases
# 2. Run trigger tests with run_eval.py
# 3. Generate functional test cases
# 4. Spawn all subagents in parallel (with_skill AND without_skill together)
# 5. Grade results as they complete
# 6. Aggregate and generate review viewer
# =============================================================================

import argparse
import json
import os
import subprocess
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime, timezone
from dataclasses import dataclass
from typing import Optional

# =============================================================================
# Configuration
# =============================================================================

SCRIPT_DIR = Path(__file__).parent
SKILLS_DIR = SCRIPT_DIR.parent.parent.parent
SKILL_EVAL_HELPER = SKILLS_DIR / ".claude" / "skills" / "skill-eval-helper"

# Lock for thread-safe printing
print_lock = threading.Lock()

# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class SubagentResult:
    """Result from a subagent run."""
    eval_id: int
    config: str  # "with_skill" or "without_skill"
    success: bool
    output: str
    output_file: Optional[Path]
    timing: dict  # duration_ms, total_tokens
    error: Optional[str] = None


# =============================================================================
# Helper Functions
# =============================================================================

def print_banner(title: str):
    """Print a banner for a section."""
    with print_lock:
        print("\n" + "=" * 60)
        print(f" {title}")
        print("=" * 60 + "\n")


def print_pass(msg: str):
    with print_lock:
        print(f"\033[0;32m  [PASS]\033[0m {msg}")


def print_fail(msg: str):
    with print_lock:
        print(f"\033[0;31m  [FAIL]\033[0m {msg}")


def print_info(msg: str):
    with print_lock:
        print(f"\033[0;34m  [INFO]\033[0m {msg}")


def print_warn(msg: str):
    with print_lock:
        print(f"\033[0;33m  [WARN]\033[0m {msg}")


def run_command(cmd: list, timeout: int = 300, cwd: Path = None) -> tuple:
    """Run a command and return (success, stdout, stderr)."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd or SKILL_EVAL_HELPER
        )
        return result.returncode == 0, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return False, "", "Timeout"
    except Exception as e:
        return False, "", str(e)


def parse_skill_md(skill_path: Path) -> tuple:
    """Parse SKILL.md to get name and description."""
    skill_file = skill_path / "SKILL.md"
    if not skill_file.exists():
        raise FileNotFoundError(f"SKILL.md not found at {skill_path}")

    content = skill_file.read_text(encoding='utf-8')
    lines = content.split("\n")

    if lines[0].strip() != "---":
        raise ValueError("SKILL.md missing frontmatter")

    end_idx = None
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_idx = i
            break

    if end_idx is None:
        raise ValueError("SKILL.md missing closing ---")

    name = ""
    description = ""
    for line in lines[1:end_idx]:
        if line.startswith("name:"):
            name = line[len("name:"):].strip().strip('"').strip("'")
        elif line.startswith("description:"):
            desc = line[len("description:"):].strip()
            if desc in (">", "|", ">-", "|-"):
                continue
            description = desc.strip('"').strip("'")

    return name, description


# =============================================================================
# Step 1: Generate Trigger Test Cases
# =============================================================================

def generate_trigger_test_cases(skill_path: Path, use_llm: bool = True) -> Path:
    """Generate trigger test cases for a skill."""
    print_banner("Step 1: Generating Trigger Test Cases")

    skill_name, description = parse_skill_md(skill_path)
    print_info(f"Skill: {skill_name}")
    print_info(f"Description: {description[:60]}...")

    evals_dir = skill_path / "evals" / "trigger-test"
    evals_dir.mkdir(parents=True, exist_ok=True)
    eval_set_path = evals_dir / "eval-set.json"

    if use_llm:
        print_info("Generating test cases with LLM...")

        prompt = f"""Generate trigger test cases for a skill.

Skill Name: {skill_name}
Skill Description: {description}

Create a JSON array with 15-20 test queries:
- 8-10 queries that SHOULD trigger this skill (should_trigger: true)
- 8-10 queries that should NOT trigger this skill (should_trigger: false)

Requirements:
1. should_trigger queries should cover different phrasings (formal, casual, technical)
2. should_not_trigger queries should be near-misses (similar topics but need different skills)
3. Queries should be realistic user inputs
4. Each query should be substantive enough that skill triggering makes sense

Output ONLY a valid JSON array, no other text:
[
  {{"query": "...", "should_trigger": true}},
  {{"query": "...", "should_trigger": false}}
]
"""

        success, stdout, stderr = run_command(
            ["claude", "-p", prompt, "--print"],
            timeout=120
        )

        if success:
            try:
                json_start = stdout.find('[')
                json_end = stdout.rfind(']') + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = stdout[json_start:json_end]
                    eval_set = json.loads(json_str)
                    eval_set_path.write_text(json.dumps(eval_set, ensure_ascii=False, indent=2))
                    print_pass(f"Generated {len(eval_set)} test cases")
                else:
                    raise ValueError("No JSON array found in output")
            except json.JSONDecodeError as e:
                print_fail(f"Failed to parse JSON: {e}")
                create_default_trigger_cases(skill_name, description, eval_set_path)
        else:
            print_fail(f"LLM generation failed: {stderr}")
            create_default_trigger_cases(skill_name, description, eval_set_path)
    else:
        create_default_trigger_cases(skill_name, description, eval_set_path)

    print_info(f"Test cases saved to: {eval_set_path}")
    return eval_set_path


def create_default_trigger_cases(skill_name: str, description: str, output_path: Path):
    """Create default trigger test cases."""
    eval_set = [
        {"query": f"帮我使用{skill_name}", "should_trigger": True},
        {"query": f"如何使用{skill_name}的功能", "should_trigger": True},
        {"query": f"{skill_name}怎么用", "should_trigger": True},
        {"query": f"我想了解{skill_name}", "should_trigger": True},
        {"query": f"请介绍一下{skill_name}", "should_trigger": True},
        {"query": f"{skill_name}的使用方法", "should_trigger": True},
        {"query": f"如何正确使用{skill_name}", "should_trigger": True},
        {"query": f"{skill_name}有什么功能", "should_trigger": True},
        {"query": "今天天气怎么样", "should_trigger": False},
        {"query": "帮我写一首诗", "should_trigger": False},
        {"query": "如何做红烧肉", "should_trigger": False},
        {"query": "python 怎么安装", "should_trigger": False},
        {"query": "推荐一部电影", "should_trigger": False},
        {"query": "帮我倒杯水", "should_trigger": False},
        {"query": "什么是机器学习", "should_trigger": False},
    ]
    output_path.write_text(json.dumps(eval_set, ensure_ascii=False, indent=2))
    print_info(f"Created {len(eval_set)} default test cases")


# =============================================================================
# Step 2: Run Trigger Tests
# =============================================================================

def run_trigger_tests(skill_path: Path, eval_set_path: Path, runs_per_query: int = 3) -> dict:
    """Run trigger tests using run_eval.py."""
    print_banner("Step 2: Running Trigger Tests")

    print_info(f"Skill: {skill_path}")
    print_info(f"Eval set: {eval_set_path}")
    print_info(f"Runs per query: {runs_per_query}")
    print()

    success, stdout, stderr = run_command(
        ["python", "-m", "scripts.run_eval",
         "--eval-set", str(eval_set_path),
         "--skill-path", str(skill_path),
         "--runs-per-query", str(runs_per_query),
         "--verbose"],
        timeout=600
    )

    results_path = skill_path / "evals" / "trigger-test" / "results.json"

    if stdout:
        try:
            result = json.loads(stdout)
            passed = result.get("summary", {}).get("passed", 0)
            total = result.get("summary", {}).get("total", 0)
            print()
            print_info(f"Results: {passed}/{total} passed ({100*passed//total if total else 0}%)")

            results_path.write_text(json.dumps(result, ensure_ascii=False, indent=2))
            print_info(f"Results saved to: {results_path}")
            return result
        except json.JSONDecodeError:
            pass

    print_warn("Could not parse trigger test results")
    return {}


# =============================================================================
# Step 3: Generate Functional Test Cases
# =============================================================================

def generate_functional_test_cases(skill_path: Path, use_llm: bool = True) -> Path:
    """Generate functional test cases for a skill."""
    print_banner("Step 3: Generating Functional Test Cases")

    skill_name, description = parse_skill_md(skill_path)
    print_info(f"Skill: {skill_name}")

    evals_dir = skill_path / "evals"
    evals_dir.mkdir(parents=True, exist_ok=True)
    evals_path = evals_dir / "evals.json"

    if use_llm:
        print_info("Generating test cases with LLM...")

        prompt = f"""Generate functional test cases for a skill.

Skill Name: {skill_name}
Skill Description: {description}

Create a JSON object with functional test cases that verify the skill works correctly.
Each test case should:
1. Have a clear task prompt that uses the skill
2. Have measurable expected output criteria
3. Be realistic and test core functionality

Generate 3-5 test cases in this format:
{{
  "skill_name": "{skill_name}",
  "evals": [
    {{
      "id": 1,
      "prompt": "具体任务描述",
      "expected_output": "期望输出描述",
      "assertions": [
        {{"text": "断言描述", "type": "contains", "value": "关键词"}}
      ],
      "files": []
    }}
  ]
}}

Output ONLY valid JSON, no other text.
"""

        success, stdout, stderr = run_command(
            ["claude", "-p", prompt, "--print"],
            timeout=120
        )

        if success:
            try:
                json_start = stdout.find('{')
                json_end = stdout.rfind('}') + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = stdout[json_start:json_end]
                    evals_data = json.loads(json_str)
                    evals_path.write_text(json.dumps(evals_data, ensure_ascii=False, indent=2))
                    print_pass(f"Generated {len(evals_data.get('evals', []))} test cases")
                else:
                    raise ValueError("No JSON object found")
            except json.JSONDecodeError as e:
                print_fail(f"Failed to parse JSON: {e}")
                create_default_functional_cases(skill_name, description, evals_path)
        else:
            print_fail(f"LLM generation failed: {stderr}")
            create_default_functional_cases(skill_name, description, evals_path)
    else:
        create_default_functional_cases(skill_name, description, evals_path)

    print_info(f"Test cases saved to: {evals_path}")
    return evals_path


def create_default_functional_cases(skill_name: str, description: str, output_path: Path):
    """Create default functional test cases."""
    evals_data = {
        "skill_name": skill_name,
        "evals": [
            {
                "id": 1,
                "prompt": f"使用{skill_name}完成一个典型任务",
                "expected_output": "成功完成任务，输出符合预期格式",
                "assertions": [
                    {"text": "输出内容充实", "type": "length", "value": 100}
                ],
                "files": []
            },
            {
                "id": 2,
                "prompt": f"验证{skill_name}的基本功能",
                "expected_output": "功能正常工作，输出正确",
                "assertions": [
                    {"text": "输出内容充实", "type": "length", "value": 100}
                ],
                "files": []
            },
            {
                "id": 3,
                "prompt": f"测试{skill_name}的边界情况",
                "expected_output": "正确处理边界情况",
                "assertions": [
                    {"text": "输出内容充实", "type": "length", "value": 100}
                ],
                "files": []
            }
        ]
    }
    output_path.write_text(json.dumps(evals_data, ensure_ascii=False, indent=2))
    print_info(f"Created {len(evals_data['evals'])} default test cases")


# =============================================================================
# Step 4: Run Functional Tests (Parallel Subagents)
# =============================================================================
# Following skill-creator's approach:
# "Spawn all runs (with-skill AND baseline) in the same turn"
# "Launch everything at once so it all finishes around the same time"
# =============================================================================

def run_functional_tests_parallel(skill_path: Path, evals_path: Path, max_workers: int = 10) -> Path:
    """
    Run functional tests using parallel subagents.

    Following skill-creator's approach:
    - Spawn all subagents (with_skill AND without_skill) in the same turn
    - Launch everything at once so it all finishes around the same time
    """
    print_banner("Step 4: Running Functional Tests (Parallel Subagents)")

    skill_name, _ = parse_skill_md(skill_path)

    # Load evals
    evals_data = json.loads(evals_path.read_text(encoding='utf-8'))
    evals = evals_data.get("evals", [])

    print_info(f"Running {len(evals)} functional tests...")
    print_info(f"Spawning {len(evals) * 2} subagents in parallel (with_skill + without_skill)")
    print()

    # Create workspace
    workspace = skill_path.parent / f"{skill_name}-workspace" / "iteration-1"
    workspace.mkdir(parents=True, exist_ok=True)

    # Create eval_metadata.json for each test case
    for eval_item in evals:
        eval_id = eval_item["id"]
        eval_dir = workspace / f"eval-{eval_id}"
        eval_dir.mkdir(parents=True, exist_ok=True)

        metadata = {
            "eval_id": eval_id,
            "eval_name": eval_item.get("name", f"eval-{eval_id}"),
            "prompt": eval_item["prompt"],
            "assertions": eval_item.get("assertions", [])
        }
        (eval_dir / "eval_metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2)
        )

        # Create output directories
        for config in ["with_skill", "without_skill"]:
            config_dir = eval_dir / config
            (config_dir / "outputs").mkdir(parents=True, exist_ok=True)
            (config_dir / "run-1").mkdir(parents=True, exist_ok=True)

    # Prepare all subagent tasks
    tasks = []
    for eval_item in evals:
        eval_id = eval_item["id"]
        prompt = eval_item["prompt"]

        # with_skill task
        tasks.append({
            "eval_id": eval_id,
            "config": "with_skill",
            "prompt": prompt,
            "skill_path": skill_path,
            "output_dir": workspace / f"eval-{eval_id}" / "with_skill" / "outputs",
            "timing_file": workspace / f"eval-{eval_id}" / "with_skill" / "run-1" / "timing.json"
        })

        # without_skill task (baseline)
        tasks.append({
            "eval_id": eval_id,
            "config": "without_skill",
            "prompt": prompt,
            "skill_path": None,  # No skill for baseline
            "output_dir": workspace / f"eval-{eval_id}" / "without_skill" / "outputs",
            "timing_file": workspace / f"eval-{eval_id}" / "without_skill" / "run-1" / "timing.json"
        })

    print_info(f"Launching {len(tasks)} subagents...")
    start_time = time.time()

    # Run all subagents in parallel using ThreadPoolExecutor
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks at once
        future_to_task = {
            executor.submit(run_subagent, task): task
            for task in tasks
        }

        # Collect results as they complete
        for future in as_completed(future_to_task):
            task = future_to_task[future]
            try:
                result = future.result()
                results.append(result)

                # Print progress
                status = "PASS" if result.success else "FAIL"
                with print_lock:
                    print(f"  [{status}] eval-{result.eval_id} ({result.config}): "
                          f"{result.timing.get('duration_ms', 0)//1000}s, "
                          f"{len(result.output)} chars")
            except Exception as e:
                print_fail(f"eval-{task['eval_id']} ({task['config']}): {str(e)}")
                results.append(SubagentResult(
                    eval_id=task["eval_id"],
                    config=task["config"],
                    success=False,
                    output="",
                    output_file=None,
                    timing={},
                    error=str(e)
                ))

    elapsed = time.time() - start_time
    print()
    print_info(f"All subagents completed in {elapsed:.1f}s")
    print_info(f"Average time per subagent: {elapsed/len(tasks):.1f}s")

    return workspace


def run_subagent(task: dict) -> SubagentResult:
    """
    Run a single subagent task.

    This simulates the skill-creator's subagent behavior:
    - With skill: pass skill path in prompt
    - Without skill (baseline): no skill path
    """
    eval_id = task["eval_id"]
    config = task["config"]
    prompt_text = task["prompt"]
    skill_path = task["skill_path"]
    output_dir = task["output_dir"]
    timing_file = task["timing_file"]

    start_time = time.time()

    # Build the prompt following skill-creator's format
    if skill_path:
        full_prompt = f"""Execute this task:
- Skill path: {skill_path}
- Task: {prompt_text}
- Input files: none
- Save outputs to: {output_dir}/
- Outputs to save: the generated content or results
"""
    else:
        full_prompt = f"""Execute this task:
- Task: {prompt_text}
- Input files: none
- Save outputs to: {output_dir}/
- Outputs to save: the generated content or results
"""

    # Prepare environment
    env = os.environ.copy()
    env.pop("CLAUDECODE", None)

    # Run claude CLI
    cmd = ["claude", "-p", full_prompt, "--print"]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,
            cwd=SKILLS_DIR,
            env=env
        )

        end_time = time.time()
        duration_ms = int((end_time - start_time) * 1000)

        # Save output
        output_file = output_dir / "output.txt"
        output_content = result.stdout
        output_file.write_text(output_content)

        # Estimate tokens (rough: 1 token ≈ 4 chars)
        total_tokens = len(output_content) // 4

        # Save timing data (as skill-creator does)
        timing_data = {
            "total_tokens": total_tokens,
            "duration_ms": duration_ms,
            "total_duration_seconds": duration_ms / 1000
        }
        timing_file.write_text(json.dumps(timing_data, indent=2))

        return SubagentResult(
            eval_id=eval_id,
            config=config,
            success=result.returncode == 0,
            output=output_content,
            output_file=output_file,
            timing=timing_data,
            error=None if result.returncode == 0 else result.stderr[:200]
        )

    except subprocess.TimeoutExpired:
        return SubagentResult(
            eval_id=eval_id,
            config=config,
            success=False,
            output="",
            output_file=None,
            timing={"duration_ms": 300000, "total_tokens": 0},
            error="Timeout (300s)"
        )
    except Exception as e:
        return SubagentResult(
            eval_id=eval_id,
            config=config,
            success=False,
            output="",
            output_file=None,
            timing={},
            error=str(e)
        )


# =============================================================================
# Step 5: Grade Results
# =============================================================================

def grade_results(workspace: Path, evals_data: dict):
    """
    Grade functional test results.

    Following skill-creator's grading.json format with:
    - expectations array with text, passed, evidence fields
    - summary with pass_rate, passed, failed, total
    """
    print_banner("Step 5: Grading Results")

    evals = evals_data.get("evals", [])

    for eval_item in evals:
        eval_id = eval_item["id"]
        assertions = eval_item.get("assertions", [])
        expected = eval_item.get("expected_output", "")

        for config in ["with_skill", "without_skill"]:
            eval_dir = workspace / f"eval-{eval_id}" / config
            output_file = eval_dir / "outputs" / "output.txt"
            grading_file = eval_dir / "run-1" / "grading.json"

            # Read output
            output = ""
            if output_file.exists():
                output = output_file.read_text(encoding='utf-8', errors='replace')

            # Build expectations
            expectations = []

            # Assertion 1: Output length
            min_length = 100
            for assertion in assertions:
                if assertion.get("type") == "length":
                    min_length = assertion.get("value", 100)
                    break

            passed_length = len(output) >= min_length
            expectations.append({
                "text": "输出内容充实",
                "passed": passed_length,
                "evidence": f"输出长度: {len(output)} 字符 (要求 >= {min_length})"
            })

            # Assertion 2: Contains expected keywords
            if expected:
                keywords = [kw for kw in expected.split() if len(kw) > 2][:3]
                found_keywords = [kw for kw in keywords if kw.lower() in output.lower()]
                passed_keywords = len(found_keywords) > 0 if keywords else True
                expectations.append({
                    "text": "包含预期内容",
                    "passed": passed_keywords,
                    "evidence": f"找到关键词: {found_keywords}" if found_keywords else "未找到预期关键词"
                })

            # Custom assertions
            for assertion in assertions:
                text = assertion.get("text", "")
                assertion_type = assertion.get("type", "")
                value = assertion.get("value", "")

                if assertion_type == "contains":
                    passed = str(value).lower() in output.lower()
                    expectations.append({
                        "text": text,
                        "passed": passed,
                        "evidence": f"检查是否包含: {value}"
                    })
                elif assertion_type == "not_contains":
                    passed = str(value).lower() not in output.lower()
                    expectations.append({
                        "text": text,
                        "passed": passed,
                        "evidence": f"检查是否不包含: {value}"
                    })

            # Calculate summary
            passed_count = sum(1 for e in expectations if e["passed"])
            total = len(expectations)

            grading = {
                "eval_id": eval_id,
                "expectations": expectations,
                "summary": {
                    "pass_rate": passed_count / total if total else 0,
                    "passed": passed_count,
                    "failed": total - passed_count,
                    "total": total
                }
            }

            grading_file.write_text(json.dumps(grading, ensure_ascii=False, indent=2))

            status = "PASS" if passed_count == total else "FAIL"
            print(f"  eval-{eval_id} {config}: [{status}] {passed_count}/{total}")


# =============================================================================
# Step 6: Aggregate and Generate Report
# =============================================================================

def aggregate_and_report(workspace: Path, skill_name: str):
    """Aggregate results and generate benchmark report."""
    print_banner("Step 6: Aggregating Results")

    # Run aggregate benchmark
    success, stdout, stderr = run_command(
        ["python", "-m", "scripts.aggregate_benchmark",
         str(workspace),
         "--skill-name", skill_name],
        timeout=60
    )

    # Check benchmark file
    benchmark_file = workspace / "benchmark.json"
    if benchmark_file.exists():
        benchmark = json.loads(benchmark_file.read_text())
        summary = benchmark.get("run_summary", {})

        with_skill = summary.get("with_skill", {}).get("pass_rate", {})
        without_skill = summary.get("without_skill", {}).get("pass_rate", {})

        print()
        print_info("=== Benchmark Summary ===")

        with_mean = with_skill.get("mean", 0)
        without_mean = without_skill.get("mean", 0)

        print(f"  With Skill:    {with_mean*100:.1f}% pass rate")
        print(f"  Without Skill: {without_mean*100:.1f}% pass rate")
        print(f"  Delta:         {summary.get('delta', {}).get('pass_rate', '+0.00')}")
        print()

        print_pass(f"Benchmark saved to: {benchmark_file}")

        # Print benchmark.md content
        benchmark_md = workspace / "benchmark.md"
        if benchmark_md.exists():
            print()
            print_info("Benchmark Report:")
            print(benchmark_md.read_text())

    # Generate static review HTML
    print()
    print_info("Generating review HTML...")
    review_file = workspace / "review.html"

    success, stdout, stderr = run_command(
        ["python", str(SKILL_EVAL_HELPER / "eval-viewer" / "generate_review.py"),
         str(workspace),
         "--skill-name", skill_name,
         "--benchmark", str(benchmark_file),
         "--static", str(review_file)],
        timeout=60
    )

    if review_file.exists():
        print_pass(f"Review HTML: {review_file}")

    return benchmark_file


# =============================================================================
# Main
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Run skill evaluation tests (skill-creator workflow)")
    parser.add_argument("skill_path", help="Path to the skill directory")
    parser.add_argument("--no-llm", action="store_true", help="Don't use LLM to generate test cases")
    parser.add_argument("--runs", type=int, default=3, help="Runs per query for trigger tests")
    parser.add_argument("--workers", type=int, default=10, help="Max parallel subagents")
    parser.add_argument("--skip-trigger", action="store_true", help="Skip trigger tests")
    parser.add_argument("--skip-functional", action="store_true", help="Skip functional tests")
    args = parser.parse_args()

    skill_path = Path(args.skill_path).resolve()
    if not skill_path.exists():
        print_fail(f"Skill path not found: {skill_path}")
        sys.exit(1)

    print_banner(f"Skill Evaluation: {skill_path.name}")
    print_info(f"Path: {skill_path}")
    print_info(f"Skill-eval-helper: {SKILL_EVAL_HELPER}")
    print_info(f"Max workers: {args.workers}")

    if not SKILL_EVAL_HELPER.exists():
        print_fail(f"skill-eval-helper not found at {SKILL_EVAL_HELPER}")
        sys.exit(1)

    start_time = time.time()

    # Step 1 & 2: Trigger tests
    if not args.skip_trigger:
        eval_set_path = generate_trigger_test_cases(skill_path, use_llm=not args.no_llm)
        trigger_results = run_trigger_tests(skill_path, eval_set_path, args.runs)

    # Step 3-6: Functional tests (parallel subagents)
    if not args.skip_functional:
        evals_path = generate_functional_test_cases(skill_path, use_llm=not args.no_llm)
        workspace = run_functional_tests_parallel(skill_path, evals_path, args.workers)

        evals_data = json.loads(evals_path.read_text(encoding='utf-8'))
        grade_results(workspace, evals_data)
        benchmark_file = aggregate_and_report(workspace, skill_path.name)

    # Summary
    duration = time.time() - start_time
    print_banner("Test Complete")
    print_info(f"Total time: {duration:.1f}s")
    print_info(f"Skill: {skill_path.name}")

    if not args.skip_functional:
        print_info(f"Results: {skill_path.parent / f'{skill_path.name}-workspace'}/iteration-1/")


if __name__ == "__main__":
    main()
