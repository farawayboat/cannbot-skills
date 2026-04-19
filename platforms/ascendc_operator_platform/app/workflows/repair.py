from langgraph.graph import END, StateGraph

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.runners.compile_runner import (
    FakeCompileRunner,
)
from platforms.ascendc_operator_platform.app.runners.precision_runner import (
    FakePrecisionRunner,
)


def build_repair_graph():
    compile_runner = FakeCompileRunner()
    precision_runner = FakePrecisionRunner()
    graph = StateGraph(dict)

    def repair_compile(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        compile_result = compile_runner.run(state.job_id)
        return {
            "state": state.model_copy(
                update={
                    "evidence": {
                        **state.evidence,
                        "compile": compile_result.details,
                    },
                    "quality": state.quality.model_copy(update={"compile_passed": True}),
                    "status": JobStatus.READY_FOR_PRECISION,
                }
            )
        }

    def repair_precision(payload: dict) -> dict:
        state: OperatorJobState = payload["state"]
        precision_result = precision_runner.run(state.job_id)
        return {
            "state": state.model_copy(
                update={
                    "evidence": {
                        **state.evidence,
                        "precision": precision_result.details,
                    },
                    "quality": state.quality.model_copy(update={"precision_passed": True}),
                    "status": JobStatus.SUCCEEDED,
                }
            )
        }

    graph.add_node("repair_compile", repair_compile)
    graph.add_node("repair_precision", repair_precision)
    graph.set_entry_point("repair_compile")
    graph.add_edge("repair_compile", "repair_precision")
    graph.add_edge("repair_precision", END)
    return graph.compile()
