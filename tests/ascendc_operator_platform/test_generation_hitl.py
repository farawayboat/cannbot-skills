from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.workflows.generation import (
    build_generation_graph,
)


def test_generation_graph_keeps_supported_platform_without_interrupt():
    graph = build_generation_graph(checkpointer=InMemorySaver())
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

    result = graph.invoke({"state": state}, config)
    final_state = result["state"]

    assert "__interrupt__" not in result
    assert final_state.request.target_soc == "ascend950"
    assert final_state.request.kernel_mode == "regbase"
    assert final_state.status == JobStatus.READY_FOR_COMPILE


def test_generation_graph_interrupts_and_resumes_platform_selection():
    graph = build_generation_graph(checkpointer=InMemorySaver())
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

    first = list(graph.stream({"state": state}, config))

    assert any("__interrupt__" in chunk for chunk in first)

    resumed = graph.invoke(Command(resume={"selected_option": "ascend950-regbase"}), config)
    final_state = resumed["state"]

    assert final_state.request.target_soc == "ascend950"
    assert final_state.request.kernel_mode == "regbase"
    assert final_state.status == JobStatus.READY_FOR_COMPILE
