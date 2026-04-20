import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import sys
import warnings

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.api import create_app
from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.settings import AppSettings


def make_settings(tmp_path: Path) -> AppSettings:
    return AppSettings(
        metadata_root=tmp_path / "metadata",
        artifact_root=tmp_path / "artifacts",
        workspace_root=tmp_path / "workspaces",
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "langgraph.sqlite",
    )


def test_create_job_with_supported_platform_preserves_choice_and_does_not_pause(
    tmp_path: Path,
):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend950",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )

        assert response.status_code == 201
        payload = response.json()
        assert payload["status"] == "READY_FOR_COMPILE"
        assert payload["request"]["target_soc"] == "ascend950"
        assert payload["request"]["kernel_mode"] == "regbase"
        assert payload["operator_spec"] is not None
        assert payload["design_ir"] is not None
        assert payload["codegen_plan"] is not None
        assert payload["state_summary"] == "READY_FOR_COMPILE"
        assert payload["runtime"]["graph_type"] == "generation"
        assert payload["runtime"]["is_paused"] is False
        assert payload["interrupt"] is None

        runtime = app.state.orchestrator.get_runtime(payload["job_id"])
        assert runtime.is_paused is False
        assert runtime.pending_interrupt is None


def test_create_job_with_unsupported_platform_returns_pause_summary(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend910b",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )

        assert response.status_code == 201
        payload = response.json()
        assert payload["status"] == "INTAKE"
        assert payload["operator_spec"] is None
        assert payload["state_summary"] == "PAUSED"
        assert payload["runtime"]["graph_type"] == "generation"
        assert payload["runtime"]["is_paused"] is True
        assert payload["interrupt"]["interrupt_type"] == "platform_selection"


def test_repair_endpoint_runs_repair_graph(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    failed_state = OperatorJobState(
        job_id="job-failed-001",
        session_id="session-001",
        status=JobStatus.FAILED,
        request=RequestSpec(
            op_name="demo",
            goal_type="repair",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        last_failure_code="BUILD_LINK_ERROR",
        attempt_count=1,
    )
    app.state.orchestrator.metadata_store.save_state(failed_state)
    with TestClient(app) as client:
        repair_response = client.post("/jobs/job-failed-001/repair")

        assert repair_response.status_code == 200
        payload = repair_response.json()
        assert payload["status"] == "SUCCEEDED"
        assert payload["attempt_count"] == 2
        assert payload["quality"]["compile_passed"] is True
        assert payload["quality"]["precision_passed"] is True
        assert payload["workspace_dir"] is None


def test_get_job_returns_current_state_with_runtime_layers(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        create_response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend950",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )
        job_id = create_response.json()["job_id"]

        response = client.get(f"/jobs/{job_id}")

        assert response.status_code == 200
        assert response.json()["job_id"] == job_id
        assert response.json()["status"] == "READY_FOR_COMPILE"
        assert response.json()["state_summary"] == "READY_FOR_COMPILE"
        assert response.json()["runtime"]["graph_type"] == "generation"
        assert response.json()["interrupt"] is None


def test_resume_endpoint_accepts_structured_decision_and_advances_job(
    tmp_path: Path,
):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        create_response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend910b",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )
        job_id = create_response.json()["job_id"]

        resume_response = client.post(
            f"/jobs/{job_id}/resume",
            json={
                "action": "select",
                "selected_option": "ascend950-dag",
                "fields": {"operator_family": "demo"},
                "comment": "use dag",
            },
        )

        assert resume_response.status_code == 200
        payload = resume_response.json()
        assert payload["job_id"] == job_id
        assert payload["status"] == "READY_FOR_COMPILE"
        assert payload["request"]["target_soc"] == "ascend950"
        assert payload["request"]["kernel_mode"] == "dag"
        assert payload["state_summary"] == "READY_FOR_COMPILE"
        assert payload["runtime"]["resume_count"] == 1
        assert payload["runtime"]["is_paused"] is False
        assert payload["interrupt"] is None


def test_resume_endpoint_accepts_wrapped_decision_body(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        create_response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend910b",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )
        job_id = create_response.json()["job_id"]

        resume_response = client.post(
            f"/jobs/{job_id}/resume",
            json={
                "decision": {
                    "action": "select",
                    "selected_option": "ascend950-dag",
                    "fields": {"operator_family": "demo"},
                    "comment": "use dag",
                }
            },
        )

        assert resume_response.status_code == 200
        payload = resume_response.json()
        assert payload["job_id"] == job_id
        assert payload["status"] == "READY_FOR_COMPILE"
        assert payload["request"]["kernel_mode"] == "dag"


def test_resume_endpoint_rejects_generation_decision_without_selected_option(
    tmp_path: Path,
):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        create_response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend910b",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )
        job_id = create_response.json()["job_id"]

        wrapped_response = client.post(
            f"/jobs/{job_id}/resume",
            json={"decision": {"action": "select"}},
        )
        flat_response = client.post(
            f"/jobs/{job_id}/resume",
            json={"action": "select"},
        )

        assert wrapped_response.status_code == 422
        assert wrapped_response.json()["detail"] == (
            "Resume decision for platform_selection requires selected_option."
        )
        assert flat_response.status_code == 422
        assert flat_response.json()["detail"] == (
            "Resume decision for platform_selection requires selected_option."
        )


def test_resume_endpoint_rejects_invalid_option_for_active_interrupt(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        create_response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend910b",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )
        job_id = create_response.json()["job_id"]

        response = client.post(
            f"/jobs/{job_id}/resume",
            json={
                "decision": {
                    "action": "select",
                    "selected_option": "not-a-real-option",
                }
            },
        )

        assert response.status_code == 422
        assert response.json()["detail"] == (
            "Resume decision selected_option must match the active interrupt options."
        )


def test_cancel_endpoint_marks_job_cancellation_requested(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        create_response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend910b",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )
        job_id = create_response.json()["job_id"]

        cancel_response = client.post(f"/jobs/{job_id}/cancel")

        assert cancel_response.status_code == 200
        payload = cancel_response.json()
        assert payload["job_id"] == job_id
        assert payload["cancel_requested"] is True
        assert payload["state_summary"] == "PAUSED_CANCEL_REQUESTED"
        assert payload["runtime"]["status_summary"] == "PAUSED_CANCEL_REQUESTED"
        assert payload["interrupt"]["interrupt_type"] == "platform_selection"


def test_canceled_job_blocks_follow_on_resume_and_repair(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        create_response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend910b",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )
        job_id = create_response.json()["job_id"]

        cancel_response = client.post(f"/jobs/{job_id}/cancel")
        assert cancel_response.status_code == 200

        resume_response = client.post(
            f"/jobs/{job_id}/resume",
            json={"action": "select", "selected_option": "ascend950-regbase"},
        )
        repair_response = client.post(f"/jobs/{job_id}/repair")

        assert resume_response.status_code == 409
        assert resume_response.json()["detail"] == (
            f"Job '{job_id}' is cancellation-requested and cannot continue."
        )
        assert repair_response.status_code == 409
        assert repair_response.json()["detail"] == (
            f"Job '{job_id}' is cancellation-requested and cannot continue."
        )


def test_repair_endpoint_blocks_non_failed_generation_job(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        create_response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend950",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )
        job_id = create_response.json()["job_id"]

        repair_response = client.post(f"/jobs/{job_id}/repair")

        assert repair_response.status_code == 409
        assert repair_response.json()["detail"] == (
            f"Job '{job_id}' is not in a repairable failed state."
        )


def test_job_endpoints_return_404_for_unknown_job_ids(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    with TestClient(app) as client:
        assert client.get("/jobs/missing-job").status_code == 404
        assert client.post(
            "/jobs/missing-job/resume",
            json={"action": "approve"},
        ).status_code == 404
        assert client.get("/jobs/missing-job/history").status_code == 404
        assert client.post("/jobs/missing-job/cancel").status_code == 404
        assert client.post("/jobs/missing-job/repair").status_code == 404


def test_create_app_closes_default_sqlite_checkpointer_on_shutdown():
    app = create_app()
    checkpointer = app.state.generation_checkpointer

    with TestClient(app) as client:
        response = client.post(
            "/jobs",
            json={
                "session_id": "session-001",
                "op_name": "demo",
                "goal_type": "create",
                "target_soc": "ascend950",
                "kernel_mode": "regbase",
                "math_definition": "y=x",
            },
        )
        assert response.status_code == 201

    with pytest.raises(sqlite3.ProgrammingError):
        checkpointer.conn.execute("select 1")

    assert app.state.generation_checkpointer is None


def test_create_app_does_not_emit_on_event_deprecation_warning():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        create_app()

    messages = [str(item.message) for item in caught]
    assert not any("on_event is deprecated" in message for message in messages)


def test_resume_endpoint_openapi_uses_explicit_request_models(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))

    request_schema = (
        app.openapi()["paths"]["/jobs/{job_id}/resume"]["post"]["requestBody"][
            "content"
        ]["application/json"]["schema"]
    )
    variants = request_schema.get("anyOf") or request_schema.get("oneOf")

    assert variants is not None
    refs = {variant["$ref"] for variant in variants}
    assert refs == {
        "#/components/schemas/ResumeDecision",
        "#/components/schemas/ResumeDecisionEnvelope",
    }
