from __future__ import annotations

from pathlib import Path

from . import StageSpec, TargetSpec, register_profile


PROFILE_NAME = "direct_invoke_dir"
REMOTE_SUBROOT = "direct-invoke-dir"
SYNC_EXCLUDES = frozenset({"build", "input", "output", "__pycache__", ".git"})
OUTPUT_DIR = "output"
REPORT_NAME = "remote_run_report.json"
GEN_TIMEOUT_S = 120
BUILD_CLEAN_TIMEOUT_S = 300
BUILD_TIMEOUT_S = 600
RUN_TIMEOUT_S = 600
VERIFY_TIMEOUT_S = 120


def build_profile(project_root: Path, *, kind: str, name: str, remote_base: str) -> TargetSpec:
    if kind != "main":
        raise ValueError(f"{PROFILE_NAME} only supports main targets, got {kind}")
    if project_root.name != name:
        raise ValueError(f"{PROFILE_NAME} target/name mismatch: expected {project_root.name}, got {name}")
    if not project_root.is_dir():
        raise FileNotFoundError(f"target directory does not exist: {project_root}")

    build_script = project_root / "build.sh"
    gen_script = project_root / "scripts" / "gen_data.py"
    verify_script = project_root / "scripts" / "verify_result.py"
    if not build_script.is_file():
        raise FileNotFoundError(f"direct invoke directory missing build.sh: {project_root}")
    if not gen_script.is_file():
        raise FileNotFoundError(f"direct invoke directory missing scripts/gen_data.py: {project_root}")

    verify_cmd = "python3 scripts/verify_result.py" if verify_script.is_file() else None

    return TargetSpec(
        profile=PROFILE_NAME,
        kind=kind,
        name=name,
        local_root=project_root,
        remote_root=f"{remote_base.rstrip('/')}/{REMOTE_SUBROOT}/{name}",
        binary_name=name,
        sync_excludes=SYNC_EXCLUDES,
        output_dir=OUTPUT_DIR,
        report_name=REPORT_NAME,
        gen_stage=StageSpec(
            name="gen",
            executor="host",
            command="python3 scripts/gen_data.py",
            timeout_s=GEN_TIMEOUT_S,
        ),
        build_clean_stage=StageSpec(
            name="build_clean",
            executor="host",
            command="bash build.sh --clean",
            timeout_s=BUILD_CLEAN_TIMEOUT_S,
        ),
        build_stage=StageSpec(
            name="build",
            executor="host",
            command="bash build.sh -j4",
            timeout_s=BUILD_TIMEOUT_S,
        ),
        run_stage=StageSpec(
            name="run",
            executor="docker",
            command=f"./build/{name}",
            timeout_s=RUN_TIMEOUT_S,
        ),
        verify_stage=StageSpec(
            name="verify",
            executor="docker",
            command=verify_cmd,
            timeout_s=VERIFY_TIMEOUT_S,
        )
        if verify_cmd
        else None,
    )


register_profile(PROFILE_NAME, build_profile)
