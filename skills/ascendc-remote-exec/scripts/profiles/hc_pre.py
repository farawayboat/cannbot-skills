from __future__ import annotations

from pathlib import Path

from . import StageSpec, TargetSpec, register_profile


PROFILE_NAME = "hc_pre"
REMOTE_SUBROOT = "hc_pre"
SYNC_EXCLUDES = frozenset({"build", "input", "output", "__pycache__", ".git"})
OUTPUT_DIR = "output"
REPORT_NAME = "remote_run_report.json"
GEN_TIMEOUT_S = 120
BUILD_CLEAN_TIMEOUT_S = 300
BUILD_TIMEOUT_S = 600
RUN_TIMEOUT_S = 600
VERIFY_TIMEOUT_S = 120


def _local_root(project_root: Path, kind: str, name: str) -> Path:
    if kind == "main":
        return project_root
    if kind == "fragment":
        return project_root / "fragments" / name
    raise ValueError(f"unsupported hc_pre target kind: {kind}")


def _remote_root(remote_base: str, kind: str, name: str) -> str:
    if kind == "main":
        return f"{remote_base.rstrip('/')}/{REMOTE_SUBROOT}/main"
    if kind == "fragment":
        return f"{remote_base.rstrip('/')}/{REMOTE_SUBROOT}/fragment-{name}"
    raise ValueError(f"unsupported hc_pre target kind: {kind}")


def build_hc_pre_target(project_root: Path, *, kind: str, name: str, remote_base: str) -> TargetSpec:
    local_root = _local_root(project_root, kind, name)
    if not local_root.is_dir():
        raise FileNotFoundError(f"target directory does not exist: {local_root}")

    binary_name = project_root.name if kind == "main" else name
    gen_cmd = "python3 scripts/gen_data.py --case {case}" if (local_root / "scripts" / "gen_data.py").is_file() else None
    verify_cmd = "python3 scripts/verify_result.py" if (local_root / "scripts" / "verify_result.py").is_file() else None

    return TargetSpec(
        profile=PROFILE_NAME,
        kind=kind,
        name=project_root.name if kind == "main" else name,
        local_root=local_root,
        remote_root=_remote_root(remote_base, kind, name),
        binary_name=binary_name,
        sync_excludes=SYNC_EXCLUDES,
        output_dir=OUTPUT_DIR,
        report_name=REPORT_NAME,
        gen_stage=StageSpec(
            name="gen",
            executor="host",
            command=gen_cmd,
            timeout_s=GEN_TIMEOUT_S,
        )
        if gen_cmd
        else None,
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
            command=f"./build/{binary_name}",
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


register_profile(PROFILE_NAME, build_hc_pre_target)
