from typing import Protocol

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
from platforms.ascendc_operator_platform.app.services.codegen import build_codegen_plan
from platforms.ascendc_operator_platform.app.services.interrupts import (
    build_platform_selection_interrupt,
)
from platforms.ascendc_operator_platform.app.services.design_builder import build_design_ir
from platforms.ascendc_operator_platform.app.services.spec_builder import (
    build_operator_spec,
)


class ProjectRenderer(Protocol):
    def render(self, state: OperatorJobState) -> OperatorJobState: ...


def build_generation_graph(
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

    graph = StateGraph(dict)
    runtime_enabled = all(provided_runtime_dependencies)
    hitl_enabled = checkpointer is not None

    platform_selection_map: dict[str, tuple[str, str]] = {
        "ascend950-regbase": ("ascend950", "regbase"),
        "ascend950-dag": ("ascend950", "dag"),
        "ascend910b-membase": ("ascend910b", "membase"),
    }
    supported_platform_pairs = set(platform_selection_map.values())

    def platform_selection_review(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        requested_pair = (state.request.target_soc, state.request.kernel_mode)
        if requested_pair in supported_platform_pairs or not hitl_enabled:
            return {"state": state}

        decision = interrupt(
            build_platform_selection_interrupt(state).model_dump(mode="json")
        )
        selected_option = decision.get("selected_option")
        if not selected_option:
            raise ValueError("Platform selection requires a selected_option decision.")

        try:
            target_soc, kernel_mode = platform_selection_map[selected_option]
        except KeyError as exc:
            raise ValueError(
                f"Unsupported platform selection: {selected_option}"
            ) from exc

        return {
            "state": state.model_copy(
                update={
                    "request": state.request.model_copy(
                        update={
                            "target_soc": target_soc,
                            "kernel_mode": kernel_mode,
                        }
                    )
                }
            )
        }

    def build_spec_node(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        return {
            "state": state.model_copy(
                update={
                    "operator_spec": build_operator_spec(state.request),
                    "status": JobStatus.READY_FOR_DESIGN,
                }
            )
        }

    def build_design_node(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        return {
            "state": state.model_copy(
                update={
                    "design_ir": build_design_ir(state.operator_spec),
                    "status": JobStatus.READY_FOR_IMPLEMENT,
                }
            )
        }

    def build_codegen_node(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        return {
            "state": state.model_copy(
                update={
                    "codegen_plan": build_codegen_plan(
                        state.design_ir, state.request.op_name
                    ),
                    "status": JobStatus.READY_FOR_COMPILE,
                }
            )
        }

    def render_project_node(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        rendered_state = renderer.render(state)
        return {"state": rendered_state}

    def compile_project_node(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        compile_result = compile_runner.run(state)
        compile_passed = compile_result.status == "passed"
        return {
            "state": state.model_copy(
                update={
                    "compile_report": compile_result.details,
                    "evidence": {
                        **state.evidence,
                        "compile": compile_result.details,
                    },
                    "quality": state.quality.model_copy(
                        update={"compile_passed": compile_passed}
                    ),
                    "status": (
                        JobStatus.READY_FOR_PRECISION
                        if compile_passed
                        else JobStatus.FAILED
                    ),
                }
            )
        }

    def precision_project_node(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        precision_result = precision_runner.run(state)
        precision_passed = precision_result.status == "passed"
        return {
            "state": state.model_copy(
                update={
                    "precision_report": precision_result.details,
                    "evidence": {
                        **state.evidence,
                        "precision": precision_result.details,
                    },
                    "quality": state.quality.model_copy(
                        update={"precision_passed": precision_passed}
                    ),
                    "status": (
                        JobStatus.SUCCEEDED if precision_passed else JobStatus.FAILED
                    ),
                }
            )
        }

    def route_after_compile(payload: dict) -> str:
        state: OperatorJobState = payload["state"]
        if state.status == JobStatus.READY_FOR_PRECISION:
            return "precision_project"
        return END

    graph.add_node("platform_selection_review", platform_selection_review)
    graph.add_node("build_spec", build_spec_node)
    graph.add_node("build_design", build_design_node)
    graph.add_node("build_codegen", build_codegen_node)
    if runtime_enabled:
        graph.add_node("render_project", render_project_node)
        graph.add_node("compile_project", compile_project_node)
        graph.add_node("precision_project", precision_project_node)
    graph.set_entry_point("platform_selection_review")
    graph.add_edge("platform_selection_review", "build_spec")
    graph.add_edge("build_spec", "build_design")
    graph.add_edge("build_design", "build_codegen")
    if runtime_enabled:
        graph.add_edge("build_codegen", "render_project")
        graph.add_edge("render_project", "compile_project")
        graph.add_conditional_edges(
            "compile_project",
            route_after_compile,
            {"precision_project": "precision_project", END: END},
        )
        graph.add_edge("precision_project", END)
    else:
        graph.add_edge("build_codegen", END)
    return graph.compile(checkpointer=checkpointer)
