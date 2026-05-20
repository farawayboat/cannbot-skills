#!/usr/bin/env python3
"""Run trigger evaluation for a skill description.

Tests whether a skill's description causes the AI CLI to trigger (read the skill)
for a set of queries. Outputs results as JSON.

Supports both claude and opencode platforms:
- claude: creates .claude/commands/ file, uses stream-json output
- opencode: skill auto-discovered via plugin, uses --format json output
"""

import argparse
import json
import os
import select
import subprocess
import sys
import time
import uuid
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Optional


# =============================================================================
# Inline parse_skill_md (avoids dependency on skill-eval-helper module path)
# =============================================================================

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
# Helpers
# =============================================================================

def find_project_root() -> Path:
    """Find the project root by walking up from cwd looking for .claude/ or .opencode/."""
    current = Path.cwd()
    for parent in [current, *current.parents]:
        if (parent / ".claude").is_dir() or (parent / ".opencode").is_dir():
            return parent
    return current


# =============================================================================
# Claude stream event detection
# =============================================================================

def _detect_claude_trigger(event: dict, clean_name: str,
                           pending_tool_name: Optional[str],
                           accumulated_json: str) -> tuple:
    """Process a single Claude stream event for trigger detection.

    Returns (triggered, should_stop, pending_tool_name, accumulated_json).
    triggered: definitive trigger result (True/False) or None if inconclusive.
    should_stop: True if the stream indicates evaluation is complete.
    """
    se = event.get("event", {})
    se_type = se.get("type", "")

    if se_type == "content_block_start":
        cb = se.get("content_block", {})
        if cb.get("type") == "tool_use":
            tool_name = cb.get("name", "")
            if tool_name in ("Skill", "Read"):
                return None, False, tool_name, ""
            return False, True, None, ""

    elif se_type == "content_block_delta" and pending_tool_name:
        delta = se.get("delta", {})
        if delta.get("type") == "input_json_delta":
            accumulated_json += delta.get("partial_json", "")
            if clean_name in accumulated_json:
                return True, True, pending_tool_name, accumulated_json

    elif se_type in ("content_block_stop", "message_stop"):
        if pending_tool_name:
            return clean_name in accumulated_json, True, None, ""
        if se_type == "message_stop":
            return False, True, None, ""

    return None, False, pending_tool_name, accumulated_json


def _detect_claude_fallback(message: dict, clean_name: str) -> Optional[bool]:
    """Check a full assistant message for skill triggering.

    Returns True/False if triggered/untriggered, or None if inconclusive.
    """
    for content_item in message.get("content", []):
        if content_item.get("type") != "tool_use":
            continue
        tool_name = content_item.get("name", "")
        tool_input = content_item.get("input", {})
        if tool_name == "Skill" and clean_name in tool_input.get("skill", ""):
            return True
        elif tool_name == "Read" and clean_name in tool_input.get("file_path", ""):
            return True
        return False
    return None


# =============================================================================
# OpenCode stream event detection
# =============================================================================

def _detect_opencode_trigger(event: dict, skill_name: str,
                             skill_path: str) -> tuple:
    """Process a single OpenCode JSON event for trigger detection.

    Returns (triggered, should_stop).
    triggered: True if skill was triggered, None if inconclusive.
    should_stop: True if the session has ended.
    """
    event_type = event.get("type")

    if event_type == "tool_use":
        part = event.get("part", {})
        raw_tool = part.get("tool", "")
        state = part.get("state", {})
        tool_input = state.get("input", {})

        if raw_tool == "read" and skill_path:
            file_path = tool_input.get("filePath", "")
            if "SKILL.md" in file_path and skill_path in file_path:
                return True, False

        if raw_tool == "skill":
            if skill_name in str(tool_input):
                return True, False

    elif event_type == "step_finish":
        part = event.get("part", {})
        reason = part.get("reason", "")
        if reason == "stop":
            return None, True

    return None, False


# =============================================================================
# Single query evaluation — Claude
# =============================================================================

