from langgraph.graph import END, StateGraph

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.services.codegen import build_codegen_plan
from platforms.ascendc_operator_platform.app.services.design_builder import build_design_ir
from platforms.ascendc_operator_platform.app.services.spec_builder import (
    build_operator_spec,
)


def build_generation_graph():
    graph = StateGraph(dict)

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

    graph.add_node("build_spec", build_spec_node)
    graph.add_node("build_design", build_design_node)
    graph.add_node("build_codegen", build_codegen_node)
    graph.set_entry_point("build_spec")
    graph.add_edge("build_spec", "build_design")
    graph.add_edge("build_design", "build_codegen")
    graph.add_edge("build_codegen", END)
    return graph.compile()
