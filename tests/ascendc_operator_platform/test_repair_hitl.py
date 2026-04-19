from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobBudget,
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.workflows.repair import build_repair_graph


def make_state(**overrides) -> OperatorJobState:
    state = OperatorJobState(
        job_id="job-001",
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
        evidence={"compile": {"status": "failed", "stderr": "undefined symbol"}},
    )
    return state.model_copy(update=overrides)


def test_repair_graph_interrupts_and_resumes_budget_review():
    graph = build_repair_graph(checkpointer=InMemorySaver())
    state = make_state(
        attempt_count=3,
        budgets=JobBudget(max_repairs=3, max_candidates=1),
    )
    config = {"configurable": {"thread_id": state.job_id}}

    list(graph.stream({"state": state}, config))
    snapshot = graph.get_state(config)
    interrupt_value = snapshot.tasks[0].interrupts[0].value

    assert interrupt_value["interrupt_type"] == "repair_budget_review"

    resumed = graph.invoke(Command(resume={"action": "continue"}), config)
    final_state = resumed["state"]

    assert final_state.budgets.max_repairs == 4
    assert final_state.attempt_count == 4
    assert final_state.status == JobStatus.SUCCEEDED


def test_repair_graph_interrupts_and_resumes_large_change_review():
    graph = build_repair_graph(checkpointer=InMemorySaver())
    state = make_state(review_flags=["large_change_required"])
    config = {"configurable": {"thread_id": state.job_id}}

    list(graph.stream({"state": state}, config))
    snapshot = graph.get_state(config)
    interrupt_value = snapshot.tasks[0].interrupts[0].value

    assert interrupt_value["interrupt_type"] == "large_change_review"

    resumed = graph.invoke(Command(resume={"action": "approve"}), config)
    final_state = resumed["state"]

    assert "large_change_required" not in final_state.review_flags
    assert final_state.attempt_count == 1
    assert final_state.status == JobStatus.SUCCEEDED


def test_repair_graph_delays_budget_expansion_until_large_change_approval():
    graph = build_repair_graph(checkpointer=InMemorySaver())
    state = make_state(
        attempt_count=3,
        budgets=JobBudget(max_repairs=3, max_candidates=1),
        review_flags=["large_change_required"],
    )
    config = {"configurable": {"thread_id": state.job_id}}

    list(graph.stream({"state": state}, config))

    graph.invoke(Command(resume={"action": "continue"}), config)

    snapshot = graph.get_state(config)
    interrupt_value = snapshot.tasks[0].interrupts[0].value
    persisted_state = snapshot.values["state"]

    assert interrupt_value["interrupt_type"] == "large_change_review"
    assert persisted_state.budgets.max_repairs == 3

    resumed = graph.invoke(Command(resume={"action": "approve"}), config)
    final_state = resumed["state"]

    assert final_state.budgets.max_repairs == 4
    assert "large_change_required" not in final_state.review_flags
    assert final_state.attempt_count == 4
    assert final_state.status == JobStatus.SUCCEEDED
