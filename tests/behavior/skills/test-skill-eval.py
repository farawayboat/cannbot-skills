#!/usr/bin/env python3
# =============================================================================
# Test: Skill Evaluation (Trigger + Functional)
# =============================================================================
# This script follows skill-creator's workflow EXACTLY:
# 1. Generate trigger test cases
# 2. Run trigger tests with run_eval.py
# 3. Generate functional test cases
# 4. Spawn all subagents in parallel (with_skill AND without_skill together)
# 5. Capture timing from subagent results
# 6. Grade results with LLM grader subagent (following agents/grader.md)
# 7. Aggregate and generate review viewer with analyst pass
# =============================================================================

import argparse
import json
import os
import subprocess
import sys
import time
import threading
import uuid
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

# =============================================================================
# Configuration
# =============================================================================

SCRIPT_DIR = Path(__file__).parent
SKILLS_DIR = SCRIPT_DIR.parent.parent.parent
SKILL_EVAL_HELPER = SKILLS_DIR / ".claude" / "skills" / "skill-eval-helper"
GRADER_AGENT_PATH = SKILL_EVAL_HELPER / "agents" / "grader.md"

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
    transcript: str  # Full execution transcript
    output_file: Optional[Path]
    transcript_file: Optional[Path]
    timing: dict
    error: Optional[str] = None


@dataclass
class GradingResult:
    """Result from grading a single run."""
    expectations: List[dict]
    summary: dict
    claims: List[dict] = field(default_factory=list)
    eval_feedback: dict = field(default_factory=dict)
    execution_metrics: dict = field(default_factory=dict)


# =============================================================================
# Helper Functions
# =============================================================================

def print_banner(title: str):
    """Print a banner for a section."""
    with print_lock:
        print("\n" + "=" * 60, flush=True)
        print(f" {title}", flush=True)
        print("=" * 60 + "\n", flush=True)


def print_pass(msg: str):
    with print_lock:
        print(f"\033[0;32m  [PASS]\033[0m {msg}", flush=True)


def print_fail(msg: str):
    with print_lock:
        print(f"\033[0;31m  [FAIL]\033[0m {msg}", flush=True)


def print_info(msg: str):
    with print_lock:
        print(f"\033[0;34m  [INFO]\033[0m {msg}", flush=True)


def print_warn(msg: str):
    with print_lock:
        print(f"\033[0;33m  [WARN]\033[0m {msg}", flush=True)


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
    print(flush=True)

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
            print(flush=True)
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

    # Check if evals.json already exists with content
    if evals_path.exists():
        existing = json.loads(evals_path.read_text(encoding='utf-8'))
        if existing.get("evals"):
            print_info(f"Using existing evals.json with {len(existing['evals'])} test cases")
            return evals_path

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
# Following skill-creator's approach EXACTLY:
# - "Spawn all runs (with-skill AND baseline) in the same turn"
# - "Launch everything at once so it all finishes around the same time"
# - Save both output AND transcript for grading
# =============================================================================

