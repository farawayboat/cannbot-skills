from pathlib import Path
import sys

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
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
    )
    config = {"configurable": {"thread_id": "job-001"}}

    chunks = list(graph.stream({"state": state}, config))

    assert any("__interrupt__" in chunk for chunk in chunks)
