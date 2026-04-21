from __future__ import annotations

import json
from pathlib import Path

from . import StageSpec, TargetSpec, register_profile


PROFILE_NAME = "fragment_direct_invoke"
REMOTE_SUBROOT = "fragment-direct-invoke"
SYNC_EXCLUDES = frozenset({"build", "input", "output", "__pycache__", ".git"})
OUTPUT_DIR = "output"
REPORT_NAME = "remote_run_report.json"
GEN_TIMEOUT_S = 120
BUILD_CLEAN_TIMEOUT_S = 300
BUILD_TIMEOUT_S = 600
RUN_TIMEOUT_S = 600
VERIFY_TIMEOUT_S = 120


def _load_json(path: Path) -> dict[str, object]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"required scaffold file does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in scaffold file: {path}") from exc


def _resolve_local_root(project_root: Path, name: str) -> Path:
    child_root = project_root / name
    if child_root.is_dir():
        return child_root
    if (project_root / "unit_manifest.json").is_file():
        return project_root
    raise FileNotFoundError(f"target directory does not exist: {child_root}")


def build_profile(project_root: Path, *, kind: str, name: str, remote_base: str) -> TargetSpec:
    if kind != "fragment":
        raise ValueError(f"{PROFILE_NAME} only supports fragment targets, got {kind}")

    local_root = _resolve_local_root(project_root, name)

    manifest = _load_json(local_root / "unit_manifest.json")
    fragment_name = manifest.get("fragment_name")
    if fragment_name != name:
        raise ValueError(
            f"fragment manifest/name mismatch: expected {name}, got {fragment_name!r}"
        )
    remote_exec_profile = manifest.get("remote_exec_profile")
    if remote_exec_profile != PROFILE_NAME:
        raise ValueError(
            f"fragment manifest remote_exec_profile mismatch: expected {PROFILE_NAME}, "
            f"got {remote_exec_profile!r}"
        )

    case_registry = _load_json(local_root / "case_registry.json")
    cases = case_registry.get("cases")
    if not isinstance(cases, dict) or not cases:
        raise ValueError(f"case_registry.json must declare a non-empty cases map: {local_root}")

    gen_script = local_root / "scripts" / "gen_data.py"
    verify_script = local_root / "scripts" / "verify_result.py"
    gen_cmd = "python3 scripts/gen_data.py --case {case}" if gen_script.is_file() else None
    verify_cmd = "python3 scripts/verify_result.py" if verify_script.is_file() else None

    return TargetSpec(
        profile=PROFILE_NAME,
        kind=kind,
        name=name,
        local_root=local_root,
        remote_root=f"{remote_base.rstrip('/')}/{REMOTE_SUBROOT}/{name}",
        binary_name=name,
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
            command="bash build.sh",
            timeout_s=BUILD_CLEAN_TIMEOUT_S,
        ),
        build_stage=StageSpec(
            name="build",
            executor="host",
            command="bash build.sh",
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