def run_functional_tests_parallel(skill_path: Path, evals_path: Path, max_workers: int = 10) -> Path:
    """
    Run functional tests using parallel subagents.

    Following skill-creator's approach:
    - Spawn all subagents (with_skill AND without_skill) in the same turn
    - Save transcript (execution process) for LLM grading
    - Capture timing from results
    """
    print_banner("Step 4: Running Functional Tests (Parallel Subagents)")

    skill_name, _ = parse_skill_md(skill_path)

    # Load evals
    evals_data = json.loads(evals_path.read_text(encoding='utf-8'))
    evals = evals_data.get("evals", [])

    print_info(f"Running {len(evals)} functional tests...")
    print_info(f"Spawning {len(evals) * 2} subagents (with_skill + without_skill)")
    print(flush=True)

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

        # with_skill task - following skill-creator's format
        with_skill_prompt = f"""Execute this task:
- Skill path: {skill_path}
- Task: {prompt}
- Input files: none
- Save outputs to: {workspace}/eval-{eval_id}/with_skill/outputs/
- Outputs to save: the generated content or results

Read the skill at {skill_path}/SKILL.md first, then execute the task.
Save your final output to the specified output directory."""

        # without_skill task (baseline) - no skill path
        without_skill_prompt = f"""Execute this task:
- Task: {prompt}
- Input files: none
- Save outputs to: {workspace}/eval-{eval_id}/without_skill/outputs/
- Outputs to save: the generated content or results

Execute the task directly without any skill assistance.
Save your final output to the specified output directory."""

        tasks.append({
            "eval_id": eval_id,
            "config": "with_skill",
            "prompt": with_skill_prompt,
            "skill_path": skill_path,
            "output_dir": workspace / f"eval-{eval_id}" / "with_skill" / "outputs",
            "run_dir": workspace / f"eval-{eval_id}" / "with_skill" / "run-1",
        })

        tasks.append({
            "eval_id": eval_id,
            "config": "without_skill",
            "prompt": without_skill_prompt,
            "skill_path": None,
            "output_dir": workspace / f"eval-{eval_id}" / "without_skill" / "outputs",
            "run_dir": workspace / f"eval-{eval_id}" / "without_skill" / "run-1",
        })

    print_info(f"Launching {len(tasks)} subagents...")
    start_time = time.time()

    # Run all subagents in parallel
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {
            executor.submit(run_subagent_with_transcript, task): task
            for task in tasks
        }

        for future in as_completed(future_to_task):
            task = future_to_task[future]
            try:
                result = future.result()
                results.append(result)

                status = "PASS" if result.success else "FAIL"
                with print_lock:
                    print(f"  [{status}] eval-{result.eval_id} ({result.config}): "
                          f"{result.timing.get('duration_ms', 0)//1000}s, "
                          f"{len(result.output)} chars", flush=True)
            except Exception as e:
                print_fail(f"eval-{task['eval_id']} ({task['config']}): {str(e)}")
                results.append(SubagentResult(
                    eval_id=task["eval_id"],
                    config=task["config"],
                    success=False,
                    output="",
                    transcript="",
                    output_file=None,
                    transcript_file=None,
                    timing={},
                    error=str(e)
                ))

    elapsed = time.time() - start_time
    print(flush=True)
    print_info(f"All subagents completed in {elapsed:.1f}s")
    print_info(f"Average time per subagent: {elapsed/len(tasks):.1f}s")

    return workspace


