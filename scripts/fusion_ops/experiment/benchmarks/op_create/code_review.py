"""AI code review for generated op_create operators."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

from scripts.fusion_ops.config import cfg


PROJECT_ROOT = cfg.project_root
OUTPUT_DIR = cfg.output_dir
LOGS_DIR = PROJECT_ROOT / "logs" / "code_review"

WORKSPACE = cfg.workspace_root
REPOS = {
    "ops-math": WORKSPACE / "ops-math",
    "ops-nn": WORKSPACE / "ops-nn",
    "ops-cv": WORKSPACE / "ops-cv",
    "ops-transformer": WORKSPACE / "ops-transformer",
}

REVIEW_MODEL = "claude-opus-4-6"
REVIEW_TIMEOUT = 600
SCORE_THRESHOLD = 60

_IGNORE_DIRS = {"build_out", "log_ca", "log_sim", "__pycache__", ".git"}
_IGNORE_SUFFIXES = {".dump", ".pyc", ".o", ".bin", ".dat", ".log"}
_SOURCE_SUFFIXES = {".cpp", ".h", ".cc", ".hpp"}

MAX_LINES_PER_FILE = 300


def review_operator(
    op,
    original_dir: Path,
    generated_dir: Path,
    *,
    target_soc: str = "ascend950",
    log_dir: Path | None = None,
) -> dict:
    """Review generated operator code against the original reference."""

    if not original_dir.is_dir():
        return {
            "status": "FAILED",
            "score": 0,
            "issues": [f"Original dir not found: {original_dir}"],
            "summary": "Missing original code",
        }

    if not generated_dir.is_dir():
        return {
            "status": "FAILED",
            "score": 0,
            "issues": [f"Generated dir not found: {generated_dir}"],
            "summary": "Missing generated code",
        }

    original_files = _read_source_files(original_dir)
    generated_files = _read_source_files(generated_dir)
    if not original_files:
        return {
            "status": "FAILED",
            "score": 0,
            "issues": ["No source files found in original dir"],
            "summary": "Empty original code",
        }

    if not generated_files:
        return {
            "status": "FAILED",
            "score": 0,
            "issues": ["No source files found in generated dir"],
            "summary": "Empty generated code",
        }

    prompt = _build_review_prompt(
        op.op_name,
        original_files,
        generated_files,
        target_soc=target_soc,
        kernel_mode=getattr(op, "kernel_mode", None),
    )

    resolved_log_dir = log_dir or LOGS_DIR
    resolved_log_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = resolved_log_dir / f"review_{op.op_name}_{timestamp}.log"

    print(f"  [{op.op_name}] Running AI code review...")
    result = _invoke_claude(prompt, log_path)
    if not result["success"]:
        return {
            "status": "FAILED",
            "score": 0,
            "issues": [f"AI review failed: {result['output'][:200]}"],
            "summary": "Review invocation failed",
        }

    review = _extract_json(result["output"])
    if review is None:
        return {
            "status": "FAILED",
            "score": 0,
            "issues": ["Failed to parse AI review output"],
            "summary": "Review output parse error",
        }

    score = review.get("score", 0)
    review["status"] = "OK" if score >= SCORE_THRESHOLD else "FAILED"
    print(f"  [{op.op_name}] Review: score={score}, status={review['status']}")
    return review


def review_all_operators(
    ops,
    gen_results: dict,
    *,
    target_soc: str = "ascend950",
    log_dir: Path | None = None,
) -> dict[str, dict]:
    """Review all operators that generated successfully."""

    reviews: dict[str, dict] = {}
    for op in ops:
        gen_result = gen_results.get(op.op_name, {})
        if gen_result.get("status") != "OK":
            continue

        original_dir = OUTPUT_DIR / op.op_name / "original"
        generated_dir = REPOS.get(op.repo, WORKSPACE / op.repo) / op.category / op.op_name
        reviews[op.op_name] = review_operator(
            op,
            original_dir,
            generated_dir,
            target_soc=target_soc,
            log_dir=log_dir,
        )
    return reviews


def _list_source_files(root: Path) -> list[Path]:
    result = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in _IGNORE_DIRS for part in rel_parts):
            continue
        if path.suffix in _IGNORE_SUFFIXES:
            continue
        if path.suffix in _SOURCE_SUFFIXES:
            result.append(path)
    return sorted(result)


def _read_source_files(root: Path) -> dict[str, str]:
    files = {}
    for path in _list_source_files(root):
        rel = str(path.relative_to(root))
        try:
            lines = path.read_text(errors="replace").splitlines()
            if len(lines) > MAX_LINES_PER_FILE:
                lines = lines[:MAX_LINES_PER_FILE]
                lines.append(f"// ... truncated ({len(lines)} lines shown)")
            files[rel] = "\n".join(lines)
        except Exception:
            files[rel] = "// [read error]"
    return files


def _build_review_prompt(
    op_name: str,
    original: dict[str, str],
    generated: dict[str, str],
    *,
    target_soc: str = "ascend950",
    kernel_mode: str | None = None,
) -> str:
    orig_block = "\n\n".join(f"=== {name} ===\n{content}" for name, content in sorted(original.items()))
    gen_block = "\n\n".join(f"=== {name} ===\n{content}" for name, content in sorted(generated.items()))

    context_lines = [f"- Target SoC: **{target_soc}** (only this platform is required)"]
    if kernel_mode:
        context_lines.append(f"- Kernel mode: **{kernel_mode}**")

    return f"""You are an expert AscendC operator code reviewer.

