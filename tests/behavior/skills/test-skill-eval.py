#!/usr/bin/env python3
# =============================================================================
# Test: Skill Evaluation (Trigger + Functional)
# =============================================================================
# This script uses skill-eval-helper's real skill trigger mechanism:
# 1. Generate trigger test cases
# 2. Run trigger tests with run_eval.py (command file mechanism)
# 3. Generate functional test cases
# 4. Spawn all subagents in parallel (with_skill AND without_skill together)
#    - with_skill: installs skill via .claude/commands/ so it triggers naturally
#    - without_skill: no skill installed, pure baseline
# 5. Detect whether skill was actually triggered in with_skill runs
# 6. Grade results with LLM grader subagent (following agents/grader.md)
# 7. Aggregate and generate review viewer with analyst pass
# =============================================================================

import argparse
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
import uuid
import re
import select
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

# Inline parse_skill_md (avoids dependency on skill-eval-helper module path)
def parse_skill_md(skill_path: Path) -> tuple[str, str, str]:
    """Parse a SKILL.md file, returning (name, description, full_content)."""
    content = (skill_path / "SKILL.md").read_text()
    lines = content.split("\n")

    if lines[0].strip() != "---":
        raise ValueError("SKILL.md missing frontmatter (no opening ---)")

    end_idx = None
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_idx = i
            break

    if end_idx is None:
        raise ValueError("SKILL.md missing frontmatter (no closing ---)")

    name = ""
    description = ""
    frontmatter_lines = lines[1:end_idx]
    i = 0
    while i < len(frontmatter_lines):
        line = frontmatter_lines[i]
        if line.startswith("name:"):
            name = line[len("name:"):].strip().strip('"').strip("'")
        elif line.startswith("description:"):
            value = line[len("description:"):].strip()
            if value in (">", "|", ">-", "|-"):
                continuation_lines: list[str] = []
                i += 1
                while i < len(frontmatter_lines) and (frontmatter_lines[i].startswith("  ") or frontmatter_lines[i].startswith("\t")):
                    continuation_lines.append(frontmatter_lines[i].strip())
                    i += 1
                description = " ".join(continuation_lines)
                continue
            else:
                description = value.strip('"').strip("'")
        i += 1

    return name, description, content

# =============================================================================
# Configuration
# =============================================================================

SCRIPT_DIR = Path(__file__).parent
SKILLS_DIR = SCRIPT_DIR.parent.parent.parent
TEST_CASES_DIR = SCRIPT_DIR / "test-cases"
SKILL_EVAL_HELPER = SKILLS_DIR / ".claude" / "skills" / "skill-eval-helper"
GRADER_AGENT_PATH = SKILL_EVAL_HELPER / "agents" / "grader.md"

log = logging.getLogger("skill-eval")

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

def run_command(cmd: list, timeout: int = 300, cwd: Path = None) -> tuple:
    """Run a command and return (success, stdout, stderr)."""
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd or SKILLS_DIR
        )
        return result.returncode == 0, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return False, "", "Timeout"
    except Exception as e:
        return False, "", str(e)


def find_project_root() -> Path:
    """Find project root by walking up looking for .claude/ or .opencode/ directory."""
    current = Path.cwd()
    for parent in [current, *current.parents]:
        if (parent / ".claude").is_dir() or (parent / ".opencode").is_dir():
            return parent
    return current


def _inject_opencode_api_key():
    """Inject API key from environment into .opencode/opencode.json."""
    api_key = os.environ.get("QIANFAN_API_KEY", "")
    config_path = SKILLS_DIR / ".opencode" / "opencode.json"

    if not config_path.exists():
        return

    content = config_path.read_text(encoding="utf-8")
    if "${QIANFAN_API_KEY}" not in content:
        return

    if not api_key:
        log.warning("QIANFAN_API_KEY not set — OpenCode LLM calls will fail")
        log.warning("Set it via: export QIANFAN_API_KEY=your-key-here")
        return

    content = content.replace("${QIANFAN_API_KEY}", api_key)
    config_path.write_text(content, encoding="utf-8")
    log.info("Injected QIANFAN_API_KEY into %s", config_path)


def _parse_json_from_llm_output(raw: str) -> Optional[dict]:
    """Extract and parse a JSON object from LLM output text.

    Strips markdown fences and searches for the first valid JSON object.
    Returns None if no valid JSON is found.
    """
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned)
        cleaned = cleaned.strip()

    for i, ch in enumerate(cleaned):
        if ch == "{":
            for j in range(len(cleaned), i, -1):
                try:
                    return json.loads(cleaned[i:j])
                except json.JSONDecodeError:
                    continue
    return None


# =============================================================================
# Platform Abstraction
# =============================================================================

TOOL_NAME_MAP = {
    "bash": "Bash", "read": "Read", "write": "Write",
    "edit": "Edit", "skill": "Skill",
}


def extract_text_from_opencode_json(stdout: str) -> str:
    """Extract plain text output from OpenCode's JSON event stream."""
    texts = []
    for line in stdout.strip().split("\n"):
        try:
            event = json.loads(line)
            if event.get("type") == "text":
                texts.append(event.get("part", {}).get("text", ""))
        except (json.JSONDecodeError, AttributeError):
            continue
    return "\n".join(texts)


def run_simple_llm(platform: str, prompt: str, timeout: int = 120, cwd: Path = None) -> tuple:
    """Run a simple LLM call and return (success, text_output, stderr)."""
    work_dir = cwd or SKILLS_DIR
    if platform == "claude":
        cmd = ["claude", "-p", prompt, "--print"]
    else:
        cmd = ["opencode", "run", "--format", "json", "--dir", str(work_dir), prompt]

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd
        )
        stdout = result.stdout
        if platform == "opencode":
            if result.returncode != 0:
                log.warning("run_simple_llm opencode failed: rc=%d stderr=%s", result.returncode, result.stderr[:300])
            elif not stdout.strip():
                log.warning("run_simple_llm opencode: empty stdout, stderr=%s", result.stderr[:300])
            else:
                stdout = extract_text_from_opencode_json(stdout)
        return result.returncode == 0, stdout, result.stderr
    except subprocess.TimeoutExpired:
        return False, "", "Timeout"
    except Exception as e:
        return False, "", str(e)


@dataclass
class ParsedEvent:
    """Normalized result from parsing a single stream event."""
    output_content: Optional[str] = None
    transcript_parts: list = field(default_factory=list)
    tool_calls_delta: dict = field(default_factory=dict)
    total_tool_calls_delta: int = 0
    skill_triggered: bool = False
    skill_leaked: bool = False
    tokens: dict = field(default_factory=dict)


def parse_stream_event(event: dict, platform: str, config: str,
                       command_stem: str = None, skill_name: str = None,
                       skill_path: str = None) -> ParsedEvent:
    """Parse a stream event based on platform and return normalized result."""
    if platform == "claude":
        return _parse_claude_event(event, config, command_stem)
    else:
        return _parse_opencode_event(event, config, skill_name, skill_path)


def _parse_claude_event(event: dict, config: str, command_stem: str = None) -> ParsedEvent:
    """Parse a Claude Code stream-json event."""
    parsed = ParsedEvent()
    event_type = event.get("type")

    if event_type == "result":
        parsed.output_content = event.get("result", "")

    elif event_type == "assistant":
        message = event.get("message", {})
        content = message.get("content", [])
        for item in content:
            if item.get("type") == "text":
                parsed.transcript_parts.append(f"## Assistant\n{item.get('text', '')}")
            elif item.get("type") == "tool_use":
                tool_name = item.get("name", "")
                tool_input = item.get("input", {})
                parsed.total_tool_calls_delta = 1
                parsed.tool_calls_delta = {tool_name: 1}
                parsed.transcript_parts.append(
                    f"## Tool: {tool_name}\n```json\n{json.dumps(tool_input, ensure_ascii=False, indent=2)}\n```"
                )
                if config == "with_skill" and command_stem:
                    if tool_name == "Skill" and command_stem in tool_input.get("skill", ""):
                        parsed.skill_triggered = True
                    elif tool_name == "Read" and command_stem in tool_input.get("file_path", ""):
                        parsed.skill_triggered = True

    elif event_type == "stream_event":
        se = event.get("event", {})
        if se.get("type") == "content_block_start":
            cb = se.get("content_block", {})
            if cb.get("type") == "tool_use" and config == "with_skill":
                tool_name = cb.get("name", "")
                if tool_name in ("Skill", "Read"):
                    parsed.skill_triggered = True

    return parsed