def run_subagent_with_transcript(task: dict) -> SubagentResult:
    """
    Run a single subagent task and save both output and transcript.

    Following skill-creator's approach:
    - Save the output file(s)
    - Save the transcript (execution process) for LLM grading
    - Capture timing data
    """
    eval_id = task["eval_id"]
    config = task["config"]
    prompt_text = task["prompt"]
    output_dir = task["output_dir"]
    run_dir = task["run_dir"]

    start_time = time.time()

    # Prepare environment
    env = os.environ.copy()
    env.pop("CLAUDECODE", None)

    # Run claude CLI with verbose output to capture transcript
    # Use --output-format stream-json to get detailed execution log
    cmd = [
        "claude",
        "-p", prompt_text,
        "--output-format", "stream-json",
        "--verbose"
    ]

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

        # Parse stream-json output to extract transcript and final output
        output_content = ""
        transcript_parts = []
        tool_calls = {"Read": 0, "Write": 0, "Bash": 0, "Edit": 0}
        total_tool_calls = 0

        for line in result.stdout.strip().split("\n"):
            if not line.strip():
                continue
            try:
                event = json.loads(line)

                # Extract final result
                if event.get("type") == "result":
                    output_content = event.get("result", "")

                # Build transcript from assistant messages
                if event.get("type") == "assistant":
                    message = event.get("message", {})
                    content = message.get("content", [])
                    for item in content:
                        if item.get("type") == "text":
                            transcript_parts.append(f"## Assistant\n{item.get('text', '')}")
                        elif item.get("type") == "tool_use":
                            tool_name = item.get("name", "")
                            tool_input = item.get("input", {})
                            total_tool_calls += 1
                            if tool_name in tool_calls:
                                tool_calls[tool_name] += 1
                            transcript_parts.append(
                                f"## Tool: {tool_name}\n```json\n{json.dumps(tool_input, ensure_ascii=False, indent=2)}\n```"
                            )

                # Also capture from stream events
                if event.get("type") == "stream_event":
                    se = event.get("event", {})
                    if se.get("type") == "content_block_delta":
                        delta = se.get("delta", {})
                        # Track text content for transcript
                        if delta.get("type") == "text_delta":
                            pass  # Text is accumulated in message

            except json.JSONDecodeError:
                # Non-JSON line, add to transcript as-is
                transcript_parts.append(line)

        # Build full transcript
        transcript = f"""# Execution Transcript

## Task Prompt
{prompt_text}

## Configuration
- Config: {config}
- Eval ID: {eval_id}

## Execution Log
{chr(10).join(transcript_parts)}

## Tool Calls Summary
- Read: {tool_calls['Read']}
- Write: {tool_calls['Write']}
- Bash: {tool_calls['Bash']}
- Edit: {tool_calls['Edit']}
- Total: {total_tool_calls}
"""

        # Save output file
        output_file = output_dir / "output.txt"
        output_file.write_text(output_content)

        # Save transcript file (for LLM grading)
        transcript_file = run_dir / "transcript.md"
        transcript_file.write_text(transcript)

        # Estimate tokens
        total_tokens = (len(output_content) + len(transcript)) // 4

        # Save timing data
        timing_data = {
            "total_tokens": total_tokens,
            "duration_ms": duration_ms,
            "total_duration_seconds": duration_ms / 1000
        }
        timing_file = run_dir / "timing.json"
        timing_file.write_text(json.dumps(timing_data, indent=2))

        # Save metrics
        metrics_data = {
            "tool_calls": tool_calls,
            "total_tool_calls": total_tool_calls,
            "output_chars": len(output_content),
            "transcript_chars": len(transcript)
        }
        metrics_file = run_dir / "metrics.json"
        metrics_file.write_text(json.dumps(metrics_data, indent=2))

        return SubagentResult(
            eval_id=eval_id,
            config=config,
            success=result.returncode == 0,
            output=output_content,
            transcript=transcript,
            output_file=output_file,
            transcript_file=transcript_file,
            timing=timing_data,
            error=None if result.returncode == 0 else result.stderr[:200]
        )

    except subprocess.TimeoutExpired:
        return SubagentResult(
            eval_id=eval_id,
            config=config,
            success=False,
            output="",
            transcript="Timeout - execution exceeded 300 seconds",
            output_file=None,
            transcript_file=None,
            timing={"duration_ms": 300000, "total_tokens": 0},
            error="Timeout (300s)"
        )
    except Exception as e:
        return SubagentResult(
            eval_id=eval_id,
            config=config,
            success=False,
            output="",
            transcript=f"Error: {str(e)}",
            output_file=None,
            transcript_file=None,
            timing={},
            error=str(e)
        )


# =============================================================================
# Step 5: Grade Results with LLM Grader Subagent
# =============================================================================
# Following skill-creator's approach EXACTLY:
# "spawn a grader subagent that reads agents/grader.md
# and evaluates each assertion against the outputs"
#
# The grader:
# 1. Reads transcript and output files
# 2. Uses LLM to evaluate each expectation semantically
# 3. Extracts and verifies claims from the output
# 4. Provides eval_feedback on test case quality
# =============================================================================