Compare the GENERATED operator code against the ORIGINAL reference implementation for operator "{op_name}".

## Experiment Context

{chr(10).join(context_lines)}

IMPORTANT: The original code may support multiple platforms (e.g. both ascend950 and ascend910b). The generated code is ONLY required to support the target SoC listed above. Do NOT penalize for missing support of other platforms.

## ORIGINAL CODE (reference)

{orig_block}

## GENERATED CODE (AI-produced)

{gen_block}

## Evaluation Dimensions

Score the generated code on these dimensions (each 0-20, total 0-100):

1. **Structure Completeness** (0-20): Are all necessary files for the TARGET PLATFORM present? Does the code have the correct structure for the target kernel mode?
2. **API Usage** (0-20): Are AscendC APIs used correctly for the target platform? (DataCopy, pipe barriers, tensor operations, etc.)
3. **Computation Logic** (0-20): Is the core computation logic correct and equivalent to the original?
4. **Tiling Strategy** (0-20): Is the tiling/blocking strategy reasonable? Are tiling parameters handled correctly?
5. **Code Quality** (0-20): Is the code clean, well-structured, and free of obvious bugs?

## Output Format

Return ONLY a JSON object (no markdown fences, no explanation outside JSON):

{{"score": <0-100>, "dimensions": {{"structure": <0-20>, "api_usage": <0-20>, "computation": <0-20>, "tiling": <0-20>, "quality": <0-20>}}, "issues": ["issue 1", "issue 2", ...], "summary": "one-paragraph summary of review findings"}}
"""


def _invoke_claude(prompt: str, log_path: Path) -> dict:
    env = os.environ.copy()
    env.pop("CLAUDECODE", None)
    env.pop("CLAUDE_CODE_SESSION", None)

    cmd = ["claude", "-p", "-", "--model", REVIEW_MODEL]

    start = time.time()
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            cwd=str(PROJECT_ROOT),
        )
        proc.stdin.write(prompt.encode("utf-8"))
        proc.stdin.close()

        with open(log_path, "w", encoding="utf-8") as log_f:
            log_f.write(f"# code_review / {datetime.now().isoformat()}\n\n")
            output_chunks = []
            while True:
                if time.time() - start > REVIEW_TIMEOUT:
                    proc.kill()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.terminate()
                    return {"success": False, "output": "TIMEOUT", "duration": time.time() - start}
                chunk = proc.stdout.read(4096)
                if not chunk:
                    break
                text = chunk.decode("utf-8", errors="replace")
                output_chunks.append(text)
                log_f.write(text)
                log_f.flush()

            if proc.poll() is None:
                try:
                    rem, _ = proc.communicate(timeout=30)
                    if rem:
                        text = rem.decode("utf-8", errors="replace")
                        output_chunks.append(text)
                        log_f.write(text)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

            exit_code = proc.returncode or 0
            duration = time.time() - start
            log_f.write(f"\n\n# Exit: {exit_code}  Duration: {duration:.1f}s\n")

        return {
            "success": exit_code == 0,
            "output": "".join(output_chunks),
            "duration": round(duration, 1),
        }
    except FileNotFoundError:
        return {"success": False, "output": "'claude' not found", "duration": 0}
    except Exception as exc:
        return {"success": False, "output": f"EXCEPTION: {exc}", "duration": 0}


def _extract_json(text: str) -> dict | None:
    fence_match = re.search(r"```(?:json)?\s*\n(\{.*?\})\s*\n```", text, re.DOTALL)
    if fence_match:
        try:
            return json.loads(fence_match.group(1))
        except json.JSONDecodeError:
            pass

    brace_match = re.search(r"\{[^{}]*\"score\"[^{}]*\}", text, re.DOTALL)
    if brace_match:
        try:
            return json.loads(brace_match.group(0))
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    if start >= 0:
        depth = 0
        for index in range(start, len(text)):
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : index + 1])
                    except json.JSONDecodeError:
                        break
    return None
