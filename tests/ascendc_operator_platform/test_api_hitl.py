from pathlib import Path
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.api import create_app
from platforms.ascendc_operator_platform.app.main import app
from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.settings import AppSettings


def test_main_exposes_the_platform_app():
    assert app.title == "AscendC Operator Platform"


def test_create_app_wires_checkpoint_backed_generation_hitl(tmp_path: Path):
    settings = AppSettings(
        metadata_root=tmp_path / "metadata",
        artifact_root=tmp_path / "artifacts",
        workspace_root=tmp_path / "workspaces",
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "langgraph.sqlite",
    )
    app = create_app(settings=settings)

    assert hasattr(app.state, "orchestrator")

    orchestrator = app.state.orchestrator
    graph = orchestrator.generation_graph
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.INTAKE,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend910b",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
    )
    config = {"configurable": {"thread_id": "job-001"}}

    chunks = list(graph.stream({"state": state}, config))

    assert any("__interrupt__" in chunk for chunk in chunks)


def test_create_app_supports_checkpoint_backed_repair_hitl_resume(tmp_path: Path):
    settings = AppSettings(
        metadata_root=tmp_path / "metadata",
        artifact_root=tmp_path / "artifacts",
        workspace_root=tmp_path / "workspaces",
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "langgraph.sqlite",
    )
    test_app = create_app(settings=settings)
    job_state = OperatorJobState(
        job_id="job-repair-001",
        session_id="session-001",
        status=JobStatus.FAILED,
        request=RequestSpec(
            op_name="demo",
            goal_type="repair",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        attempt_count=3,
    )
    test_app.state.orchestrator.metadata_store.save_state(job_state)

    with TestClient(test_app) as client:
        paused = client.post("/jobs/job-repair-001/repair")

        assert paused.status_code == 200
        paused_payload = paused.json()
        assert paused_payload["state_summary"] == "PAUSED"
        assert paused_payload["runtime"]["graph_type"] == "repair"
        assert paused_payload["runtime"]["is_paused"] is True
        assert paused_payload["interrupt"]["interrupt_type"] == "repair_budget_review"

        resumed = client.post(
            "/jobs/job-repair-001/resume",
            json={"action": "continue"},
        )

        assert resumed.status_code == 200
        resumed_payload = resumed.json()
        assert resumed_payload["status"] == "SUCCEEDED"
        assert resumed_payload["state_summary"] == "SUCCEEDED"
        assert resumed_payload["runtime"]["graph_type"] == "repair"
        assert resumed_payload["runtime"]["resume_count"] == 1
        assert resumed_payload["interrupt"] is None


def test_repair_endpoint_rejects_reentry_while_repair_interrupt_is_active(
    tmp_path: Path,
):
    settings = AppSettings(
        metadata_root=tmp_path / "metadata",
        artifact_root=tmp_path / "artifacts",
        workspace_root=tmp_path / "workspaces",
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "langgraph.sqlite",
    )
    test_app = create_app(settings=settings)
    job_state = OperatorJobState(
        job_id="job-repair-002",
        session_id="session-001",
        status=JobStatus.FAILED,
        request=RequestSpec(
            op_name="demo",
            goal_type="repair",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        attempt_count=3,
    )
    test_app.state.orchestrator.metadata_store.save_state(job_state)

    with TestClient(test_app) as client:
        first = client.post("/jobs/job-repair-002/repair")

        assert first.status_code == 200
        first_payload = first.json()
        assert first_payload["state_summary"] == "PAUSED"
        assert first_payload["runtime"]["graph_type"] == "repair"
        assert first_payload["runtime"]["is_paused"] is True
        assert first_payload["interrupt"]["interrupt_type"] == "repair_budget_review"

        second = client.post("/jobs/job-repair-002/repair")

        assert second.status_code == 409
        assert second.json()["detail"] == (
            "Job 'job-repair-002' already has an active paused repair interrupt."
        )

        history = client.get("/jobs/job-repair-002/history")

        assert history.status_code == 200
        payload = history.json()
        assert [entry["event"] for entry in payload["history"]] == ["paused"]
