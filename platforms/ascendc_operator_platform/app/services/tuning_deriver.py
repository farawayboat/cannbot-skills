from pathlib import Path

from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState
from platforms.ascendc_operator_platform.app.models.tuning import TuningCandidate


TUNING_PROFILES: tuple[str, str, str] = ("safe", "balanced", "aggressive")

_PROFILE_PATCHES: dict[str, dict[str, dict[str, object]]] = {
    "safe": {
        "design_patch": {"tiling_strategy": "safe", "vector_width": 1},
        "codegen_patch": {"double_buffer": False, "pipeline_depth": 1},
    },
    "balanced": {
        "design_patch": {"tiling_strategy": "balanced", "vector_width": 2},
        "codegen_patch": {"double_buffer": True, "pipeline_depth": 2},
    },
    "aggressive": {
        "design_patch": {"tiling_strategy": "aggressive", "vector_width": 4},
        "codegen_patch": {"double_buffer": True, "pipeline_depth": 3},
    },
}


def derive_tuning_candidates(state: OperatorJobState) -> list[TuningCandidate]:
    workspace_root = Path(state.workspace_dir or "")

    candidates: list[TuningCandidate] = []
    for profile in TUNING_PROFILES:
        candidate_id = f"{state.job_id}-cand-{profile}"
        patches = _PROFILE_PATCHES[profile]
        candidates.append(
            TuningCandidate(
                candidate_id=candidate_id,
                parent_job_id=state.job_id,
                profile=profile,
                workspace_dir=str(workspace_root / "candidates" / candidate_id),
                status="DERIVED",
                design_patch=patches["design_patch"],
                codegen_patch=patches["codegen_patch"],
            )
        )

    return candidates