def grade_results_with_llm(workspace: Path, evals_data: dict, max_workers: int = 3):
    """
    Grade functional test results using LLM grader subagent.

    Following skill-creator's grading.json format EXACTLY:
    - expectations: array with text, passed, evidence fields
    - summary: pass_rate, passed, failed, total
    - claims: extracted and verified claims from output
    - eval_feedback: suggestions for improving the evals
    - execution_metrics: tool calls and output stats
    """
    print_banner("Step 5: Grading Results (LLM Grader Subagent)")

    evals = evals_data.get("evals", [])
    print_info(f"Grading {len(evals)} evals x 2 configurations with LLM...")
    print_info("Following skill-creator's agents/grader.md workflow")
    print(flush=True)

    # Load grader instructions
    grader_instructions = ""
    if GRADER_AGENT_PATH.exists():
        grader_instructions = GRADER_AGENT_PATH.read_text(encoding='utf-8')
        print_info(f"Loaded grader instructions from: {GRADER_AGENT_PATH}")

    # Prepare grading tasks
    grading_tasks = []
    for eval_item in evals:
        eval_id = eval_item["id"]
        eval_name = eval_item.get("name", f"eval-{eval_id}")
        assertions = eval_item.get("assertions", [])
        expected = eval_item.get("expected_output", "")

        for config in ["with_skill", "without_skill"]:
            grading_tasks.append({
                "eval_id": eval_id,
                "eval_name": eval_name,
                "config": config,
                "assertions": assertions,
                "expected_output": expected,
                "workspace": workspace,
            })

    # Run grading in parallel using LLM
    print_info(f"Running {len(grading_tasks)} LLM grading tasks...")
    print(flush=True)

    start_time = time.time()

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {
            executor.submit(run_grader_subagent, task): task
            for task in grading_tasks
        }

        for future in as_completed(future_to_task):
            task = future_to_task[future]
            eval_id = task["eval_id"]
            config = task["config"]

            try:
                grading_result = future.result()

                # Save grading.json
                eval_dir = workspace / f"eval-{eval_id}" / config
                grading_file = eval_dir / "run-1" / "grading.json"
                grading_file.write_text(json.dumps(grading_result, ensure_ascii=False, indent=2))

                # Print result
                summary = grading_result.get("summary", {})
                passed = summary.get("passed", 0)
                total = summary.get("total", 0)
                status = "PASS" if passed == total else "FAIL"
                print(f"  [{status}] eval-{eval_id} {config}: {passed}/{total}", flush=True)

            except Exception as e:
                print_fail(f"eval-{eval_id} {config}: grading failed - {str(e)}")
                # Create failed grading
                grading_file = workspace / f"eval-{eval_id}" / config / "run-1" / "grading.json"
                grading_file.write_text(json.dumps({
                    "expectations": [],
                    "summary": {"passed": 0, "failed": 0, "total": 0, "pass_rate": 0},
                    "error": str(e)
                }, ensure_ascii=False, indent=2))

    elapsed = time.time() - start_time
    print(flush=True)
    print_info(f"Grading completed in {elapsed:.1f}s")


