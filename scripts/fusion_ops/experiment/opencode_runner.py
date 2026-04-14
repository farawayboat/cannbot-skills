"""Single-session runner for opencode (GLM/Kimi) and claude backends.

Instead of the multi-stage pipeline (spec → design → implement → compile),
this runner sends a single prompt to a CLI session that runs the full
interactive workflow defined in agent.md (opencode) or CLAUDE.md (claude).

Usage (programmatic):
    from scripts.fusion_ops.experiment.opencode_runner import run_opencode_session
    result = run_opencode_session("rsqrt", config=config, repo="ops-math", category="math")
"""

from __future__ import annotations

import json
import os
import select
import subprocess
import time
from datetime import datetime
from pathlib import Path

from scripts.fusion_ops.generate.pipeline import (
    AGENT_DIR,
    IDLE_EXIT,
    OPENCODE_AGENT,
    OPENCODE_BIN,
    OPENCODE_FORMAT,
    OPENCODE_MODELS,
    PipelineConfig,
    PipelineResult,
    StepResult,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

OUTPUT_DIR = AGENT_DIR / "output"
LOGS_DIR = AGENT_DIR / "logs" / "session"

# Session runner needs Agent tool for sub-agent dispatch (unlike pipeline.py's per-stage calls)
SESSION_ALLOWED_TOOLS = "Read,Write,Edit,Bash,Glob,Grep,Agent"

SESSION_TIMEOUT = 5400   # 90 minutes for full workflow
SESSION_MAX_TURNS = 200  # claude --max-turns (full workflow needs more)
MAX_CONTINUATIONS = 3    # max continuation rounds after initial session


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

def _build_prompt(
    op_name: str, config: PipelineConfig, repo: str, category: str,
) -> str:
    """Build a minimal prompt with operator description and key parameters."""
    platform_dir = (
        "docs/knowledge/950" if "950" in config.target_soc
        else "docs/knowledge/910b"
    )

    parts = [
        "全自动模式，使用默认值，不需要用户确认。"
        "遇到不确定项选最保守方案，不要向用户提问。",
        "",
        f"帮我实现 {op_name} 算子。",
        "开发模式：Kernel 直调模式。",
        f"必须严格按 D1→D2→D3→D4→D5→D6→D7→D8 顺序执行，不可跳步。",
        f"D1 先生成 output/{op_name}/spec.json，D2 生成 output/{op_name}/design.md，然后再写代码。",
        f"目标平台：{config.target_soc}",
        f"目标仓库：{_cfg.repos.get(repo, WORKSPACE / repo)}/{category}/{op_name}",
        f"CANN 环境：{config.cann_path}",
    ]

    if config.kernel_mode:
        parts.append(f"编程范式：{config.kernel_mode}")
    if config.description:
        parts.append(f"功能描述：{config.description}")
    if config.skip_compile:
        parts.append("流程中的编译验证步骤（build.sh）必须正常执行，但跳过精度测试和冒烟测试步骤。")
    if config.hide_original:
        parts.append("不要读取目标目录中的现有代码作为参考。")

    return "\n".join(p for p in parts)


# ---------------------------------------------------------------------------
# Log helper
# ---------------------------------------------------------------------------

def _make_log_path(op_name: str) -> Path:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return LOGS_DIR / f"{op_name}_session_{ts}.log"


# ---------------------------------------------------------------------------
# Provider API key helper
# ---------------------------------------------------------------------------

# Map of opencode model prefix → (env var name, auth.json key)
_PROVIDER_KEY_MAP = {
    "siliconflow/": ("SILICONFLOW_API_KEY", "siliconflow"),
    "zai-coding-plan/": ("ZHIPU_API_KEY", "zai-coding-plan"),
    "kimi-for-coding/": ("MOONSHOT_API_KEY", "kimi-for-coding"),
}

_AUTH_JSON = Path.home() / ".local" / "share" / "opencode" / "auth.json"


def _ensure_provider_keys(env: dict, model: str) -> None:
    """Load API key from auth.json into env if not already set."""
    for prefix, (env_var, auth_key) in _PROVIDER_KEY_MAP.items():
        if model.startswith(prefix) and not env.get(env_var):
            try:
                with open(_AUTH_JSON) as f:
                    auth = json.load(f)
                key = auth.get(auth_key, {}).get("key", "")
                if key:
                    env[env_var] = key
            except (FileNotFoundError, json.JSONDecodeError, KeyError):
                pass
            break


# ---------------------------------------------------------------------------
# CLI invocation
# ---------------------------------------------------------------------------

def _run_session(
    prompt: str, op_name: str, config: PipelineConfig,
    model_override: str | None = None,
) -> dict:
    """Run a single CLI session (opencode or claude) with the full prompt."""
    backend = config.backend
    log_path = _make_log_path(op_name)
    timeout = SESSION_TIMEOUT

    if backend in OPENCODE_MODELS:
        # opencode (GLM / Kimi / MiniMax via SiliconFlow)
        model = model_override or OPENCODE_MODELS[backend]
        cmd = [
            OPENCODE_BIN, "run", prompt,
            "--model", model,
            "--agent", OPENCODE_AGENT,
            "--format", OPENCODE_FORMAT,
        ]
        env = os.environ.copy()
        # Ensure provider API keys are set from auth.json if not in env
        _ensure_provider_keys(env, model)
        cwd = str(AGENT_DIR)  # reads agent.md
    else:
        # claude
        model = model_override or "claude-opus-4-6"
        env = os.environ.copy()
        env.pop("CLAUDECODE", None)
        env.pop("CLAUDE_CODE_SESSION", None)
        cmd = [
            "claude", "-p", prompt,
            "--allowedTools", SESSION_ALLOWED_TOOLS,
            "--max-turns", str(SESSION_MAX_TURNS),
            "--model", model,
            "--output-format", "stream-json",
            "--verbose",
        ]
        cwd = str(AGENT_DIR)  # reads CLAUDE.md

    # stream-json mode makes claude output streamable via select (like opencode)
    use_select = True

    start = time.time()
    timed_out = False
    output_chunks: list[str] = []

    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, cwd=cwd,
        )
        with open(log_path, "w") as log_f:
            log_f.write(
                f"# {op_name} / session ({backend})\n"
                f"# Model: {model_override or model}\n"
                f"# Started: {datetime.now().isoformat()}\n"
                f"# Timeout: {timeout}s\n\n"
            )

            if use_select:
                # opencode: select-based read with idle detection
                stdout_fd = proc.stdout.fileno()
                idle_since: float | None = None

                while True:
                    elapsed = time.time() - start
                    if elapsed > timeout:
                        timed_out = True
                        proc.kill()
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            proc.terminate()
                        break

                    ready, _, _ = select.select([stdout_fd], [], [], 5.0)
                    if ready:
                        try:
                            chunk = os.read(stdout_fd, 4096)
                            if not chunk:
                                break
                            text = chunk.decode("utf-8", errors="replace")
                            output_chunks.append(text)
                            log_f.write(text)
                            log_f.flush()
                            idle_since = None
                        except Exception:
                            break
                    else:
                        if proc.poll() is not None:
                            break
                        if idle_since is None:
                            idle_since = time.time()
                        elif time.time() - idle_since > IDLE_EXIT:
                            log_f.write(
                                f"\n# Killing idle process after {IDLE_EXIT}s\n"
                            )
                            proc.kill()
                            try:
                                proc.wait(timeout=10)
                            except subprocess.TimeoutExpired:
                                proc.terminate()
                            break
            else:
                # claude: blocking read (stdout not select-compatible)
                while True:
                    if time.time() - start > timeout:
                        timed_out = True
                        proc.kill()
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            proc.terminate()
                        break
                    try:
                        chunk = proc.stdout.read(4096)
                        if not chunk:
                            break
                        text = chunk.decode("utf-8", errors="replace")
                        output_chunks.append(text)
                        log_f.write(text)
                        log_f.flush()
                    except Exception:
                        break

            # Drain remaining output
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
            log_f.write(
                f"\n\n# Exit: {exit_code}  Duration: {duration:.1f}s  "
                f"Timeout: {timed_out}\n"
            )

    except FileNotFoundError:
        bin_name = OPENCODE_BIN if backend in OPENCODE_MODELS else "claude"
        return {
            "success": False,
            "output": f"'{bin_name}' not found",
            "log_file": str(log_path),
            "timed_out": False,
            "duration": round(time.time() - start, 1),
        }
    except Exception as e:
        return {
            "success": False,
            "output": f"EXCEPTION: {e}",
            "log_file": str(log_path),
            "timed_out": False,
            "duration": round(time.time() - start, 1),
        }

    full = "".join(output_chunks)
    return {
        "success": exit_code == 0 and not timed_out,
        "output": full,
        "log_file": str(log_path),
        "timed_out": timed_out,
        "duration": round(duration, 1),
    }


