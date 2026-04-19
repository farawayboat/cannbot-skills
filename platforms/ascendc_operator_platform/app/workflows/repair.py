from typing import Protocol, TypedDict

from langgraph.graph import END, StateGraph
from langgraph.types import Command, interrupt

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.runners.base import (
    CompileRunner,
    PrecisionRunner,
)
from platforms.ascendc_operator_platform.app.runners.compile_runner import (
    FakeCompileRunner,
)
from platforms.ascendc_operator_platform.app.runners.precision_runner import (
    FakePrecisionRunner,
)
from platforms.ascendc_operator_platform.app.services.failure_classifier import (
    classify_compile_result,
    classify_precision_result,
)
from platforms.ascendc_operator_platform.app.services.interrupts import (
    build_large_change_interrupt,
    build_repair_budget_interrupt,
)


class ProjectRenderer(Protocol):
    def render(self, state: OperatorJobState) -> OperatorJobState: ...


class _PassthroughRenderer:
    def render(self, state: OperatorJobState) -> OperatorJobState:
        return state


class RepairGraphState(TypedDict):
    state: OperatorJobState


def build_repair_graph(
    renderer: ProjectRenderer | None = None,
    compile_runner: CompileRunner | None = None,
    precision_runner: PrecisionRunner | None = None,
    checkpointer=None,
):
    provided_runtime_dependencies = [
        renderer is not None,
        compile_runner is not None,
        precision_runner is not None,
    ]
    if any(provided_runtime_dependencies) and not all(provided_runtime_dependencies):
        raise ValueError(
            "Runtime execution requires renderer, compile_runner, and precision_runner."
        )

    if not any(provided_runtime_dependencies):
        renderer = _PassthroughRenderer()
        compile_runner = FakeCompileRunner()
        precision_runner = FakePrecisionRunner()

    graph = StateGraph(RepairGraphState)
    hitl_enabled = checkpointer is not None

    def repair_budget_review(payload: dict) -> dict | Command:
        state: OperatorJobState = payload["state"]
        if not hitl_enabled or state.attempt_count < state.budgets.max_repairs:
            return {"state": state}

        decision = interrupt(
            build_repair_budget_interrupt(state).model_dump(mode="json")
        )
        if decision.get("action") == "continue":
            if "large_change_required" in state.review_flags:
                return Command(update={"state": state}, goto="large_change_review")
            return Command(
                update={
                    "state": state.model_copy(
                        update={
                            "budgets": state.budgets.model_copy(
                                update={
                                    "max_repairs": state.budgets.max_repairs + 1,
                                }
                            )
                        }
                    )
                },
                goto="large_change_review",
            )

        return Command(
            update={"state": state.model_copy(update={"status": JobStatus.FAILED})},
            goto=END,
        )

    def large_change_review(payload: dict) -> dict | Command:
        state: OperatorJobState = payload["state"]
        if not hitl_enabled or "large_change_required" not in state.review_flags:
            return {"state": state}

        decision = interrupt(
            build_large_change_interrupt(state).model_dump(mode="json")
        )
        if decision.get("action") == "approve":
            update: dict[str, object] = {
                "review_flags": [
                    flag
                    for flag in state.review_flags
                    if flag != "large_change_required"
                ]
            }
            if state.attempt_count >= state.budgets.max_repairs:
                update["budgets"] = state.budgets.model_copy(
                    update={"max_repairs": state.budgets.max_repairs + 1}
                )
            return Command(
                update={
                    "state": state.model_copy(update=update)
                },
                goto="rerender_project",
            )

        return Command(
            update={"state": state.model_copy(update={"status": JobStatus.FAILED})},
            goto=END,
        )

    def rerender_project(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        rerendered_state = renderer.render(
            state.model_copy(update={"attempt_count": state.attempt_count + 1})
        )
        return {"state": rerendered_state}

    def rerun_compile(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        compile_result = compile_runner.run(state)
        compile_passed = compile_result.status == "passed"
        evidence = {
            **state.evidence,
            "compile": compile_result.details,
        }
        if not compile_passed:
            evidence.pop("precision", None)
        update = {
            "compile_report": compile_result.details,
            "evidence": evidence,
            "quality": state.quality.model_copy(
                update={
                    "compile_passed": compile_passed,
                    "precision_passed": False if not compile_passed else state.quality.precision_passed,
                }
            ),
            "precision_report": None if not compile_passed else state.precision_report,
            "status": (
                JobStatus.READY_FOR_PRECISION if compile_passed else JobStatus.FAILED
            ),
            "last_failure_code": (
                None
                if compile_passed
                else classify_compile_result(compile_result.details).value
            ),
        }
        return {"state": state.model_copy(update=update)}

    def rerun_precision(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        precision_result = precision_runner.run(state)
        precision_passed = precision_result.status == "passed"
        update = {
            "precision_report": precision_result.details,
            "evidence": {
                **state.evidence,
                "precision": precision_result.details,
            },
            "quality": state.quality.model_copy(
                update={"precision_passed": precision_passed}
            ),
            "status": JobStatus.SUCCEEDED if precision_passed else JobStatus.FAILED,
            "last_failure_code": (
                None
                if precision_passed
                else classify_precision_result(precision_result.details).value
            ),
        }
        return {"state": state.model_copy(update=update)}

    def route_after_compile(payload: dict) -> str:
        state: OperatorJobState = payload["state"]
        if state.status == JobStatus.READY_FOR_PRECISION:
            return "rerun_precision"
        return END

    graph.add_node("repair_budget_review", repair_budget_review)
    graph.add_node("large_change_review", large_change_review)
    graph.add_node("rerender_project", rerender_project)
    graph.add_node("rerun_compile", rerun_compile)
    graph.add_node("rerun_precision", rerun_precision)
    graph.set_entry_point("repair_budget_review")
    graph.add_edge("repair_budget_review", "large_change_review")
    graph.add_edge("large_change_review", "rerender_project")
    graph.add_edge("rerender_project", "rerun_compile")
    graph.add_conditional_edges(
        "rerun_compile",
        route_after_compile,
        {"rerun_precision": "rerun_precision", END: END},
    )
    graph.add_edge("rerun_precision", END)
    return graph.compile(checkpointer=checkpointer)