def _parse_opencode_event(event: dict, config: str, skill_name: str = None, skill_path: str = None) -> ParsedEvent:
    """Parse an OpenCode JSON event."""
    parsed = ParsedEvent()
    event_type = event.get("type")
    part = event.get("part", {})

    if event_type == "text":
        text = part.get("text", "")
        parsed.output_content = text
        parsed.transcript_parts.append(f"## Assistant\n{text}")

    elif event_type == "tool_use":
        raw_tool = part.get("tool", "")
        tool_name = TOOL_NAME_MAP.get(raw_tool, raw_tool)
        state = part.get("state", {})
        tool_input = state.get("input", {})
        tool_output = state.get("output", "")
        parsed.total_tool_calls_delta = 1
        parsed.tool_calls_delta = {tool_name: 1}
        if tool_name == "Write" and "content" in tool_input:
            write_path = tool_input.get("file_path", tool_input.get("filePath", ""))
            write_content = tool_input["content"]
            parsed.transcript_parts.append(f"## Tool: Write -> {write_path}\n{write_content}")
        else:
            parsed.transcript_parts.append(
                f"## Tool: {tool_name}\n```json\n{json.dumps(tool_input, ensure_ascii=False, indent=2)}\n```"
            )
        if tool_output and isinstance(tool_output, str) and len(tool_output) > 50:
            parsed.transcript_parts.append(f"## Tool Output ({tool_name})\n{tool_output[:3000]}")
        if config == "with_skill":
            if tool_name == "Skill" and skill_name:
                skill_input_name = tool_input.get("name", "")
                if skill_input_name == skill_name or skill_name in str(tool_input):
                    parsed.skill_triggered = True
            elif tool_name == "Read" and skill_path:
                file_path = tool_input.get("filePath", "")
                if skill_path in file_path and "SKILL.md" in file_path:
                    parsed.skill_triggered = True
        elif config == "without_skill" and skill_path:
            if tool_name in ("Read", "Glob"):
                target = str(tool_input.get("filePath", "")) + str(tool_input.get("pattern", ""))
                if skill_path in target or (skill_name and skill_name in target):
                    parsed.skill_leaked = True

    elif event_type == "step_finish":
        parsed.tokens = part.get("tokens", {})

    return parsed

# =============================================================================
# Step 0: Skill Quality Scoring
# =============================================================================

_SCORE_RUBRIC = r'''---
name: skill-scorer
description: Evaluate and score skills against a structured rubric.
---

# Skill Scorer

Score whether the skill is procedurally actionable, structurally lean, error-resilient, and domain-appropriate.

## Pre-screening (veto)

1. **Non-pure-fact-retrieval**: Must contain procedural guidance.
2. **No task leakage**: Must apply to a class of problems, not one instance.
3. **Verifiable output**: Must have machine-verifiable success criteria.

Knowledge/Reference skills auto-pass items 1 and 3.

## Rubric

### A. Procedural Quality (40pts)
- A1. Step-by-step action-oriented (0-15)
- A2. Output spec & constraints (0-15): format +5, success criteria +5, constraints +5
- A3. Example quality (0-10)

### B. Length & Structure (25pts)
- B1. Optimal length (0-15): 2K-8K=15, 8K-15K=10, >15K or <500=5, <200=0
- B2. Structural clarity (0-10): markdown +5, info density +5

### C. Error Handling (20pts)
- C1. Exception coverage & sanity check (0-10)
- C2. Recovery & termination (0-10)

### D. Domain Bonus (15pts)
- D1. Domain gain (0-15): manuf/bio=15, security/finance=10, office=5, basic SWE=0
- Current repo (Ascend C/NPU) = manufacturing/hardware acceleration → D1=15

## Skill Type Calibration

| Type | A1 | C1/C2 |
|------|-----|-------|
| Knowledge/Reference | auto 8 | auto 6/6 |
| Debugging/Diagnostic | normal | high standard |
| Code Generation | normal | medium |
| Workflow/Orchestration | normal | medium |

## Output

ONLY valid JSON (no markdown, no commentary). Do NOT Unicode-escape non-ASCII.
```json
{
  "skill_name": "", "skill_type": "", "date": "", "scored_by": "skill-scorer",
  "evidence_files": [], "prescreening": {"not_pure_fact_retrieval": {"pass": true, "evidence": ""}, "no_task_leakage": {"pass": true, "evidence": ""}, "verifiable_output_criteria": {"pass": true, "evidence": ""}},
  "veto_triggered": false,
  "scores": {
    "A_procedural_instruction_quality": {"A1_step_by_step_action_oriented": 0, "A2_output_spec_and_constraints": 0, "A3_example_quality": 0, "subtotal": 0},
    "B_length_structure": {"B1_optimal_length_control": 0, "B2_structural_clarity": 0, "subtotal": 0},
    "C_error_handling_validation": {"C1_exception_coverage_sanity_check": 0, "C2_recovery_termination": 0, "subtotal": 0},
    "D_domain_bonus": {"D1_domain_bonus": 0, "subtotal": 0},
    "total": 0
  },
  "evidence_notes": {"A1": "", "A2": "", "A3": "", "B1": "", "B2": "", "C1": "", "C2": "", "D1": ""},
  "overall_risk": "NORMAL",
  "conclusion": {"score_interpretation": "", "key_strengths": [], "key_issues": [], "top_improvement_priorities": []}
}
```'''


def _build_scoring_prompt(skill_path: Path, skill_md: str, evidence_files: list) -> str:
    """Build the LLM scoring prompt from skill content and evidence."""
    resource_listing = "\n".join(evidence_files) if evidence_files else "(none)"
    return (
        "You are the skill-scorer. Evaluate the skill below using the rubric. "
        "Produce ONLY valid JSON matching the output schema — no markdown fences, "
        "no commentary before or after the JSON.\n\n"
        f"=== SCORING RUBRIC ===\n{_SCORE_RUBRIC}\n=== End RUBRIC ===\n\n"
        f"Skill directory: {skill_path}\n\n"
        f"=== SKILL.md ===\n{skill_md}\n=== End SKILL.md ===\n\n"
        f"Bundled resources in skill directory:\n{resource_listing}\n\n"
        "Score each item per the rubric's scale. Check prescreening vetoes. Output the full JSON."
    )


def score_skill(skill_path: Path, platform: str = "opencode"):
    """Score a skill's quality using the inline rubric via LLM."""
    log.info("=" * 60 + "\n Step 0: Skill Quality Scoring\n" + "=" * 60)

    skill_md_path = skill_path / "SKILL.md"
    if not skill_md_path.exists():
        log.warning("SKILL.md not found, skipping scoring")
        return None

    skill_md = skill_md_path.read_text(encoding="utf-8")
    evidence_files = []
    for p in sorted(skill_path.rglob("*")):
        if p.is_symlink() or not p.is_file() or p.name == "SKILL.md":
            continue
        evidence_files.append(p.relative_to(skill_path).as_posix())

    log.info("Scoring skill: %s", skill_path.name)
    log.info("Evidence files: %d", len(evidence_files))

    prompt = _build_scoring_prompt(skill_path, skill_md, evidence_files)
    success, stdout, stderr = run_simple_llm(platform, prompt, timeout=300, cwd=SKILLS_DIR)

    if not success:
        log.error("Scoring LLM call failed: %s", stderr[:200])
        return None

    result = _parse_json_from_llm_output(stdout.strip())
    if result is None:
        log.error("Could not parse scoring JSON from LLM output")
        log.info("Raw output (first 300 chars): %s", stdout.strip()[:300])
        return None

    total = result.get("scores", {}).get("total", 0)
    skill_type = result.get("skill_type", "unknown")
    risk = result.get("overall_risk", "UNKNOWN")
    veto = result.get("veto_triggered", False)

    if veto:
        log.error("Score: %d/100 (VETO TRIGGERED) | Type: %s | Risk: %s", total, skill_type, risk)
    else:
        status = "PASS" if total >= 70 else "WARN" if total >= 50 else "FAIL"
        log.info("Score: %d/100 | Type: %s | Risk: %s | %s", total, skill_type, risk, status)

    issues = result.get("conclusion", {}).get("key_issues", [])
    if issues:
        log.info("Key issues: %s", "; ".join(issues[:3]))

    score_dir = TEST_CASES_DIR / skill_path.name
    score_dir.mkdir(parents=True, exist_ok=True)
    score_file = score_dir / "score.json"
    score_file.write_text(json.dumps(result, ensure_ascii=False, indent=2))
    log.info("Score saved to: %s", score_file)

    return result


# =============================================================================
# Step 1: Generate Trigger Test Cases
# =============================================================================

