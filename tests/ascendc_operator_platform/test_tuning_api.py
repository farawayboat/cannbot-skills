from pathlib import Path
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.api import create_app
from platforms.ascendc_operator_platform.app.models.codegen_plan import CodegenPlan
from platforms.ascendc_operator_platform.app.models.design_ir import DesignIR
from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.operator_spec import OperatorSpec
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.settings import AppSettings


def make_settings(tmp_path: Path) -> AppSettings:
    return AppSettings(
        metadata_root=tmp_path / "metadata",
        artifact_root=tmp_path / "artifacts",
        workspace_root=tmp_path / "workspaces",
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "langgraph.sqlite",
        tuning_checkpoint_db_path=tmp_path / "checkpoints" / "tuning-langgraph.sqlite",
    )


def make_tunable_state(tmp_path: Path, **overrides) -> OperatorJobState:
    workspace_dir = (
        tmp_path / "workspaces" / "job-tune-001" / "test-output" / "ops-math" / "math" / "demo"
    )
    workspace_dir.mkdir(parents=True, exist_ok=True)
    (workspace_dir / "spec.json").write_text("{}", encoding="utf-8")

    state = OperatorJobState(
        job_id="job-tune-001",
        session_id="session-001",
        status=JobStatus.SUCCEEDED,
        request=RequestSpec(
            op_name="demo",
            goal_type="tune",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir=str(workspace_dir),
        rendered_files=["project/op_host/demo.cpp", "spec.json"],
        compile_report={"compile": {"compile_status": "success"}},
        precision_report={"precision": {"precision_status": "success"}},
        evidence={
            "compile": {"compile_status": "success"},
            "precision": {"precision_status": "success"},
        },
        operator_spec=OperatorSpec(
            op_name="demo",
            op_family="elementwise",
            dtype_matrix={"inputs": ["fp16"], "outputs": ["fp16"]},
        ),
        design_ir=DesignIR(
            compute_pattern="elementwise",
            tiling_strategy={"baseline": True},
            pipeline_plan={"baseline": True},
        ),
        codegen_plan=CodegenPlan(
            file_plan=["op_host/demo.cpp"],
            symbol_plan={"baseline": True},
            template_selection={"baseline": True},
        ),
    )
    return state.model_copy(
        update={
            "quality": state.quality.model_copy(
                update={"compile_passed": True, "precision_passed": True}
            ),
            **overrides,
        }
    )


def test_tune_endpoint_pauses_for_performance_candidate_review(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    baseline_state = make_tunable_state(tmp_path)
    app.state.orchestrator.metadata_store.save_state(baseline_state)

    with TestClient(app) as client:
        response = client.post(f"/jobs/{baseline_state.job_id}/tune")

        assert response.status_code == 200
        payload = response.json()
        assert payload["job_id"] == baseline_state.job_id
        assert payload["state_summary"] == "PAUSED"
        assert payload["runtime"]["graph_type"] == "tuning"
        assert payload["runtime"]["is_paused"] is True
        assert payload["tuning_status"] == "PENDING_SELECTION"
        assert payload["best_candidate_id"] == "job-tune-001-cand-aggressive"
        assert payload["selected_candidate_id"] is None
        assert payload["interrupt"]["interrupt_type"] == "performance_candidate_review"
        assert payload["interrupt"]["context"]["ranked_candidates"] == [
            {
                "candidate_id": "job-tune-001-cand-aggressive",
                "profile": "aggressive",
                "latency_ms_median": 0.945,
                "benchmark_passed": True,
                "rank": 1,
            },
            {
                "candidate_id": "job-tune-001-cand-balanced",
                "profile": "balanced",
                "latency_ms_median": 1.045,
                "benchmark_passed": True,
                "rank": 2,
            },
            {
                "candidate_id": "job-tune-001-cand-safe",
                "profile": "safe",
                "latency_ms_median": 1.165,
                "benchmark_passed": True,
                "rank": 3,
            },
        ]


def test_resume_endpoint_accepts_tuning_selected_option_and_finalizes_candidate(
    tmp_path: Path,
):
    app = create_app(settings=make_settings(tmp_path))
    baseline_state = make_tunable_state(tmp_path)
    app.state.orchestrator.metadata_store.save_state(baseline_state)

    with TestClient(app) as client:
        paused = client.post(f"/jobs/{baseline_state.job_id}/tune")
        assert paused.status_code == 200

        resumed = client.post(
            f"/jobs/{baseline_state.job_id}/resume",
            json={
                "action": "select",
                "selected_option": "job-tune-001-cand-balanced",
            },
        )

        assert resumed.status_code == 200
        payload = resumed.json()
        assert payload["job_id"] == baseline_state.job_id
        assert payload["state_summary"] == "SUCCEEDED"
        assert payload["runtime"]["graph_type"] == "tuning"
        assert payload["runtime"]["resume_count"] == 1
        assert payload["runtime"]["is_paused"] is False
        assert payload["tuning_status"] == "SELECTED"
        assert payload["best_candidate_id"] == "job-tune-001-cand-aggressive"
        assert payload["selected_candidate_id"] == "job-tune-001-cand-balanced"
        assert payload["interrupt"] is None

        current = client.get(f"/jobs/{baseline_state.job_id}")
        assert current.status_code == 200
        current_payload = current.json()
        assert current_payload["selected_candidate_id"] == "job-tune-001-cand-balanced"
        assert current_payload["tuning_status"] == "SELECTED"


def test_tune_endpoint_rejects_reentry_while_tuning_interrupt_is_active(
    tmp_path: Path,
):
    app = create_app(settings=make_settings(tmp_path))
    baseline_state = make_tunable_state(tmp_path)
    app.state.orchestrator.metadata_store.save_state(baseline_state)

    with TestClient(app) as client:
        first = client.post(f"/jobs/{baseline_state.job_id}/tune")

        assert first.status_code == 200
        first_payload = first.json()
        assert first_payload["state_summary"] == "PAUSED"
        assert first_payload["runtime"]["graph_type"] == "tuning"
        assert first_payload["runtime"]["is_paused"] is True
        assert first_payload["interrupt"]["interrupt_type"] == (
            "performance_candidate_review"
        )

        second = client.post(f"/jobs/{baseline_state.job_id}/tune")

        assert second.status_code == 409
        assert second.json()["detail"] == (
            f"Job '{baseline_state.job_id}' already has an active paused tuning interrupt."
        )

        history = client.get(f"/jobs/{baseline_state.job_id}/history")

        assert history.status_code == 200
        payload = history.json()
        assert [entry["event"] for entry in payload["history"]] == ["paused"]


def test_tune_endpoint_rejects_non_tunable_baseline_prerequisites(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    non_tunable_state = make_tunable_state(
        tmp_path,
        job_id="job-not-ready-001",
        quality=make_tunable_state(tmp_path).quality.model_copy(
            update={"precision_passed": False}
        ),
        precision_report=None,
    )
    app.state.orchestrator.metadata_store.save_state(non_tunable_state)

    with TestClient(app) as client:
        response = client.post(f"/jobs/{non_tunable_state.job_id}/tune")

        assert response.status_code == 409
        assert response.json()["detail"] == (
            "Job 'job-not-ready-001' is not in a tunable baseline state."
        )