def run_grader_subagent(task: dict) -> dict:
    """
    Run a single grading task using LLM.

    Following skill-creator's grader.md workflow:
    1. Read the transcript
    2. Examine output files
    3. Evaluate each assertion
    4. Extract and verify claims
    5. Provide eval feedback
    """
    eval_id = task["eval_id"]
    config = task["config"]
    assertions = task["assertions"]
    expected_output = task["expected_output"]
    workspace = task["workspace"]

    eval_dir = workspace / f"eval-{eval_id}" / config
    output_file = eval_dir / "outputs" / "output.txt"
    transcript_file = eval_dir / "run-1" / "transcript.md"
    metrics_file = eval_dir / "run-1" / "metrics.json"
    timing_file = eval_dir / "run-1" / "timing.json"

    # Read files
    output_content = output_file.read_text(encoding='utf-8', errors='replace') if output_file.exists() else ""
    transcript_content = transcript_file.read_text(encoding='utf-8', errors='replace') if transcript_file.exists() else ""

    # Load metrics if available
    metrics = {}
    if metrics_file.exists():
        metrics = json.loads(metrics_file.read_text())

    timing = {}
    if timing_file.exists():
        timing = json.loads(timing_file.read_text())

    # Build expectations list from assertions
    expectations_texts = []
    for assertion in assertions:
        text = assertion.get("text", "")
        if text:
            expectations_texts.append(text)

    # Also add expected_output as an expectation if provided
    if expected_output:
        expectations_texts.append(f"Output matches expected: {expected_output}")

    if not expectations_texts:
        expectations_texts = ["Output is substantive and relevant"]

    # Build grading prompt following skill-creator's grader.md
    grading_prompt = f"""You are a Grader Agent. Evaluate the following execution results against expectations.

## Inputs

**Expectations to evaluate:**
{json.dumps(expectations_texts, ensure_ascii=False, indent=2)}

**Transcript path:** {transcript_file}
**Outputs directory:** {eval_dir / "outputs"}

## Output Content
```
{output_content[:8000]}
```

## Transcript Summary
```
{transcript_content[:4000]}
```

## Your Task

Follow this process exactly:

### Step 1: Evaluate Each Expectation
For each expectation:
1. Search for evidence in the output and transcript
2. Determine verdict: PASS or FAIL
3. Cite specific evidence

### Step 2: Extract and Verify Claims
Extract implicit claims from the output and verify them:
- Factual statements
- Process claims
- Quality claims

### Step 3: Critique the Evals
Consider if the expectations are sufficient or need improvement.

### Step 4: Output JSON
Output ONLY a JSON object with this exact structure:

```json
{{
  "expectations": [
    {{
      "text": "the expectation text",
      "passed": true/false,
      "evidence": "specific quote or description"
    }}
  ],
  "summary": {{
    "passed": <count>,
    "failed": <count>,
    "total": <count>,
    "pass_rate": <0.0 to 1.0>
  }},
  "claims": [
    {{
      "claim": "statement extracted from output",
      "type": "factual/process/quality",
      "verified": true/false,
      "evidence": "supporting or contradicting evidence"
    }}
  ],
  "eval_feedback": {{
    "suggestions": [
      {{
        "assertion": "related assertion text or null",
        "reason": "why this needs improvement"
      }}
    ],
    "overall": "brief assessment of eval quality"
  }},
  "execution_metrics": {{
    "tool_calls": {json.dumps(metrics.get("tool_calls", {}))},
    "total_tool_calls": {metrics.get("total_tool_calls", 0)},
    "output_chars": {len(output_content)},
    "transcript_chars": {len(transcript_content)}
  }},
  "timing": {{
    "executor_duration_seconds": {timing.get("total_duration_seconds", 0)}
  }}
}}
```

Output ONLY the JSON, no other text."""

    # Run LLM grading
    env = os.environ.copy()
    env.pop("CLAUDECODE", None)

    try:
        result = subprocess.run(
            ["claude", "-p", grading_prompt, "--print"],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=SKILLS_DIR,
            env=env
        )

        # Parse JSON from response
        stdout = result.stdout
        json_start = stdout.find('{')
        json_end = stdout.rfind('}') + 1

        if json_start >= 0 and json_end > json_start:
            json_str = stdout[json_start:json_end]
            grading_result = json.loads(json_str)
            return grading_result
        else:
            raise ValueError("No JSON found in grading response")

    except json.JSONDecodeError as e:
        # Fallback: simple rule-based grading
        return fallback_grading(output_content, expectations_texts, metrics, timing)
    except subprocess.TimeoutExpired:
        return fallback_grading(output_content, expectations_texts, metrics, timing)
    except Exception as e:
        return fallback_grading(output_content, expectations_texts, metrics, timing, str(e))