def _generate_trigger_cases_llm(skill_name: str, description: str,
                                output_path: Path, platform: str):
    """Generate trigger test cases via LLM, falling back to defaults on failure."""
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

    success, stdout, stderr = run_simple_llm(platform, prompt, timeout=120, cwd=SKILLS_DIR)

    if success:
        try:
            json_start = stdout.find('[')
            json_end = stdout.rfind(']') + 1
            if json_start >= 0 and json_end > json_start:
                eval_set = json.loads(stdout[json_start:json_end])
                output_path.write_text(json.dumps(eval_set, ensure_ascii=False, indent=2))
                log.info("[PASS] Generated %d test cases", len(eval_set))
                return
            raise ValueError("No JSON array found in output")
        except json.JSONDecodeError as e:
            log.error("Failed to parse JSON: %s", e)
    else:
        log.error("LLM generation failed: %s", stderr)

    create_default_trigger_cases(skill_name, description, output_path)


def generate_trigger_test_cases(skill_path: Path, use_llm: bool = True, platform: str = "opencode") -> Path:
    """Generate trigger test cases for a skill."""
    log.info("=" * 60 + "\n Step 1: Generating Trigger Test Cases\n" + "=" * 60)

    skill_name, description, _ = parse_skill_md(skill_path)
    log.info("Skill: %s", skill_name)
    log.info("Description: %s...", description[:60])

    evals_dir = TEST_CASES_DIR / skill_name / "trigger-test"
    evals_dir.mkdir(parents=True, exist_ok=True)
    eval_set_path = evals_dir / "eval-set.json"

    if eval_set_path.exists():
        existing = json.loads(eval_set_path.read_text(encoding='utf-8'))
        if existing:
            log.info("Using existing trigger test cases: %s", eval_set_path)
            return eval_set_path

    if use_llm:
        _generate_trigger_cases_llm(skill_name, description, eval_set_path, platform)
    else:
        create_default_trigger_cases(skill_name, description, eval_set_path)

    log.info("Test cases saved to: %s", eval_set_path)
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
    log.info("Created %d default test cases", len(eval_set))

# =============================================================================
# Step 2: Run Trigger Tests
# =============================================================================

