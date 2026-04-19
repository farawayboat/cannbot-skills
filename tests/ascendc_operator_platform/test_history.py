from pathlib import Path
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.api import create_app
from platforms.ascendc_operator_platform.app.settings import AppSettings
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore


def test_metadata_store_records_history_entries(tmp_path: Path):
    store = MetadataStore(tmp_path / "meta")
    store.append_history(
        "job-001",
        {
            "checkpoint_id": "cp-001",
            "event": "paused",
            "interrupt_type": "ambiguity_review",
            "status": "PAUSED",
        },
    )

    history = store.load_history("job-001")

    assert history == [
        {
            "checkpoint_id": "cp-001",
            "event": "paused",
            "interrupt_type": "ambiguity_review",
            "status": "PAUSED",
        }
    ]


def test_history_endpoint_returns_summary_entries(tmp_path: Path):
    settings = AppSettings(
        metadata_root=tmp_path / "metadata",
        artifact_root=tmp_path / "artifacts",
        workspace_root=tmp_path / "workspaces",
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "langgraph.sqlite",
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        created = client.post(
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
        job_id = created.json()["job_id"]

        resumed = client.post(
            f"/jobs/{job_id}/resume",
            json={"action": "select", "selected_option": "ascend950-regbase"},
        )
        assert resumed.status_code == 200

        canceled = client.post(f"/jobs/{job_id}/cancel")
        assert canceled.status_code == 200

        history_response = client.get(f"/jobs/{job_id}/history")

        assert history_response.status_code == 200
        payload = history_response.json()
        assert payload["job_id"] == job_id
        assert [entry["event"] for entry in payload["history"]] == [
            "paused",
            "resumed",
            "cancel_requested",
        ]
        assert payload["history"][0]["graph_type"] == "generation"
        assert payload["history"][0]["interrupt"]["interrupt_type"] == "platform_selection"
        assert all("timestamp" in entry for entry in payload["history"])
        assert all(entry["timestamp"] for entry in payload["history"])
        assert all("failure_code" in entry for entry in payload["history"])
        assert payload["history"][1]["resume_count"] == 1
        assert payload["history"][1]["failure_code"] is None
        assert payload["history"][2]["cancel_requested"] is True
