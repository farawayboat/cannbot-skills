from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobBudget,
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.models.tuning import (
    BenchmarkSummary,
    TuningCandidate,
    TuningResult,
)
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore


def make_request() -> RequestSpec:
    return RequestSpec(
        op_name="demo",
        goal_type="tune",
        target_soc="ascend950",
        kernel_mode="regbase",
        math_definition="y=x",
    )


def test_metadata_store_round_trips_tuning_candidate(tmp_path: Path):
    store = MetadataStore(tmp_path)
    candidate = TuningCandidate(
        candidate_id="cand-safe-001",
        parent_job_id="job-001",
        profile="safe",
        workspace_dir="/tmp/job-001/candidates/cand-safe-001",
        status="BENCHMARKED",
        design_patch={"tiling_strategy": "safe"},
        codegen_patch={"buffer_depth": 2},
        compile_passed=True,
        precision_passed=True,
        benchmark_summary=BenchmarkSummary(
            iterations=10,
            warmup_iterations=3,
            latency_ms_median=1.2,
            latency_ms_mean=1.3,
            latency_ms_p95=1.5,
            samples=[1.1, 1.2, 1.3],
            benchmark_passed=True,
            failure_reason=None,
        ),
        rank=1,
    )

    saved_path = store.save_tuning_candidate(candidate)
    loaded = store.load_tuning_candidate("job-001", "cand-safe-001")

    assert saved_path.name == "cand-safe-001.json"
    assert loaded == candidate


def test_metadata_store_round_trips_tuning_result(tmp_path: Path):
    store = MetadataStore(tmp_path)
    result = TuningResult(
        job_id="job-001",
        tuning_status="SUCCEEDED",
        candidate_ids=["cand-safe-001", "cand-balanced-001"],
        ranked_candidates=["cand-safe-001", "cand-balanced-001"],
        best_candidate_id="cand-safe-001",
        selection_required=True,
        selected_candidate_id="cand-safe-001",
    )

    saved_path = store.save_tuning_result(result)
    loaded = store.load_tuning_result("job-001")

    assert saved_path.name == "result.json"
    assert loaded == result


def test_operator_job_state_exposes_tuning_summary_fields_and_default_budget():
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.INTAKE,
        request=make_request(),
    )

    assert state.budgets.max_candidates == 3
    assert state.tuning_candidates == []
    assert state.best_candidate_id is None
    assert state.selected_candidate_id is None
    assert state.tuning_status is None

    updated = state.model_copy(
        update={
            "tuning_candidates": ["cand-001", "cand-002"],
            "best_candidate_id": "cand-001",
            "selected_candidate_id": "cand-002",
            "tuning_status": "RUNNING",
        }
    )

    assert updated.tuning_candidates == ["cand-001", "cand-002"]
    assert updated.best_candidate_id == "cand-001"
    assert updated.selected_candidate_id == "cand-002"
    assert updated.tuning_status == "RUNNING"
    assert state.budgets == JobBudget(max_repairs=3, max_candidates=3)