def run_trigger_tests(skill_path: Path, eval_set_path: Path, runs_per_query: int = 3, platform: str = "opencode") -> dict:
    """Run trigger tests using test-skill-trigger-eval.py."""
    log.info("=" * 60 + "\n Step 2: Running Trigger Tests\n" + "=" * 60)

    log.info("Skill: %s", skill_path)
    log.info("Eval set: %s", eval_set_path)
    log.info("Runs per query: %d", runs_per_query)
    log.info("Platform: %s", platform)

    trigger_script = SCRIPT_DIR / "test-skill-trigger-eval.py"
    success, stdout, stderr = run_command(
        ["python3", str(trigger_script),
         "--eval-set", str(eval_set_path),
         "--skill-path", str(skill_path),
         "--runs-per-query", str(runs_per_query),
         "--platform", platform,
         "--verbose"],
        timeout=600
    )

    results_path = SKILLS_DIR / ".eval-workspace" / skill_path.name / "trigger-results.json"

    if stdout:
        try:
            result = json.loads(stdout)
            passed = result.get("summary", {}).get("passed", 0)
            total = result.get("summary", {}).get("total", 0)
            log.info("Results: %d/%d passed (%d%%)", passed, total, 100*passed//total if total else 0)

            results_path.parent.mkdir(parents=True, exist_ok=True)
            results_path.write_text(json.dumps(result, ensure_ascii=False, indent=2))
            log.info("Results saved to: %s", results_path)
            return result
        except json.JSONDecodeError:
            log.warning("Trigger test stdout was not valid JSON (first 200 chars): %s", stdout[:200])

    if stderr:
        log.warning("Trigger test stderr: %s", stderr[:500])
    if not success:
        log.error("Trigger test script exited with error")

    log.warning("Could not parse trigger test results")
    return {}

# =============================================================================
# Step 3: Generate Functional Test Cases
# =============================================================================

def _generate_functional_cases_llm(skill_name: str, description: str,
                                   output_path: Path, platform: str):
    """Generate functional test cases via LLM, falling back to defaults on failure."""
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

    success, stdout, stderr = run_simple_llm(platform, prompt, timeout=120, cwd=SKILLS_DIR)

    if success:
        try:
            json_start = stdout.find('{')
            json_end = stdout.rfind('}') + 1
            if json_start >= 0 and json_end > json_start:
                evals_data = json.loads(stdout[json_start:json_end])
                output_path.write_text(json.dumps(evals_data, ensure_ascii=False, indent=2))
                log.info("[PASS] Generated %d test cases", len(evals_data.get('evals', [])))
                return
            raise ValueError("No JSON object found")
        except json.JSONDecodeError as e:
            log.error("Failed to parse JSON: %s", e)
    else:
        log.error("LLM generation failed: %s", stderr)

    create_default_functional_cases(skill_name, description, output_path)


def generate_functional_test_cases(skill_path: Path, use_llm: bool = True, platform: str = "opencode") -> Path:
    """Generate functional test cases for a skill."""
    log.info("=" * 60 + "\n Step 3: Generating Functional Test Cases\n" + "=" * 60)

    skill_name, description, _ = parse_skill_md(skill_path)
    log.info("Skill: %s", skill_name)

    evals_dir = TEST_CASES_DIR / skill_name / "functional"
    evals_dir.mkdir(parents=True, exist_ok=True)
    evals_path = evals_dir / "evals.json"

    if evals_path.exists():
        existing = json.loads(evals_path.read_text(encoding='utf-8'))
        if existing.get("evals"):
            log.info("Using existing evals.json with %d test cases", len(existing['evals']))
            return evals_path

    if use_llm:
        _generate_functional_cases_llm(skill_name, description, evals_path, platform)
    else:
        create_default_functional_cases(skill_name, description, evals_path)

    log.info("Test cases saved to: %s", evals_path)
    return evals_path


def create_default_functional_cases(skill_name: str, description: str, output_path: Path):
    """Create default functional test cases."""
    evals_data = {
        "skill_name": skill_name,
        "evals": [
            {
                "id": 1,
                "prompt": "生成一份需求分析文档，以 Add 算子为例",
                "expected_output": "输出符合模板结构的需求分析文档",
                "assertions": [
                    {"text": "输出包含需求背景", "type": "contains", "value": "需求背景"},
                    {"text": "输出包含算子规格", "type": "contains", "value": "算子规格"},
                    {"text": "输出包含 API 接口定义", "type": "contains", "value": "接口"}
                ],
                "files": []
            },
            {
                "id": 2,
                "prompt": "编写一份详细设计文档，以 Add 算子为例",
                "expected_output": "输出符合模板结构的详细设计文档",
                "assertions": [
                    {"text": "输出包含设计说明", "type": "contains", "value": "设计"},
                    {"text": "输出包含接口设计", "type": "contains", "value": "接口"}
                ],
                "files": []
            },
            {
                "id": 3,
                "prompt": "生成 aclnnAPI 接口文档，以 Add 算子为例",
                "expected_output": "输出符合模板的 aclnnAPI 接口文档",
                "assertions": [
                    {"text": "输出包含接口声明", "type": "contains", "value": "aclnn"},
                    {"text": "输出包含参数说明", "type": "contains", "value": "参数"}
                ],
                "files": []
            }
        ]
    }
    output_path.write_text(json.dumps(evals_data, ensure_ascii=False, indent=2))
    log.info("Created %d default test cases", len(evals_data['evals']))

# =============================================================================
# Step 4: Run Functional Tests (Parallel Subagents with Real Skill Triggering)
# =============================================================================

def create_skill_command_file(skill_name: str, skill_description: str, skill_content: str, project_root: Path) -> Path:
    """Create a temporary command file so the skill appears in Claude's available skills."""
    unique_id = uuid.uuid4().hex[:8]
    clean_name = f"{skill_name}-skill-{unique_id}"
    project_commands_dir = project_root / ".claude" / "commands"
    command_file = project_commands_dir / f"{clean_name}.md"

    project_commands_dir.mkdir(parents=True, exist_ok=True)
    indented_desc = "\n  ".join(skill_description.split("\n"))
    command_content = (
        f"---\ndescription: |\n  {indented_desc}\n---\n\n{skill_content}"
    )
    command_file.write_text(command_content)
    return command_file


def _prepare_eval_workspace(evals: list, workspace: Path):
    """Create eval directory structure and metadata files."""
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

        for config in ["with_skill", "without_skill"]:
            config_dir = eval_dir / config
            (config_dir / "outputs").mkdir(parents=True, exist_ok=True)
            (config_dir / "run-1").mkdir(parents=True, exist_ok=True)


def _build_subagent_tasks(evals: list, skill_path: Path, skill_name: str,
                          workspace: Path, platform: str,
                          command_file: Path, command_stem: str) -> list:
    """Build the list of with_skill/without_skill subagent task dicts."""
    tasks = []
    for eval_item in evals:
        eval_id = eval_item["id"]
        prompt = eval_item["prompt"]

        if platform == "claude":
            skill_hint = f"Use the /{command_stem} skill if it is relevant to this task."
        else:
            skill_hint = f"Use the {skill_name} skill if it is relevant to this task."

        with_skill_prompt = f"""Execute this task:
- Task: {prompt}
- Input files: none
- Save outputs to: {workspace}/eval-{eval_id}/with_skill/outputs/
- Outputs to save: the generated content or results

{skill_hint}
Save your final output to the specified output directory."""

        without_skill_prompt = f"""Execute this task:
- Task: {prompt}
- Input files: none
- Save outputs to: {workspace}/eval-{eval_id}/without_skill/outputs/
- Outputs to save: the generated content or results

IMPORTANT: Do NOT read any files under {skill_path} or its references/ directory. You must complete this task using only your own knowledge, without any skill or reference documents.

Save your final output to the specified output directory."""

        tasks.append({
            "eval_id": eval_id, "config": "with_skill",
            "prompt": with_skill_prompt, "skill_path": skill_path,
            "command_file": command_file, "command_stem": command_stem,
            "output_dir": workspace / f"eval-{eval_id}" / "with_skill" / "outputs",
            "run_dir": workspace / f"eval-{eval_id}" / "with_skill" / "run-1",
            "project_root": workspace.parent.parent.parent, "platform": platform,
            "skill_name": skill_name,
        })

        tasks.append({
            "eval_id": eval_id, "config": "without_skill",
            "prompt": without_skill_prompt, "skill_path": None,
            "command_file": None, "command_stem": None,
            "output_dir": workspace / f"eval-{eval_id}" / "without_skill" / "outputs",
            "run_dir": workspace / f"eval-{eval_id}" / "without_skill" / "run-1",
            "project_root": workspace.parent.parent.parent, "platform": platform,
            "skill_name": skill_name,
        })

    return tasks


def _preflight_check(project_root: Path):
    """Verify OpenCode can actually run before launching subagents."""
    try:
        check_result = subprocess.run(
            ["opencode", "run", "--format", "json", "reply OK"],
            capture_output=True, text=True, timeout=15,
            cwd=str(project_root), env={k: v for k, v in os.environ.items() if k != "CLAUDECODE"},
        )
        if check_result.returncode != 0:
            log.error("[PREFLIGHT] OpenCode test run failed (rc=%d)", check_result.returncode)
            log.error("[PREFLIGHT] stderr: %s", check_result.stderr[:500])
            log.error("OpenCode cannot call LLM. Ensure a provider is configured.")
        else:
            lines = [l for l in check_result.stdout.strip().split("\n") if l.strip()]
            has_text = any('"type":"text"' in l for l in lines)
            if has_text:
                log.info("[PREFLIGHT] OpenCode LLM access verified")
            else:
                log.warning("[PREFLIGHT] OpenCode returned %d events but no text output", len(lines))
    except subprocess.TimeoutExpired:
        log.error("[PREFLIGHT] OpenCode test run timed out (15s) - may be stuck")
    except Exception as e:
        log.warning("[PREFLIGHT] OpenCode check failed: %s", e)


def _run_subagents_parallel(tasks: list, max_workers: int, command_file: Path = None) -> list:
    """Execute subagent tasks in parallel and return results."""
    start_time = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {executor.submit(run_subagent_with_transcript, task): task for task in tasks}

        for future in as_completed(future_to_task):
            task = future_to_task[future]
            try:
                result = future.result()
                results.append(result)

                status = "PASS" if result.success else "FAIL"
                triggered_flag = ""
                if result.config == "with_skill" and not result.timing.get("skill_triggered", True):
                    triggered_flag = " [NOT TRIGGERED]"
                if result.config == "without_skill" and result.timing.get("skill_leaked", False):
                    triggered_flag = " [SKILL LEAKED]"
                log.info("  [%s] eval-%d (%s): %ds, %d chars%s",
                         status, result.eval_id, result.config,
                         result.timing.get('duration_ms', 0)//1000,
                         len(result.output), triggered_flag)
            except Exception as e:
                log.error("eval-%d (%s): %s", task['eval_id'], task['config'], str(e))
                results.append(SubagentResult(
                    eval_id=task["eval_id"], config=task["config"], success=False,
                    output="", transcript="", output_file=None, transcript_file=None,
                    timing={}, error=str(e)
                ))

    if command_file and command_file.exists():
        command_file.unlink()
        log.info("Cleaned up skill command file: %s", command_file)

    elapsed = time.time() - start_time
    log.info("All subagents completed in %.1fs", elapsed)
    log.info("Average time per subagent: %.1fs", elapsed/len(tasks))
    return results


def _report_subagent_stats(results: list):
    """Log trigger rate and skill leak statistics."""
    with_triggered = sum(1 for r in results if r.config == "with_skill" and r.timing.get("skill_triggered", False))
    with_total = sum(1 for r in results if r.config == "with_skill")
    if with_total > 0:
        log.info("Skill trigger rate: %d/%d (%d%%)", with_triggered, with_total, 100*with_triggered//with_total)

    without_leaked = sum(1 for r in results if r.config == "without_skill" and r.timing.get("skill_leaked", False))
    without_total = sum(1 for r in results if r.config == "without_skill")
    if without_leaked > 0:
        log.warning("Skill leaked in %d/%d without_skill runs — LLM read skill files despite isolation",
                    without_leaked, without_total)


def run_functional_tests_parallel(skill_path: Path, evals_path: Path, max_workers: int = 2, platform: str = "opencode") -> Path:
    """Run functional tests using parallel subagents with real skill triggering."""
    log.info("=" * 60 + "\n Step 4: Running Functional Tests (Parallel Subagents)\n" + "=" * 60)

    skill_name, description, skill_content = parse_skill_md(skill_path)
    evals_data = json.loads(evals_path.read_text(encoding='utf-8'))
    evals = evals_data.get("evals", [])

    log.info("Running %d functional tests...", len(evals))
    log.info("Spawning %d subagents (with_skill + without_skill)", len(evals) * 2)

    project_root = find_project_root()
    workspace = project_root / ".eval-workspace" / skill_name / "iteration-1"
    workspace.mkdir(parents=True, exist_ok=True)
    _prepare_eval_workspace(evals, workspace)

    command_file = None
    command_stem = None
    if platform == "claude":
        command_file = create_skill_command_file(skill_name, description, skill_content, project_root)
        command_stem = command_file.stem
        log.info("Created skill command file: %s", command_file)
    else:
        log.info("OpenCode: skill '%s' auto-discovered via plugin", skill_name)

    tasks = _build_subagent_tasks(evals, skill_path, skill_name, workspace, platform, command_file, command_stem)
    log.info("Launching %d subagents...", len(tasks))

    if platform == "opencode":
        _preflight_check(project_root)

    results = _run_subagents_parallel(tasks, max_workers, command_file)
    _report_subagent_stats(results)

    return workspace


# =============================================================================
# Subagent streaming and result processing
# =============================================================================

def _stream_subagent_output(process, platform, config, command_stem,
                            skill_name, skill_path, timeout, start_time):
    """Stream subagent stdout and parse events in real-time.

    Returns dict with: output_content, transcript_parts, tool_calls,
    total_tool_calls, skill_triggered, skill_leaked, timed_out, total_tokens.
    """
    buffer = ""
    output_content = ""
    transcript_parts = []
    tool_calls = {"Read": 0, "Write": 0, "Bash": 0, "Edit": 0, "Skill": 0}
    total_tool_calls = 0
    skill_triggered = False
    skill_leaked = False
    timed_out = False
    total_tokens = 0

    try:
        while time.time() - start_time < timeout:
            if process.poll() is not None:
                remaining = process.stdout.read()
                if remaining:
                    buffer += remaining.decode("utf-8", errors="replace")
                break

            ready, _, _ = select.select([process.stdout], [], [], 5.0)
            if not ready:
                continue

            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk:
                break
            buffer += chunk.decode("utf-8", errors="replace")

            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                    parsed = parse_stream_event(
                        event, platform, config,
                        command_stem=command_stem, skill_name=skill_name,
                        skill_path=str(skill_path) if config == "with_skill" else None
                    )

                    if parsed.output_content is not None:
                        if platform == "opencode":
                            output_content += parsed.output_content
                        else:
                            output_content = parsed.output_content

                    transcript_parts.extend(parsed.transcript_parts)
                    for tool, count in parsed.tool_calls_delta.items():
                        canonical = TOOL_NAME_MAP.get(tool, tool)
                        tool_calls[canonical] = tool_calls.get(canonical, 0) + count
                    total_tool_calls += parsed.total_tool_calls_delta

                    if parsed.skill_triggered:
                        skill_triggered = True
                    if parsed.skill_leaked:
                        skill_leaked = True
                    if parsed.tokens:
                        total_tokens = parsed.tokens.get("total", 0)

                except json.JSONDecodeError:
                    transcript_parts.append(line)

    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
            timed_out = True

    return {
        "output_content": output_content, "transcript_parts": transcript_parts,
        "tool_calls": tool_calls, "total_tool_calls": total_tool_calls,
        "skill_triggered": skill_triggered, "skill_leaked": skill_leaked,
        "timed_out": timed_out, "total_tokens": total_tokens,
        "remaining_buffer": buffer,
    }


def _enrich_subagent_output(output_content: str, output_dir: Path,
                            transcript_parts: list) -> str:
    """Enrich output by reading files or extracting tool outputs when output is sparse."""
    if not output_content.strip() and output_dir.exists():
        for f in sorted(output_dir.rglob("*")):
            if f.is_file() and f.stat().st_size > 0:
                try:
                    content = f.read_text(encoding="utf-8", errors="replace")
                    if content.strip():
                        output_content = content
                        break
                except Exception:
                    pass

    if len(output_content.strip()) < 100 and transcript_parts:
        tool_outputs = []
        for part in transcript_parts:
            if part.startswith("## Tool Output"):
                lines = part.split("\n", 1)
                if len(lines) > 1:
                    tool_outputs.append(lines[1].strip())
        if tool_outputs:
            enriched = output_content.strip() + "\n\n" if output_content.strip() else ""
            enriched += "--- Agent Tool Outputs ---\n"
            enriched += "\n\n".join(tool_outputs)
            output_content = enriched

    return output_content


def _save_subagent_artifacts(output_content: str, transcript: str,
                             timing_data: dict, metrics_data: dict,
                             output_dir: Path, run_dir: Path):
    """Save output, transcript, timing, and metrics files."""
    (output_dir / "output.txt").write_text(output_content)
    (run_dir / "transcript.md").write_text(transcript)
    (run_dir / "timing.json").write_text(json.dumps(timing_data, indent=2))
    (run_dir / "metrics.json").write_text(json.dumps(metrics_data, indent=2))


def _process_remaining_buffer(buffer: str, platform: str, config: str,
                             command_stem: str, skill_name: str,
                             skill_path: Optional[str]) -> tuple:
    """Process remaining buffer lines after stream ends.

    Returns (output_delta, skill_triggered, skill_leaked).
    """
    output_delta = ""
    skill_triggered = False
    skill_leaked = False
    if not buffer.strip():
        return output_delta, skill_triggered, skill_leaked

    for line in buffer.strip().split("\n"):
        try:
            event = json.loads(line.strip())
            parsed = parse_stream_event(
                event, platform, config, command_stem=command_stem,
                skill_name=skill_name,
                skill_path=str(skill_path) if config == "with_skill" else None
            )
            if parsed.output_content is not None:
                output_delta += parsed.output_content
            if parsed.skill_triggered:
                skill_triggered = True
            if parsed.skill_leaked:
                skill_leaked = True
        except json.JSONDecodeError:
            pass
    return output_delta, skill_triggered, skill_leaked


def _build_subagent_result(eval_id: int, config: str, prompt_text: str,
                           output_content: str, transcript_parts: list,
                           tool_calls: dict, total_tool_calls: int,
                           skill_triggered: bool, skill_leaked: bool,
                           timed_out: bool, total_tokens: int,
                           duration_ms: int, returncode: int,
                           output_dir: Path, run_dir: Path) -> SubagentResult:
    """Build transcript, save artifacts, and return SubagentResult."""
    trigger_status = "YES" if skill_triggered else "NO"
    transcript = (
        f"# Execution Transcript\n\n"
        f"## Task Prompt\n{prompt_text}\n\n"
        f"## Configuration\n- Config: {config}\n- Eval ID: {eval_id}\n"
        f"- Platform: opencode\n- Skill Triggered: {trigger_status if config == 'with_skill' else 'N/A'}\n"
        f"- Skill Leaked: {'YES' if skill_leaked else 'NO'}\n\n"
        f"## Execution Log\n{chr(10).join(transcript_parts)}\n\n"
        f"## Tool Calls Summary\n- Read: {tool_calls['Read']}\n- Write: {tool_calls['Write']}\n"
        f"- Bash: {tool_calls['Bash']}\n- Edit: {tool_calls['Edit']}\n- Skill: {tool_calls['Skill']}\n"
        f"- Total: {total_tool_calls}\n"
    )

    timing_data = {
        "total_tokens": total_tokens or (len(output_content) + len(transcript)) // 4,
        "duration_ms": duration_ms, "total_duration_seconds": duration_ms / 1000,
        "skill_triggered": skill_triggered if config == "with_skill" else None,
        "skill_leaked": skill_leaked if config == "without_skill" else None,
    }
    metrics_data = {
        "tool_calls": tool_calls, "total_tool_calls": total_tool_calls,
        "output_chars": len(output_content), "transcript_chars": len(transcript),
        "skill_triggered": skill_triggered if config == "with_skill" else None,
        "skill_leaked": skill_leaked if config == "without_skill" else None,
    }

    _save_subagent_artifacts(output_content, transcript, timing_data, metrics_data, output_dir, run_dir)

    return SubagentResult(
        eval_id=eval_id, config=config,
        success=not timed_out and returncode == 0,
        output=output_content, transcript=transcript,
        output_file=output_dir / "output.txt", transcript_file=run_dir / "transcript.md",
        timing=timing_data,
        error="Timeout (300s)" if timed_out else (None if returncode == 0 else "Non-zero return code")
    )


def _postprocess_streamed(streamed: dict, process, platform: str, config: str,
                          command_stem: str, skill_name: str,
                          skill_path: Optional[str], output_dir: Path,
                          transcript_parts: list) -> tuple:
    """Post-process streamed output: append stderr, process buffer, enrich.

    Returns (output_content, skill_triggered, skill_leaked).
    """
    output_content = streamed["output_content"]
    skill_triggered = streamed["skill_triggered"]
    skill_leaked = streamed["skill_leaked"]

    try:
        stderr_output = process.stderr.read().decode("utf-8", errors="replace") if process.stderr else ""
    except Exception:
        stderr_output = ""
    if stderr_output and not output_content.strip():
        transcript_parts.append(f"## stderr\n{stderr_output[:1000]}")

    buf_delta, buf_triggered, buf_leaked = _process_remaining_buffer(
        streamed["remaining_buffer"], platform, config, command_stem, skill_name, skill_path
    )
    if platform == "opencode":
        output_content += buf_delta
    if buf_triggered:
        skill_triggered = True
    if buf_leaked:
        skill_leaked = True

    output_content = _enrich_subagent_output(output_content, output_dir, transcript_parts)
    return output_content, skill_triggered, skill_leaked


def _build_subagent_command(config: str, platform: str, prompt_text: str,
                           project_root: Path) -> list:
    """Build the command list for a subagent process."""
    if platform == "claude":
        cmd = ["claude", "-p", prompt_text, "--output-format", "stream-json",
               "--verbose", "--dangerously-skip-permissions"]
        if config == "without_skill":
            cmd.extend(["--disallowedTools", "Skill"])
        return cmd
    return ["opencode", "run", "--format", "json", "--dir", str(project_root), prompt_text]


def run_subagent_with_transcript(task: dict) -> SubagentResult:
    """Run a single subagent task and save both output and transcript."""
    eval_id = task["eval_id"]
    config = task["config"]
    prompt_text = task["prompt"]
    output_dir = task["output_dir"]
    run_dir = task["run_dir"]
    project_root = task["project_root"]
    command_stem = task.get("command_stem")
    skill_name = task.get("skill_name")
    platform = task.get("platform", "opencode")
    timeout = 300

    start_time = time.time()
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    cmd = _build_subagent_command(config, platform, prompt_text, project_root)

    try:
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   cwd=str(project_root), env=env)

        streamed = _stream_subagent_output(
            process, platform, config, command_stem, skill_name,
            task.get("skill_path"), timeout, start_time
        )

        transcript_parts = streamed["transcript_parts"]
        output_content, skill_triggered, skill_leaked = _postprocess_streamed(
            streamed, process, platform, config, command_stem, skill_name,
            task.get("skill_path"), output_dir, transcript_parts
        )

        duration_ms = int((time.time() - start_time) * 1000)

        return _build_subagent_result(
            eval_id, config, prompt_text, output_content, transcript_parts,
            streamed["tool_calls"], streamed["total_tool_calls"],
            skill_triggered, skill_leaked, streamed["timed_out"],
            streamed["total_tokens"], duration_ms, process.returncode,
            output_dir, run_dir
        )

    except Exception as e:
        return SubagentResult(
            eval_id=eval_id, config=config, success=False, output="",
            transcript=f"Error: {str(e)}", output_file=None, transcript_file=None,
            timing={"skill_triggered": False}, error=str(e)
        )

# =============================================================================
# Step 5: Grade Results with LLM Grader Subagent
# =============================================================================

def _prepare_grading_tasks(evals: list, workspace: Path,
                           grader_instructions: str, platform: str) -> list:
    """Build the list of grading task dicts for parallel execution."""
    grading_tasks = []
    for eval_item in evals:
        eval_id = eval_item["id"]
        eval_name = eval_item.get("name", f"eval-{eval_id}")
        assertions = eval_item.get("assertions", [])
        expected = eval_item.get("expected_output", "")

        for config in ["with_skill", "without_skill"]:
            grading_tasks.append({
                "eval_id": eval_id, "eval_name": eval_name, "config": config,
                "assertions": assertions, "expected_output": expected,
                "workspace": workspace, "grader_instructions": grader_instructions,
                "platform": platform,
            })
    return grading_tasks


def grade_results_with_llm(workspace: Path, evals_data: dict, max_workers: int = 3, platform: str = "opencode"):
    """Grade functional test results using LLM grader subagent."""
    log.info("=" * 60 + "\n Step 5: Grading Results (LLM Grader Subagent)\n" + "=" * 60)

    evals = evals_data.get("evals", [])
    log.info("Grading %d evals x 2 configurations with LLM...", len(evals))
    log.info("Using agents/grader.md workflow")

    grader_instructions = ""
    if GRADER_AGENT_PATH.exists():
        grader_instructions = GRADER_AGENT_PATH.read_text(encoding='utf-8')
        log.info("Loaded grader instructions from: %s", GRADER_AGENT_PATH)
    else:
        log.warning("grader.md not found at %s, using built-in prompt", GRADER_AGENT_PATH)

    grading_tasks = _prepare_grading_tasks(evals, workspace, grader_instructions, platform)
    log.info("Running %d LLM grading tasks...", len(grading_tasks))

    start_time = time.time()
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {executor.submit(run_grader_subagent, task): task for task in grading_tasks}

        for future in as_completed(future_to_task):
            task = future_to_task[future]
            eval_id = task["eval_id"]
            config = task["config"]

            try:
                grading_result = future.result()
                grading_result["eval_id"] = eval_id
                grading_result["config"] = config

                eval_dir = workspace / f"eval-{eval_id}" / config
                grading_file = eval_dir / "run-1" / "grading.json"
                grading_file.write_text(json.dumps(grading_result, ensure_ascii=False, indent=2))

                summary = grading_result.get("summary", {})
                passed = summary.get("passed", 0)
                total = summary.get("total", 0)
                status = "PASS" if passed == total else "FAIL"
                log.info("  [%s] eval-%d %s: %d/%d", status, eval_id, config, passed, total)

            except Exception as e:
                log.error("eval-%d %s: grading failed - %s", eval_id, config, str(e))
                grading_file = workspace / f"eval-{eval_id}" / config / "run-1" / "grading.json"
                grading_file.write_text(json.dumps({
                    "expectations": [], "summary": {"passed": 0, "failed": 0, "total": 0, "pass_rate": 0},
                    "error": str(e)
                }, ensure_ascii=False, indent=2))

    elapsed = time.time() - start_time
    log.info("Grading completed in %.1fs", elapsed)


def _load_grading_inputs(task: dict) -> dict:
    """Read output, transcript, metrics, timing, and user_notes files for a grading task."""
    eval_dir = task["workspace"] / f"eval-{task['eval_id']}" / task["config"]
    output_file = eval_dir / "outputs" / "output.txt"
    transcript_file = eval_dir / "run-1" / "transcript.md"
    metrics_file = eval_dir / "run-1" / "metrics.json"
    timing_file = eval_dir / "run-1" / "timing.json"
    user_notes_file = eval_dir / "outputs" / "user_notes.md"

    output_content = output_file.read_text(encoding='utf-8', errors='replace') if output_file.exists() else ""
    transcript_content = transcript_file.read_text(encoding='utf-8', errors='replace') if transcript_file.exists() else ""
    user_notes_content = user_notes_file.read_text(encoding='utf-8', errors='replace') if user_notes_file.exists() else ""

    metrics = json.loads(metrics_file.read_text()) if metrics_file.exists() else {}
    timing = json.loads(timing_file.read_text()) if timing_file.exists() else {}

    return {
        "output_content": output_content, "transcript_content": transcript_content,
        "user_notes_content": user_notes_content, "metrics": metrics, "timing": timing,
        "eval_dir": eval_dir, "transcript_file": transcript_file,
    }


def _build_grading_prompt(expectations_texts: list, output_content: str,
                          transcript_content: str, user_notes_content: str,
                          grader_instructions: str, eval_dir: Path,
                          transcript_file: Path) -> str:
    """Build the LLM grading prompt from inputs and grader instructions."""
    if grader_instructions:
        grader_context = f"You are a Grader Agent. Follow these instructions exactly:\n\n{grader_instructions}\n\n---\n\nNow apply the above process to grade this specific run:\n\n"
    else:
        grader_context = "You are a Grader Agent. Evaluate the following execution results against expectations.\n\n"

    grading_prompt = f"""{grader_context}## Inputs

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
{transcript_content[:8000]}
```
"""

    if user_notes_content.strip():
        grading_prompt += f"\n## User Notes\n```\n{user_notes_content[:2000]}\n```\n"

    grading_prompt += """
## Required Output Format

Output ONLY a JSON object with this exact structure (do NOT fill execution_metrics or timing — those will be added programmatically):

```json
{
  "expectations": [{"text": "...", "passed": true, "evidence": "..."}],
  "summary": {"passed": 0, "failed": 0, "total": 0, "pass_rate": 0.0},
  "claims": [{"claim": "...", "type": "factual", "verified": true, "evidence": "..."}],
  "eval_feedback": {"suggestions": [], "overall": "..."}
}
```

Output ONLY the JSON, no other text."""
    return grading_prompt


def run_grader_subagent(task: dict) -> dict:
    """Run a single grading task using LLM with grader.md instructions."""
    inputs = _load_grading_inputs(task)

    # Build expectations list
    expectations_texts = [a.get("text", "") for a in task["assertions"] if a.get("text")]
    if task.get("expected_output"):
        expectations_texts.append(f"Output matches expected: {task['expected_output']}")
    if not expectations_texts:
        expectations_texts = ["Output is substantive and relevant"]

    grading_prompt = _build_grading_prompt(
        expectations_texts, inputs["output_content"], inputs["transcript_content"],
        inputs["user_notes_content"], task.get("grader_instructions", ""),
        inputs["eval_dir"], inputs["transcript_file"]
    )

    platform = task.get("platform", "opencode")
    try:
        success, stdout, stderr = run_simple_llm(platform, grading_prompt, timeout=120, cwd=SKILLS_DIR)
        if not success:
            raise ValueError(f"LLM grading failed: {stderr}")

        grading_result = _parse_json_from_llm_output(stdout)
        if grading_result is None:
            raise ValueError("No JSON found in grading response")

        grading_result["execution_metrics"] = {
            "tool_calls": inputs["metrics"].get("tool_calls", {}),
            "total_tool_calls": inputs["metrics"].get("total_tool_calls", 0),
            "output_chars": len(inputs["output_content"]),
            "transcript_chars": len(inputs["transcript_content"]),
        }
        grading_result["timing"] = {
            "executor_duration_seconds": inputs["timing"].get("total_duration_seconds", 0)
        }
        return grading_result

    except Exception as e:
        return fallback_grading(inputs["output_content"], expectations_texts, inputs["metrics"], inputs["timing"], str(e))


def fallback_grading(output: str, expectations: List[str], metrics: dict, timing: dict, error: str = None) -> dict:
    """Fallback grading using simple rules when LLM grading fails."""
    expectations_results = []
    for exp in expectations:
        passed = len(output) > 100
        evidence = f"Output length: {len(output)} chars"
        if exp.lower() in output.lower():
            passed = True
            evidence = "Found matching content in output"
        expectations_results.append({"text": exp, "passed": passed, "evidence": evidence})

    passed_count = sum(1 for e in expectations_results if e["passed"])
    total = len(expectations_results)

    return {
        "expectations": expectations_results,
        "summary": {"passed": passed_count, "failed": total - passed_count,
                     "total": total, "pass_rate": passed_count / total if total else 0},
        "claims": [],
        "eval_feedback": {"suggestions": [{"reason": "LLM grading failed, using fallback rules"}],
                          "overall": "Fallback grading used"},
        "execution_metrics": {"tool_calls": metrics.get("tool_calls", {}),
                              "total_tool_calls": metrics.get("total_tool_calls", 0),
                              "output_chars": len(output), "transcript_chars": 0},
        "timing": {"executor_duration_seconds": timing.get("total_duration_seconds", 0)},
        "grading_method": "fallback",
        "error": error
    }

# =============================================================================
# Step 6: Aggregate and Generate Report with Analyst Pass
# =============================================================================

def _check_pass_rate_patterns(with_pass_rate: float, without_pass_rate: float) -> list:
    """Check pass rate observations (non-discriminating tests and skill value)."""
    observations = []
    if abs(with_pass_rate - without_pass_rate) < 0.1:
        observations.append(
            f"Tests may not be discriminating: with_skill ({with_pass_rate*100:.1f}%) "
            f"and without_skill ({without_pass_rate*100:.1f}%) have similar pass rates. "
            f"Consider adding more challenging test cases."
        )
    if with_pass_rate - without_pass_rate > 0.2:
        observations.append(
            f"Skill provides significant value: +{(with_pass_rate - without_pass_rate)*100:.1f}% "
            f"improvement in pass rate."
        )
    return observations


def _check_resource_patterns(with_skill: dict, without_skill: dict) -> list:
    """Check time and token usage observations."""
    observations = []
    with_time = with_skill.get("time", {}).get("mean", 0)
    without_time = without_skill.get("time", {}).get("mean", 0)
    if with_time > 0 and without_time > 0:
        time_diff = with_time - without_time
        if abs(time_diff) > 10:
            direction = "slower" if time_diff > 0 else "faster"
            observations.append(f"Time tradeoff: with_skill is {abs(time_diff):.1f}s {direction} than without_skill.")

    with_tokens = with_skill.get("tokens", {}).get("mean", 0)
    without_tokens = without_skill.get("tokens", {}).get("mean", 0)
    if with_tokens > 0 and without_tokens > 0:
        token_diff = with_tokens - without_tokens
        if abs(token_diff) > 100:
            direction = "more" if token_diff > 0 else "fewer"
            observations.append(f"Token usage: with_skill uses {abs(int(token_diff))} {direction} tokens on average.")
    return observations


def _check_quality_patterns(workspace: Path, with_stddev: float) -> list:
    """Check variance, trigger failures, unverified claims, and eval feedback."""
    observations = []

    if with_stddev > 0.2:
        observations.append(
            f"High variance detected: with_skill pass rate has +/-{with_stddev*100:.1f}% "
            f"standard deviation. Results may be inconsistent."
        )

    trigger_failures = []
    for timing_file in workspace.glob("eval-*/with_skill/run-1/timing.json"):
        try:
            timing = json.loads(timing_file.read_text())
            if timing.get("skill_triggered") is False:
                trigger_failures.append(timing_file.parent.parent.parent.name)
        except (json.JSONDecodeError, OSError):
            pass
    if trigger_failures:
        observations.append(
            f"Skill was NOT triggered in {len(trigger_failures)} with_skill run(s): "
            f"{', '.join(trigger_failures)}. These results are not valid skill evaluations."
        )

    all_claims = []
    grading_files = list(workspace.glob("eval-*/with_skill/run-1/grading.json"))
    for gf in grading_files:
        try:
            all_claims.extend(json.loads(gf.read_text()).get("claims", []))
        except (json.JSONDecodeError, OSError):
            pass

    unverified = [c for c in all_claims if not c.get("verified", True)]
    if unverified:
        observations.append(f"Found {len(unverified)} unverified claim(s) in outputs - may need review.")

    eval_suggestions = []
    for gf in grading_files:
        try:
            feedback = json.loads(gf.read_text()).get("eval_feedback", {})
            eval_suggestions.extend(feedback.get("suggestions", []))
        except (json.JSONDecodeError, OSError):
            pass
    if eval_suggestions:
        for reason in list(set(s.get("reason", "") for s in eval_suggestions if s.get("reason")))[:3]:
            observations.append(f"Eval improvement: {reason}")

    return observations


def analyze_benchmark_patterns(workspace: Path, benchmark_data: dict) -> List[str]:
    """Perform analyst pass on benchmark results."""
    run_summary = benchmark_data.get("run_summary", {})
    with_skill = run_summary.get("with_skill", {})
    without_skill = run_summary.get("without_skill", {})

    with_pass_rate = with_skill.get("pass_rate", {}).get("mean", 0)
    without_pass_rate = without_skill.get("pass_rate", {}).get("mean", 0)
    with_stddev = with_skill.get("pass_rate", {}).get("stddev", 0)

    observations = []
    observations.extend(_check_pass_rate_patterns(with_pass_rate, without_pass_rate))
    observations.extend(_check_resource_patterns(with_skill, without_skill))
    observations.extend(_check_quality_patterns(workspace, with_stddev))
    return observations


def aggregate_benchmark_inline(workspace: Path, skill_name: str):
    """Inline aggregation of grading results into benchmark.json."""
    def _stats(values: list[float]) -> dict:
        if not values:
            return {"mean": 0, "stddev": 0, "min": 0, "max": 0, "count": 0}
        n = len(values)
        mean = sum(values) / n
        variance = sum((v - mean) ** 2 for v in values) / n if n > 1 else 0
        return {"mean": mean, "stddev": variance ** 0.5, "min": min(values), "max": max(values), "count": n}

    run_summary = {}
    for config in ("with_skill", "without_skill"):
        pass_rates: list[float] = []
        for eval_dir in sorted(workspace.glob("eval-*")):
            for run_dir in sorted((eval_dir / config).glob("run-*")):
                grading_file = run_dir / "grading.json"
                if grading_file.exists():
                    try:
                        score = json.loads(grading_file.read_text()).get("summary", {}).get("pass_rate", 0)
                        if isinstance(score, (int, float)):
                            pass_rates.append(float(score))
                    except (json.JSONDecodeError, OSError):
                        pass
        run_summary[config] = {"pass_rate": _stats(pass_rates)}

    with_mean = run_summary.get("with_skill", {}).get("pass_rate", {}).get("mean", 0)
    without_mean = run_summary.get("without_skill", {}).get("pass_rate", {}).get("mean", 0)
    delta_pass = with_mean - without_mean
    run_summary["delta"] = {"pass_rate": f"{delta_pass:+.2f}"}

    benchmark = {"skill_name": skill_name, "timestamp": datetime.now(timezone.utc).isoformat(), "run_summary": run_summary}
    (workspace / "benchmark.json").write_text(json.dumps(benchmark, ensure_ascii=False, indent=2))

    ws = run_summary.get("with_skill", {}).get("pass_rate", {})
    wos = run_summary.get("without_skill", {}).get("pass_rate", {})
    md_lines = [f"# Benchmark: {skill_name}", "",
                "| Config | Mean | StdDev | Min | Max | Runs |", "|--------|------|--------|-----|-----|------|",
                f"| with_skill | {ws.get('mean',0)*100:.1f}% | {ws.get('stddev',0)*100:.1f}% | {ws.get('min',0)*100:.1f}% | {ws.get('max',0)*100:.1f}% | {ws.get('count',0)} |",
                f"| without_skill | {wos.get('mean',0)*100:.1f}% | {wos.get('stddev',0)*100:.1f}% | {wos.get('min',0)*100:.1f}% | {wos.get('max',0)*100:.1f}% | {wos.get('count',0)} |",
                f"| delta | {delta_pass:+.2f} | | | | |"]
    (workspace / "benchmark.md").write_text("\n".join(md_lines) + "\n")


def _print_benchmark_summary(benchmark: dict):
    """Log benchmark summary and analyst observations."""
    summary = benchmark.get("run_summary", {})
    with_skill = summary.get("with_skill", {}).get("pass_rate", {})
    without_skill = summary.get("without_skill", {}).get("pass_rate", {})

    log.info("=== Benchmark Summary ===")
    with_mean = with_skill.get("mean", 0)
    without_mean = without_skill.get("mean", 0)
    log.info("  With Skill:    %.1f%% pass rate", with_mean*100)
    log.info("  Without Skill: %.1f%% pass rate", without_mean*100)
    log.info("  Delta:         %s", summary.get('delta', {}).get('pass_rate', '+0.00'))


def aggregate_and_report(workspace: Path, skill_name: str):
    """Aggregate results and generate benchmark report with analyst pass."""
    log.info("=" * 60 + "\n Step 6: Aggregating Results + Analyst Pass\n" + "=" * 60)

    log.info("Aggregating benchmark results...")
    try:
        aggregate_benchmark_inline(workspace, skill_name)
    except Exception as e:
        log.error("Aggregation failed: %s", e)

    benchmark_file = workspace / "benchmark.json"
    if not benchmark_file.exists():
        log.error("benchmark.json not generated")
        return None

    benchmark = json.loads(benchmark_file.read_text())
    _print_benchmark_summary(benchmark)

    log.info("=== Analyst Pass ===")
    observations = analyze_benchmark_patterns(workspace, benchmark)
    if observations:
        for obs in observations:
            log.info("  %s", obs)
    else:
        log.info("No significant patterns detected.")

    benchmark["analyst_observations"] = observations
    benchmark_file.write_text(json.dumps(benchmark, ensure_ascii=False, indent=2))
    log.info("[PASS] Benchmark saved to: %s", benchmark_file)

    benchmark_md = workspace / "benchmark.md"
    if benchmark_md.exists():
        log.info("Benchmark Report:")
        log.info(benchmark_md.read_text())

    log.info("Generating review HTML...")
    review_file = workspace / "review.html"
    generate_review_script = SKILL_EVAL_HELPER / "eval-viewer" / "generate_review.py"

    if generate_review_script.exists():
        run_command(
            ["python", str(generate_review_script), str(workspace),
             "--skill-name", skill_name, "--benchmark", str(benchmark_file),
             "--static", str(review_file)], timeout=60
        )
        if review_file.exists():
            log.info("[PASS] Review HTML: %s", review_file)
    else:
        log.warning("generate_review.py not found, skipping review HTML generation")

    return benchmark_file

# =============================================================================
# CI Output Generation
# =============================================================================

def _build_ci_test_results(benchmark: dict) -> tuple:
    """Build CI test results list from benchmark data.

    Returns (test_results, total_duration, passed_count, failed_count).
    """
    runs = benchmark.get("runs", [])
    test_results = []
    total_duration = 0.0
    passed_count = 0
    failed_count = 0

    for run in runs:
        eval_id = run.get("eval_id", 0)
        config = run.get("configuration", "unknown")
        result = run.get("result", {})
        passed = result.get("passed", 0)
        total = result.get("total", 1)
        duration = result.get("time_seconds", 0)
        total_duration += duration

        is_pass = passed == total and total > 0
        test_results.append({"name": f"eval-{eval_id} {config}",
                             "status": "pass" if is_pass else "fail",
                             "duration": int(duration), "warnings": 0})
        if is_pass:
            passed_count += 1
        else:
            failed_count += 1

    return test_results, total_duration, passed_count, failed_count


def generate_ci_output(workspace: Path, skill_name: str, output_path: Path = None, platform: str = "opencode") -> dict:
    """Generate CI-compatible JSON output from benchmark results."""
    benchmark_file = workspace / "benchmark.json"
    if not benchmark_file.exists():
        return {"status": "failed", "error": "benchmark.json not found", "passed": 0, "failed": 0}

    benchmark = json.loads(benchmark_file.read_text())
    test_results, total_duration, passed_count, failed_count = _build_ci_test_results(benchmark)

    run_summary = benchmark.get("run_summary", {})
    with_skill = run_summary.get("with_skill", {})
    without_skill = run_summary.get("without_skill", {})

    if with_skill and without_skill:
        with_mean = with_skill.get("pass_rate", {}).get("mean", 0)
        without_mean = without_skill.get("pass_rate", {}).get("mean", 0)
        status = "passed" if with_mean >= 0.8 else "failed"
    else:
        status = "passed" if failed_count == 0 else "failed"

    ci_output = {
        "status": status, "passed": passed_count, "failed": failed_count,
        "skipped": 0, "warnings": 0, "duration": int(total_duration),
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "platform": platform, "tests": test_results,
        "skill_metrics": {
            "with_skill_pass_rate": with_skill.get("pass_rate", {}).get("mean", 0),
            "without_skill_pass_rate": without_skill.get("pass_rate", {}).get("mean", 0),
            "delta": run_summary.get("delta", {}).get("pass_rate", "+0.00"),
        }
    }

    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(ci_output, ensure_ascii=False, indent=2))
        log.info("CI output saved to: %s", output_path)

    return ci_output