# ---------------------------------------------------------------------------
# Result assessment
# ---------------------------------------------------------------------------

from scripts.fusion_ops.config import cfg as _cfg
WORKSPACE = _cfg.workspace_root


def _has_impl_files(root: Path, exclude_dirs: set[str] | None = None) -> bool:
    """Check if directory has at least 1 implementation file > 100 bytes.

    Looks for .cpp, .h (full operator mode) and .asc (direct invoke mode).
    """
    if not root.is_dir():
        return False
    if exclude_dirs is None:
        exclude_dirs = set()
    skeleton_suffixes = ("_def.cpp", "_infershape.cpp")
    for ext in ("*.cpp", "*.h", "*.asc"):
        for f in root.rglob(ext):
            if exclude_dirs:
                rel_parts = f.relative_to(root).parts
                if rel_parts and rel_parts[0] in exclude_dirs:
                    continue
            if not any(f.name.endswith(s) for s in skeleton_suffixes):
                if f.stat().st_size > 100:
                    return True
    return False


def _assess_result(op_name: str, repo: str = "", category: str = "") -> tuple[str, str | None]:
    """Scan output artifacts to determine success/failure.

    Checks both output/<op_name>/ and the target repo directory,
    since the session runner may write code to either location.

    Returns (status, failed_stage):
        ("OK", None) if all artifacts present
        ("FAILED", stage) if any stage artifact missing
    """
    op_output = OUTPUT_DIR / op_name

    # Note: spec.json and design.md are checked by gates during evaluation.
    # Here we only need code to exist — missing spec/design will cause
    # gate failures and lower scores, but should not block evaluation.

    # Check implementation in output dir (excluding snapshots)
    _exclude_dirs = {"original", "generated"}
    has_impl = _has_impl_files(op_output, _exclude_dirs)

    # Also check the target repo directory
    if not has_impl and repo and category:
        from scripts.fusion_ops.config import cfg as _cfg
        repo_dir = _cfg.repos.get(repo, WORKSPACE / repo) / category / op_name
        has_impl = _has_impl_files(repo_dir)

    if not has_impl:
        return "FAILED", "implement"

    return "OK", None