def _stream_claude_query(process, timeout: int, start_time: float,
                         clean_name: str) -> bool:
    """Stream Claude process output and detect skill triggering.

    Returns True if the skill was triggered, False otherwise.
    """
    triggered = False
    buffer = ""
    pending_tool_name = None
    accumulated_json = ""

    try:
        while time.time() - start_time < timeout:
            if process.poll() is not None:
                remaining = process.stdout.read()
                if remaining:
                    buffer += remaining.decode("utf-8", errors="replace")
                break

            ready, _, _ = select.select([process.stdout], [], [], 1.0)
            if not ready:
                continue

            chunk = os.read(process.stdout.fileno(), 8192)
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
                except json.JSONDecodeError:
                    continue

                if event.get("type") == "stream_event":
                    trig, stop, pending_tool_name, accumulated_json = _detect_claude_trigger(
                        event, clean_name, pending_tool_name, accumulated_json)
                    if trig is True:
                        return True
                    if trig is False:
                        return False
                    if stop:
                        return triggered

                elif event.get("type") == "assistant":
                    result = _detect_claude_fallback(event.get("message", {}), clean_name)
                    if result is not None:
                        return result

                elif event.get("type") == "result":
                    return triggered
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()

    return triggered


def run_single_query_claude(
    query: str,
    skill_name: str,
    skill_description: str,
    timeout: int,
    project_root: str,
    model: Optional[str] = None,
) -> bool:
    """Run a single query on claude and return whether the skill was triggered."""
    unique_id = uuid.uuid4().hex[:8]
    clean_name = f"{skill_name}-skill-{unique_id}"
    project_commands_dir = Path(project_root) / ".claude" / "commands"
    command_file = project_commands_dir / f"{clean_name}.md"

    try:
        project_commands_dir.mkdir(parents=True, exist_ok=True)
        indented_desc = "\n  ".join(skill_description.split("\n"))
        command_content = (
            f"---\ndescription: |\n  {indented_desc}\n---\n\n"
            f"# {skill_name}\n\nThis skill handles: {skill_description}\n"
        )
        command_file.write_text(command_content)

        cmd = ["claude", "-p", query, "--output-format", "stream-json",
               "--verbose", "--include-partial-messages"]
        if model:
            cmd.extend(["--model", model])

        env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, cwd=project_root, env=env)

        start_time = time.time()
        return _stream_claude_query(process, timeout, start_time, clean_name)
    finally:
        if command_file.exists():
            command_file.unlink()


# =============================================================================
# Single query evaluation — OpenCode
# =============================================================================

def _stream_opencode_query(process, timeout: int, start_time: float,
                           skill_name: str, skill_path: str) -> bool:
    """Stream OpenCode process output and detect skill triggering.

    Returns True if the skill was triggered, False otherwise.
    """
    triggered = False
    buffer = ""

    try:
        while time.time() - start_time < timeout:
            if process.poll() is not None:
                remaining = process.stdout.read()
                if remaining:
                    buffer += remaining.decode("utf-8", errors="replace")
                break

            ready, _, _ = select.select([process.stdout], [], [], 1.0)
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
                except json.JSONDecodeError:
                    continue

                trig, stop = _detect_opencode_trigger(event, skill_name, skill_path)
                if trig is True:
                    return True
                if stop:
                    return triggered

    finally:
        if process.poll() is None:
            process.kill()
            process.wait()

    return triggered


def run_single_query_opencode(
    query: str,
    skill_name: str,
    skill_path: str,
    timeout: int,
    project_root: str,
    model: Optional[str] = None,
) -> bool:
    """Run a single query on opencode and return whether the skill was triggered."""
    cmd = ["opencode", "run", "--format", "json", "--dir", project_root, query]
    if model:
        cmd.extend(["--model", model])

    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    process = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, cwd=project_root, env=env)

    start_time = time.time()
    return _stream_opencode_query(process, timeout, start_time, skill_name, skill_path)


def run_single_query(
    query: str,
    skill_name: str,
    skill_description: str,
    timeout: int,
    project_root: str,
    platform: str = "opencode",
    skill_path: Optional[str] = None,
    model: Optional[str] = None,
) -> bool:
    """Run a single query and return whether the skill was triggered."""
    if platform == "claude":
        return run_single_query_claude(
            query, skill_name, skill_description, timeout, project_root, model
        )
    else:
        return run_single_query_opencode(
            query, skill_name, skill_path or "", timeout, project_root, model
        )


# =============================================================================
# Trigger result aggregation
# =============================================================================