# =============================================================================
# Main
# =============================================================================

def _run_eval_pipeline(args, skill_path: Path, platform: str):
    """Execute the full eval pipeline (Steps 0-6)."""
    start_time = time.time()

    if not args.skip_score:
        score_skill(skill_path, platform)

    if not args.skip_trigger:
        eval_set_path = generate_trigger_test_cases(skill_path, use_llm=not args.no_llm, platform=platform)
        run_trigger_tests(skill_path, eval_set_path, args.runs, platform=platform)

    workspace = None
    if not args.skip_functional:
        evals_path = generate_functional_test_cases(skill_path, use_llm=not args.no_llm, platform=platform)
        workspace = run_functional_tests_parallel(skill_path, evals_path, args.workers, platform=platform)

        evals_data = json.loads(evals_path.read_text(encoding='utf-8'))
        grade_results_with_llm(workspace, evals_data, args.grader_workers, platform=platform)
        aggregate_and_report(workspace, skill_path.name)

    if args.ci_output and workspace:
        generate_ci_output(workspace, skill_path.name, Path(args.ci_output), platform=platform)

    duration = time.time() - start_time
    log.info("=" * 60 + "\n Test Complete\n" + "=" * 60)
    log.info("Total time: %.1fs", duration)
    log.info("Skill: %s", skill_path.name)
    log.info("Platform: %s", platform)

    if not args.skip_functional:
        log.info("Results: %s/", Path(tempfile.gettempdir()) / 'skill-eval-workspace' / skill_path.name / 'iteration-1')