# ---------------------------------------------------------------------------
# Milestone check (for continuation logic)
# ---------------------------------------------------------------------------


def _check_milestones(op_name: str, config: PipelineConfig,
                      repo: str, category: str) -> dict:
    """Check which milestones are complete. Returns dict of milestone -> bool.

    Milestones checked (in order):
    - spec: output/{op}/spec.json exists
    - design: output/{op}/design.md exists
    - code: implementation files exist in target repo or output dir
    - compile: kernel .o in repo build output (full mode) OR
               binary at output/{op}/build/{op} (direct invoke mode)
    """
    op_output = OUTPUT_DIR / op_name
    repo_dir = WORKSPACE / repo / category / op_name if repo and category else None

    milestones = {
        "spec": (op_output / "spec.json").is_file(),
        "design": (op_output / "design.md").is_file(),
        "code": False,
        "compile": False,
    }

    # Check code
    _exclude = {"original", "generated"}
    milestones["code"] = _has_impl_files(op_output, _exclude) or (
        repo_dir is not None and _has_impl_files(repo_dir)
    )

    # Check compile — detect direct-invoke vs full mode
    # Direct invoke: binary at output/{op_name}/build/{op_name}
    direct_binary = op_output / "build" / op_name
    if direct_binary.is_file():
        milestones["compile"] = True
    elif milestones["code"] and repo_dir is not None:
        # Full mode: look for kernel .o in target repo build output
        for search_dir in [
            repo_dir / "build_out",
            repo_dir.parent.parent.parent / "build_out",  # ops-nn/build_out/
        ]:
            if search_dir.exists() and list(search_dir.rglob("*.o")):
                milestones["compile"] = True
                break

    return milestones


