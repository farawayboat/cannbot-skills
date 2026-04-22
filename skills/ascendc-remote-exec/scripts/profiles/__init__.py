from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Callable


@dataclasses.dataclass(frozen=True, slots=True)
class StageSpec:
    name: str
    executor: str
    command: str | None
    timeout_s: int


@dataclasses.dataclass(frozen=True, slots=True)
class TargetSpec:
    profile: str
    kind: str
    name: str
    local_root: Path
    remote_root: str
    binary_name: str
    sync_excludes: frozenset[str]
    output_dir: str
    report_name: str
    gen_stage: StageSpec | None
    build_clean_stage: StageSpec
    build_stage: StageSpec
    run_stage: StageSpec
    verify_stage: StageSpec | None

    @property
    def local_output_root(self) -> Path:
        return self.local_root / self.output_dir

    @property
    def local_report_path(self) -> Path:
        return self.local_output_root / self.report_name

    @property
    def remote_output_root(self) -> str:
        return f"{self.remote_root.rstrip('/')}/{self.output_dir}"

    @property
    def remote_report_path(self) -> str:
        return f"{self.remote_output_root}/{self.report_name}"


ProfileBuilder = Callable[..., TargetSpec]
PROFILE_BUILDERS: dict[str, ProfileBuilder] = {}


def register_profile(name: str, builder: ProfileBuilder) -> ProfileBuilder:
    PROFILE_BUILDERS[name] = builder
    return builder


def get_profile_builder(name: str) -> ProfileBuilder:
    try:
        return PROFILE_BUILDERS[name]
    except KeyError as exc:
        raise KeyError(f"unknown profile: {name}") from exc


from . import fragment_direct_invoke as fragment_direct_invoke  # noqa: E402,F401
from . import hc_pre as hc_pre  # noqa: E402,F401
from . import direct_invoke_dir as direct_invoke_dir  # noqa: E402,F401
