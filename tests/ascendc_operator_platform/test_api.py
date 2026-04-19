import sqlite3
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.api import create_app


def test_create_job_runs_generation_and_returns_status():
    app = create_app()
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
        assert payload["status"] == "INTAKE"
        assert payload["operator_spec"] is None

        runtime = app.state.orchestrator.get_runtime(payload["job_id"])
        assert runtime.is_paused is True
        assert runtime.pending_interrupt is not None


def test_repair_endpoint_runs_repair_graph():
    app = create_app()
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

        assert repair_response.status_code == 200
        payload = repair_response.json()
        assert payload["status"] == "SUCCEEDED"
        assert payload["attempt_count"] == 1
        assert payload["quality"]["compile_passed"] is True
        assert payload["quality"]["precision_passed"] is True
        assert payload["workspace_dir"] is None


def test_get_job_returns_current_state():
    app = create_app()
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
        assert response.json()["status"] == "INTAKE"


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