def main():
    parser = argparse.ArgumentParser(description="Run skill evaluation tests (skill-creator workflow)")
    parser.add_argument("skill_path", help="Path to the skill directory")
    parser.add_argument("--platform", choices=["claude", "opencode"],
                        default=os.environ.get("PLATFORM", "opencode"),
                        help="Platform CLI to use (default: PLATFORM env var or 'opencode')")
    parser.add_argument("--no-llm", action="store_true", help="Don't use LLM to generate test cases")
    parser.add_argument("--runs", type=int, default=3, help="Runs per query for trigger tests")
    parser.add_argument("--workers", type=int, default=10, help="Max parallel subagents")
    parser.add_argument("--grader-workers", type=int, default=3, help="Max parallel LLM grading tasks")
    parser.add_argument("--skip-trigger", action="store_true", help="Skip trigger tests")
    parser.add_argument("--skip-functional", action="store_true", help="Skip functional tests")
    parser.add_argument("--skip-score", action="store_true", help="Skip quality scoring (Step 0)")
    parser.add_argument("--ci-output", type=str, help="Path to save CI-compatible JSON output")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    platform = args.platform
    skill_path = Path(args.skill_path).resolve()
    if not skill_path.exists():
        log.error("Skill path not found: %s", skill_path)
        sys.exit(1)

    log.info("=" * 60 + "\n Skill Evaluation: %s\n" + "=" * 60, skill_path.name)
    log.info("Path: %s", skill_path)
    log.info("Platform: %s", platform)
    log.info("Skill-eval-helper: %s", SKILL_EVAL_HELPER)
    log.info("Max workers: %d", args.workers)

    if not SKILL_EVAL_HELPER.exists():
        log.warning("skill-eval-helper not found at %s, some features may be limited", SKILL_EVAL_HELPER)

    if platform == "opencode":
        _inject_opencode_api_key()

    _run_eval_pipeline(args, skill_path, platform)


if __name__ == "__main__":
    main()
