from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.runners.base import RunnerResult
from platforms.ascendc_operator_platform.app.workflows.generation import (
    build_generation_graph,
)


class FakeRenderer:
    def render(self, state: OperatorJobState) -> OperatorJobState:
        return state.model_copy(
            update={"workspace_dir": "/tmp/demo", "rendered_files": ["spec.json"]}
        )


class PassingCompileRunner:
    def run(self, state: OperatorJobState) -> RunnerResult:
        return RunnerResult(
            status="passed",
            details={"compile": {"compile_status": "success"}},
        )


class PassingPrecisionRunner:
    def run(self, state: OperatorJobState) -> RunnerResult:
        return RunnerResult(status="passed", details={"success": True})


class FailingCompileRunner:
    def run(self, state: OperatorJobState) -> RunnerResult:
        return RunnerResult(
            status="failed",
            details={"compile": {"compile_status": "failed"}},
        )


class TrackingPrecisionRunner:
    def __init__(self):
        self.called = False

    def run(self, state: OperatorJobState) -> RunnerResult:
        self.called = True
        return RunnerResult(status="passed", details={"success": True})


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


def test_generation_graph_runs_render_compile_and_precision():
    graph = build_generation_graph(
        renderer=FakeRenderer(),
        compile_runner=PassingCompileRunner(),
        precision_runner=PassingPrecisionRunner(),
    )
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

    final_state = graph.invoke({"state": state})["state"]

    assert final_state.workspace_dir == "/tmp/demo"
    assert final_state.quality.compile_passed is True
    assert final_state.quality.precision_passed is True
    assert final_state.status == JobStatus.SUCCEEDED


def test_generation_graph_requires_all_runtime_dependencies():
    with pytest.raises(
        ValueError, match="renderer, compile_runner, and precision_runner"
    ):
        build_generation_graph(renderer=FakeRenderer())


def test_generation_graph_stops_after_failed_compile():
    precision_runner = TrackingPrecisionRunner()
    graph = build_generation_graph(
        renderer=FakeRenderer(),
        compile_runner=FailingCompileRunner(),
        precision_runner=precision_runner,
    )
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

    final_state = graph.invoke({"state": state})["state"]

    assert precision_runner.called is False
    assert final_state.quality.compile_passed is False
    assert final_state.quality.precision_passed is False
    assert final_state.status == JobStatus.FAILED
