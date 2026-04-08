"""Generate AI operator code via single-session runner.

Routes to opencode_runner.run_opencode_session() which runs the full
interactive workflow (agent.md / CLAUDE.md) in a single CLI session,
replacing the deprecated per-stage pipeline.
"""

import os
import shutil
from pathlib import Path

from .manifest import Experiment, OpEntry
from scripts.fusion_ops.config import cfg

PROJECT_ROOT = cfg.project_root
OUTPUT_DIR = cfg.output_dir
WORKSPACE = cfg.workspace_root

REPOS = {
    "ops-math": WORKSPACE / "ops-math",
    "ops-nn": WORKSPACE / "ops-nn",
    "ops-cv": WORKSPACE / "ops-cv",
    "ops-transformer": WORKSPACE / "ops-transformer",
}


def snapshot_original(op: OpEntry, output_dir: Path):
    """Copy original code from repo to output/op/original/."""
    repo_path = REPOS.get(op.repo)
    if not repo_path:
        print(f"  Repo not found: {op.repo}")
        return

    original_in_repo = repo_path / op.category / op.op_name
    snapshot_dir = output_dir / "original"

    if snapshot_dir.is_dir():
        print(f"  Original snapshot already exists: {snapshot_dir}")
        return

    if not original_in_repo.is_dir():
        print(f"  Original not found in repo: {original_in_repo}")
        return

    print(f"  Snapshotting original from {original_in_repo}...")
    shutil.copytree(
        original_in_repo, snapshot_dir,
        ignore=shutil.ignore_patterns(
            "build_out", "log_ca", "log_sim", "__pycache__",
            "*.dump", "*.pyc", "*.o", "*.bin", "*.dat", "*.log",
        ),
    )


def generate_ai_version(op: OpEntry, experiment: Experiment, sandbox=None) -> dict:
    """Run single-session CLI to generate AI version of operator.

    Uses opencode_runner.run_opencode_session() which runs the full
    interactive workflow in a single CLI session (reads agent.md/CLAUDE.md).

    Args:
        op: Operator entry describing the target operator.
        experiment: Experiment configuration.
        sandbox: Optional Sandbox instance.  When provided the sandbox already
            gives isolation so _hide_original is skipped.  After a successful
            session, sandbox.collect() is called to copy results back to the
            main workspace.

    Returns: {"status": "OK"|"FAILED"|"TIMEOUT", ...}
    """
    from scripts.fusion_ops.generate.pipeline import (
        PipelineConfig, _hide_original, _restore_original,
    )
    from scripts.fusion_ops.experiment.opencode_runner import run_opencode_session

    # When a sandbox is provided it already isolates the workspace; no need to
    # hide the original source files in the main repo.
    use_hide = sandbox is None

    config = PipelineConfig(
        backend=experiment.backend,
        cann_path=str(experiment.cann),
        target_soc=experiment.target_soc,
        kernel_mode=op.kernel_mode or None,
        hide_original=use_hide,
        anti_reference=True,
        skip_compile=experiment.skip_compile,
    )

    # Hide original code so the AI can't copy it (only when no sandbox)
    try:
        if config.hide_original:
            _hide_original(op.op_name, op.repo, op.category)
    except Exception as e:
        print(f"  [warn] _hide_original failed for {op.op_name}: {e}")

    print(f"  Running session for {op.op_name}...")
    try:
        result = run_opencode_session(
            op.op_name,
            config=config,
            repo=op.repo,
            category=op.category,
            model=experiment.model or None,
        )
    except Exception as e:
        print(f"  [error] Session crashed for {op.op_name}: {e}")
        from scripts.fusion_ops.generate.pipeline import PipelineResult, StepResult
        result = PipelineResult(
            op_name=op.op_name,
            status="FAILED",
            failed_stage="session",
            steps=[StepResult(
                stage="session", success=False,
                errors=[f"CRASH: {e}"], duration=0, log_file="",
            )],
            duration=0,
        )
    finally:
        # Restore original for post-session comparison (code review).
        # Only needed when we hid the original ourselves.
        try:
            if config.hide_original:
                _restore_original(op.op_name)
        except Exception as e:
            print(f"  [warn] _restore_original failed for {op.op_name}: {e}")

    # Copy sandbox-generated files back to the main workspace
    if sandbox is not None:
        try:
            sandbox.collect(op.op_name, op.repo, op.category)
        except Exception as e:
            print(f"  [warn] sandbox.collect failed for {op.op_name}: {e}")

    gen = {
        "status": result.status,
        "failed_stage": result.failed_stage,
        "steps": [
            {"stage": s.stage, "success": s.success, "duration": s.duration,
             "errors": s.errors, "log_file": s.log_file}
            for s in result.steps
        ],
        "duration": result.duration,
    }

    return gen