def _aggregate_trigger_results(query_triggers: dict, query_items: dict,
                               trigger_threshold: float) -> list:
    """Compute pass/fail for each query from raw trigger results."""
    results = []
    for query, triggers in query_triggers.items():
        item = query_items[query]
        trigger_rate = sum(triggers) / len(triggers)
        should_trigger = item["should_trigger"]
        did_pass = (trigger_rate >= trigger_threshold) if should_trigger else (trigger_rate < trigger_threshold)
        results.append({
            "query": query,
            "should_trigger": should_trigger,
            "trigger_rate": trigger_rate,
            "triggers": sum(triggers),
            "runs": len(triggers),
            "pass": did_pass,
        })
    return results


# =============================================================================
# Full eval run
# =============================================================================

def run_eval(
    eval_set: list[dict],
    skill_name: str,
    description: str,
    num_workers: int,
    timeout: int,
    project_root: Path,
    runs_per_query: int = 1,
    trigger_threshold: float = 0.5,
    platform: str = "opencode",
    skill_path: Optional[str] = None,
    model: Optional[str] = None,
) -> dict:
    """Run the full eval set and return results."""
    with ProcessPoolExecutor(max_workers=num_workers) as executor:
        future_to_info = {}
        for item in eval_set:
            for run_idx in range(runs_per_query):
                future = executor.submit(
                    run_single_query, item["query"], skill_name, description,
                    timeout, str(project_root), platform, skill_path, model,
                )
                future_to_info[future] = (item, run_idx)

        query_triggers: dict[str, list[bool]] = {}
        query_items: dict[str, dict] = {}
        for future in as_completed(future_to_info):
            item, _ = future_to_info[future]
            query = item["query"]
            query_items[query] = item
            if query not in query_triggers:
                query_triggers[query] = []
            try:
                query_triggers[query].append(future.result())
            except Exception as e:
                print(f"Warning: query failed: {e}", file=sys.stderr)
                query_triggers[query].append(False)

    results = _aggregate_trigger_results(query_triggers, query_items, trigger_threshold)
    passed = sum(1 for r in results if r["pass"])
    total = len(results)

    return {
        "skill_name": skill_name,
        "description": description,
        "platform": platform,
        "results": results,
        "summary": {"total": total, "passed": passed, "failed": total - passed},
    }


# =============================================================================
# Main
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Run trigger evaluation for a skill description")
    parser.add_argument("--eval-set", required=True, help="Path to eval set JSON file")
    parser.add_argument("--skill-path", required=True, help="Path to skill directory")
    parser.add_argument("--platform", choices=["claude", "opencode"],
                        default=os.environ.get("PLATFORM", "opencode"),
                        help="Platform CLI to use (default: PLATFORM env var or 'opencode')")
    parser.add_argument("--description", default=None, help="Override description to test")
    parser.add_argument("--num-workers", type=int, default=10, help="Number of parallel workers")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout per query in seconds")
    parser.add_argument("--runs-per-query", type=int, default=3, help="Number of runs per query")
    parser.add_argument("--trigger-threshold", type=float, default=0.5, help="Trigger rate threshold")
    parser.add_argument("--model", default=None, help="Model to use (default: platform's configured model)")
    parser.add_argument("--verbose", action="store_true", help="Print progress to stderr")
    args = parser.parse_args()

    eval_set = json.loads(Path(args.eval_set).read_text())
    skill_path = Path(args.skill_path)

    if not (skill_path / "SKILL.md").exists():
        print(f"Error: No SKILL.md found at {skill_path}", file=sys.stderr)
        sys.exit(1)

    name, original_description, content = parse_skill_md(skill_path)
    description = args.description or original_description
    project_root = find_project_root()

    if args.verbose:
        print(f"Platform: {args.platform}", file=sys.stderr)
        print(f"Evaluating: {description}", file=sys.stderr)

    output = run_eval(
        eval_set=eval_set,
        skill_name=name,
        description=description,
        num_workers=args.num_workers,
        timeout=args.timeout,
        project_root=project_root,
        runs_per_query=args.runs_per_query,
        trigger_threshold=args.trigger_threshold,
        platform=args.platform,
        skill_path=str(skill_path),
        model=args.model,
    )

    if args.verbose:
        summary = output["summary"]
        print(f"Results: {summary['passed']}/{summary['total']} passed", file=sys.stderr)
        for r in output["results"]:
            status = "PASS" if r["pass"] else "FAIL"
            rate_str = f"{r['triggers']}/{r['runs']}"
            print(f"  [{status}] rate={rate_str} expected={r['should_trigger']}: {r['query'][:70]}", file=sys.stderr)

    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
