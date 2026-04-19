from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.workflows.generation import (
    build_generation_graph,
)


def test_generation_graph_builds_spec_design_and_codegen():
    graph = build_generation_graph()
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

    result = graph.invoke({"state": state})
    final_state = result["state"]

    assert final_state.operator_spec is not None
    assert final_state.design_ir is not None
    assert final_state.codegen_plan is not None
    assert final_state.status == JobStatus.READY_FOR_COMPILE