def fallback_grading(output: str, expectations: List[str], metrics: dict, timing: dict, error: str = None) -> dict:
    """Fallback grading using simple rules when LLM grading fails."""
    expectations_results = []

    for exp in expectations:
        # Simple heuristics
        passed = len(output) > 100  # At least some content
        evidence = f"Output length: {len(output)} chars"

        # Check if expectation text appears in output
        if exp.lower() in output.lower():
            passed = True
            evidence = f"Found matching content in output"

        expectations_results.append({
            "text": exp,
            "passed": passed,
            "evidence": evidence
        })

    passed_count = sum(1 for e in expectations_results if e["passed"])
    total = len(expectations_results)

    return {
        "expectations": expectations_results,
        "summary": {
            "passed": passed_count,
            "failed": total - passed_count,
            "total": total,
            "pass_rate": passed_count / total if total else 0
        },
        "claims": [],
        "eval_feedback": {
            "suggestions": [{"reason": "LLM grading failed, using fallback rules"}],
            "overall": "Fallback grading used"
        },
        "execution_metrics": metrics,
        "timing": timing,
        "grading_method": "fallback",
        "error": error
    }


# =============================================================================
# Step 6: Aggregate and Generate Report with Analyst Pass
# =============================================================================

def analyze_benchmark_patterns(workspace: Path, benchmark_data: dict) -> List[str]:
    """
    Perform analyst pass on benchmark results.

    Following skill-creator's analyzer.md:
    - Identify non-discriminating assertions (always pass regardless of skill)
    - Find high-variance evals (possibly flaky)
    - Surface time/token tradeoffs
    """
    observations = []

    run_summary = benchmark_data.get("run_summary", {})
    with_skill = run_summary.get("with_skill", {})
    without_skill = run_summary.get("without_skill", {})

    # Check pass rates
    with_pass_rate = with_skill.get("pass_rate", {}).get("mean", 0)
    without_pass_rate = without_skill.get("pass_rate", {}).get("mean", 0)

    # Observation 1: Non-discriminating tests
    if abs(with_pass_rate - without_pass_rate) < 0.1:
        observations.append(
            f"⚠️ Tests may not be discriminating: with_skill ({with_pass_rate*100:.1f}%) "
            f"and without_skill ({without_pass_rate*100:.1f}%) have similar pass rates. "
            f"Consider adding more challenging test cases."
        )

    # Observation 2: Skill helps significantly
    if with_pass_rate - without_pass_rate > 0.2:
        observations.append(
            f"✅ Skill provides significant value: +{(with_pass_rate - without_pass_rate)*100:.1f}% "
            f"improvement in pass rate."
        )

    # Observation 3: Time tradeoffs
    with_time = with_skill.get("time", {}).get("mean", 0)
    without_time = without_skill.get("time", {}).get("mean", 0)
    if with_time > 0 and without_time > 0:
        time_diff = with_time - without_time
        if abs(time_diff) > 10:
            direction = "slower" if time_diff > 0 else "faster"
            observations.append(
                f"⏱️ Time tradeoff: with_skill is {abs(time_diff):.1f}s {direction} "
                f"than without_skill."
            )

    # Observation 4: Token usage
    with_tokens = with_skill.get("tokens", {}).get("mean", 0)
    without_tokens = without_skill.get("tokens", {}).get("mean", 0)
    if with_tokens > 0 and without_tokens > 0:
        token_diff = with_tokens - without_tokens
        if abs(token_diff) > 100:
            direction = "more" if token_diff > 0 else "fewer"
            observations.append(
                f"📊 Token usage: with_skill uses {abs(int(token_diff))} {direction} tokens "
                f"on average."
            )

    # Observation 5: High variance detection
    with_stddev = with_skill.get("pass_rate", {}).get("stddev", 0)
    if with_stddev > 0.2:
        observations.append(
            f"🔄 High variance detected: with_skill pass rate has ±{with_stddev*100:.1f}% "
            f"standard deviation. Results may be inconsistent."
        )

    # Analyze claims from grading files
    all_claims = []
    grading_files = list(workspace.glob("eval-*/with_skill/run-1/grading.json"))
    for gf in grading_files:
        try:
            grading = json.loads(gf.read_text())
            all_claims.extend(grading.get("claims", []))
        except:
            pass

    # Observation 6: Unverified claims
    unverified_claims = [c for c in all_claims if not c.get("verified", True)]
    if unverified_claims:
        observations.append(
            f"🔍 Found {len(unverified_claims)} unverified claim(s) in outputs - may need review."
        )

    # Analyze eval_feedback
    eval_suggestions = []
    for gf in grading_files:
        try:
            grading = json.loads(gf.read_text())
            feedback = grading.get("eval_feedback", {})
            eval_suggestions.extend(feedback.get("suggestions", []))
        except:
            pass

    if eval_suggestions:
        unique_reasons = list(set(s.get("reason", "") for s in eval_suggestions if s.get("reason")))
        for reason in unique_reasons[:3]:  # Top 3 unique suggestions
            observations.append(f"💡 Eval improvement: {reason}")

    return observations