def _build_continuation_prompt(
    op_name: str, config: PipelineConfig, repo: str, category: str,
    milestones: dict, attempt: int,
) -> str:
    """Build a prompt for a continuation session.

    Tells the new session what's already done and what to continue from.
    The session will read existing artifacts from output/{op}/ and resume.
    """
    platform_dir = (
        "docs/knowledge/950" if "950" in config.target_soc
        else "docs/knowledge/910b"
    )

    # Determine what's done and what's next
    done_parts = []
    if milestones.get("spec"):
        done_parts.append("spec.json 已生成")
    if milestones.get("design"):
        done_parts.append("design.md 已生成")
    if milestones.get("code"):
        done_parts.append("代码已写入目标仓库")

    if not milestones.get("code"):
        next_step = "从代码生成阶段继续"
    elif not milestones.get("compile"):
        next_step = "代码已生成但编译未通过，请检查编译错误并修复，然后完成编译验证"
    else:
        next_step = "编译已通过，继续后续验证步骤"

    parts = [
        "全自动模式，使用默认值，不需要用户确认。"
        "遇到不确定项选最保守方案，不要向用户提问。",
        "",
        f"继续完成 {op_name} 算子的开发。这是第 {attempt + 1} 次续发。",
        "",
        f"当前进度：{', '.join(done_parts) if done_parts else '无产物'}。",
        f"下一步：{next_step}。",
        "",
        f"已有产物在 output/{op_name}/ 目录下，请先读取已有的 spec.json 和 design.md，"
        f"不要重新生成已有的产物。",
        "",
        f"目标平台：{config.target_soc}",
        f"目标仓库：{_cfg.repos.get(repo, WORKSPACE / repo)}/{category}/{op_name}",
        f"CANN 环境：{config.cann_path}",
        f"PLATFORM_DIR：{platform_dir}",
    ]

    if config.kernel_mode:
        parts.append(f"编程范式：{config.kernel_mode}")
    if config.skip_compile:
        parts.append("跳过精度测试和冒烟测试步骤。")

    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def run_opencode_session(
    op_name: str,
    config: PipelineConfig,
    repo: str,
    category: str,
    model: str | None = None,
) -> PipelineResult:
    """Run CLI session(s) to generate an operator end-to-end.

    After the initial session, checks milestones (spec/design/code/compile).
    If incomplete, starts a new independent session with a continuation prompt
    that tells it what's already done and what to continue from.
    Repeats up to MAX_CONTINUATIONS times.

    Works with both claude and opencode backends — each continuation is
    a fresh session (no --continue), so no conflict with parallel sessions.

    Args:
        op_name: Operator name (e.g. "rsqrt")
        config: Pipeline configuration
        repo: Target repo (e.g. "ops-math")
        category: Category within repo (e.g. "math")
        model: Optional model override

    Returns:
        PipelineResult with status, steps, and duration
    """
    # Clean stale output so the session starts fresh
    import shutil
    op_output = OUTPUT_DIR / op_name
    stale_artifacts = ["spec.json", "design.md", "spec_review.json",
                       "spec_fix_report.json", "validation_report.md",
                       "context_cache.json"]
    for name in stale_artifacts:
        p = op_output / name
        if p.exists():
            p.unlink()
    op_output.mkdir(parents=True, exist_ok=True)

    # --- Initial session ---
    prompt = _build_prompt(op_name, config, repo, category)

    overall_start = time.time()
    steps: list[StepResult] = []

    result = _run_session(prompt, op_name, config, model_override=model)
    steps.append(StepResult(
        stage="session",
        success=result["success"],
        errors=[] if result["success"] else [result.get("output", "")[:500]],
        duration=result["duration"],
        log_file=result.get("log_file", ""),
    ))

    if result["timed_out"]:
        return PipelineResult(
            op_name=op_name, status="TIMEOUT", failed_stage="session",
            steps=steps, duration=round(time.time() - overall_start, 1),
        )

    # --- Continuation loop ---
    for attempt in range(MAX_CONTINUATIONS):
        milestones = _check_milestones(op_name, config, repo, category)
        all_done = all(milestones.values())

        # Log milestone status
        ms_str = ", ".join(f"{k}={'OK' if v else 'MISS'}" for k, v in milestones.items())
        print(f"  [{op_name}] Milestones after round {attempt}: {ms_str}")

        if all_done:
            print(f"  [{op_name}] All milestones reached. No continuation needed.")
            break

        # Determine if continuation is worthwhile
        if not any(milestones.values()):
            # Nothing produced at all — session failed fundamentally
            print(f"  [{op_name}] No artifacts produced. Skipping continuation.")
            break

        print(f"  [{op_name}] Incomplete. Starting continuation {attempt + 1}/{MAX_CONTINUATIONS}...")
        cont_prompt = _build_continuation_prompt(
            op_name, config, repo, category, milestones, attempt,
        )
        cont_result = _run_session(cont_prompt, op_name, config, model_override=model)
        steps.append(StepResult(
            stage=f"continuation_{attempt + 1}",
            success=cont_result["success"],
            errors=[] if cont_result["success"] else [cont_result.get("output", "")[:500]],
            duration=cont_result["duration"],
            log_file=cont_result.get("log_file", ""),
        ))

        if cont_result["timed_out"]:
            print(f"  [{op_name}] Continuation {attempt + 1} timed out.")
            break
        if not cont_result["success"]:
            print(f"  [{op_name}] Continuation {attempt + 1} failed.")
            break

    # --- Final assessment ---
    total_duration = round(time.time() - overall_start, 1)

    # Check if session produced any output successfully
    any_success = any(s.success for s in steps)
    if any_success:
        status, failed_stage = _assess_result(op_name, repo=repo, category=category)
    else:
        status, failed_stage = "FAILED", "session"

    return PipelineResult(
        op_name=op_name,
        status=status,
        failed_stage=failed_stage,
        steps=steps,
        duration=total_duration,
    )