def aggregate_and_report(workspace: Path, skill_name: str):
    """
    Aggregate results and generate benchmark report with analyst pass.

    Following skill-creator's workflow:
    1. Run aggregate benchmark script
    2. Perform analyst pass on the results
    3. Generate review viewer HTML
    """
    print_banner("Step 6: Aggregating Results + Analyst Pass")

    # Run aggregate benchmark
    print_info("Running aggregation script...")
    success, stdout, stderr = run_command(
        ["python", "-m", "scripts.aggregate_benchmark",
         str(workspace),
         "--skill-name", skill_name],
        timeout=60
    )

    # Check benchmark file
    benchmark_file = workspace / "benchmark.json"
    if not benchmark_file.exists():
        print_fail("benchmark.json not generated")
        return None

    benchmark = json.loads(benchmark_file.read_text())
    summary = benchmark.get("run_summary", {})

    with_skill = summary.get("with_skill", {}).get("pass_rate", {})
    without_skill = summary.get("without_skill", {}).get("pass_rate", {})

    print(flush=True)
    print_info("=== Benchmark Summary ===")

    with_mean = with_skill.get("mean", 0)
    without_mean = without_skill.get("mean", 0)

    print(f"  With Skill:    {with_mean*100:.1f}% pass rate", flush=True)
    print(f"  Without Skill: {without_mean*100:.1f}% pass rate", flush=True)
    print(f"  Delta:         {summary.get('delta', {}).get('pass_rate', '+0.00')}", flush=True)
    print(flush=True)

    # === Analyst Pass ===
    print_info("=== Analyst Pass ===")
    observations = analyze_benchmark_patterns(workspace, benchmark)

    if observations:
        for obs in observations:
            print(f"  {obs}", flush=True)
    else:
        print_info("No significant patterns detected.")

    # Save observations to benchmark
    benchmark["analyst_observations"] = observations
    benchmark_file.write_text(json.dumps(benchmark, ensure_ascii=False, indent=2))

    print(flush=True)
    print_pass(f"Benchmark saved to: {benchmark_file}")

    # Print benchmark.md content
    benchmark_md = workspace / "benchmark.md"
    if benchmark_md.exists():
        print(flush=True)
        print_info("Benchmark Report:")
        print(benchmark_md.read_text(), flush=True)

    # Generate static review HTML
    print(flush=True)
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
    parser.add_argument("--grader-workers", type=int, default=3, help="Max parallel LLM grading tasks")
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

    # Step 3-6: Functional tests (parallel subagents + LLM grading)
    if not args.skip_functional:
        evals_path = generate_functional_test_cases(skill_path, use_llm=not args.no_llm)
        workspace = run_functional_tests_parallel(skill_path, evals_path, args.workers)

        evals_data = json.loads(evals_path.read_text(encoding='utf-8'))
        grade_results_with_llm(workspace, evals_data, args.grader_workers)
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
