from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import platforms.ascendc_operator_platform.app.runners.compile_runner as compile_runner_module
import platforms.ascendc_operator_platform.app.runners.precision_runner as precision_runner_module
from platforms.ascendc_operator_platform.app.models.codegen_plan import CodegenPlan
from platforms.ascendc_operator_platform.app.models.design_ir import DesignIR
from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.operator_spec import OperatorSpec
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.runners.base import RunnerResult
from platforms.ascendc_operator_platform.app.workflows.repair import build_repair_graph


def make_state() -> OperatorJobState:
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.READY_FOR_COMPILE,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        operator_spec=OperatorSpec(
            op_name="demo",
            op_family="elementwise",
            dtype_matrix={"inputs": ["fp16"], "outputs": ["fp16"], "accum": "fp32"},
            platform_constraints={"kernel_mode": "regbase"},
            numerical_contract={},
            test_contract={},
        ),
        design_ir=DesignIR(
            compute_pattern="elementwise",
            tiling_strategy={"mode": "full_load"},
            memory_plan={},
            pipeline_plan={},
            api_plan={},
            kernel_layout={},
            reference_bindings=[],
            risk_points=[],
        ),
        codegen_plan=CodegenPlan(file_plan=["demo.cpp"]),
    )
    state.evidence["compile"] = {"status": "failed", "stderr": "undefined symbol"}
    return state


def test_repair_graph_fixes_compile_failure_and_runs_precision():
    graph = build_repair_graph()
    result = graph.invoke({"state": make_state()})
    final_state = result["state"]

    assert final_state.attempt_count == 1
    assert final_state.quality.compile_passed is True
    assert final_state.quality.precision_passed is True
    assert final_state.status == JobStatus.SUCCEEDED
    assert final_state.workspace_dir is None


def test_repair_graph_passes_state_to_runners(monkeypatch):
    seen = {}

    def fake_compile_run(self, state):
        assert isinstance(state, OperatorJobState)
        seen["compile"] = state.job_id
        return compile_runner_module.RunnerResult(
            status="passed",
            details={"job_id": state.job_id, "status": "passed"},
        )

    def fake_precision_run(self, state):
        assert isinstance(state, OperatorJobState)
        seen["precision"] = state.job_id
        return precision_runner_module.RunnerResult(
            status="passed",
            details={"job_id": state.job_id, "status": "passed"},
        )

    monkeypatch.setattr(compile_runner_module.FakeCompileRunner, "run", fake_compile_run)
    monkeypatch.setattr(precision_runner_module.FakePrecisionRunner, "run", fake_precision_run)

    graph = build_repair_graph()
    final_state = graph.invoke({"state": make_state()})["state"]

    assert seen == {"compile": "job-001", "precision": "job-001"}
    assert final_state.status == JobStatus.SUCCEEDED


class FakeRenderer:
    def render(self, state: OperatorJobState) -> OperatorJobState:
        return state.model_copy(
            update={
                "workspace_dir": f"/tmp/{state.job_id}",
                "rendered_files": ["project/demo.cpp"],
            }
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
            details={
                "compile": {
                    "compile_status": "failed",
                    "errors": [{"message": "undefined symbol"}],
                }
            },
        )


def test_repair_graph_retries_after_compile_failure():
    graph = build_repair_graph(
        renderer=FakeRenderer(),
        compile_runner=PassingCompileRunner(),
        precision_runner=PassingPrecisionRunner(),
    )
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.FAILED,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        last_failure_code="BUILD_LINK_ERROR",
        attempt_count=0,
    )

    final_state = graph.invoke({"state": state})["state"]

    assert final_state.attempt_count == 1
    assert final_state.status == JobStatus.SUCCEEDED
    assert final_state.quality.compile_passed is True
    assert final_state.quality.precision_passed is True
    assert final_state.workspace_dir == "/tmp/job-001"


def test_repair_graph_stops_before_precision_when_compile_still_fails():
    graph = build_repair_graph(
        renderer=FakeRenderer(),
        compile_runner=FailingCompileRunner(),
        precision_runner=PassingPrecisionRunner(),
    )
    state = make_state().model_copy(
        update={"status": JobStatus.FAILED, "last_failure_code": "BUILD_LINK_ERROR"}
    )

    final_state = graph.invoke({"state": state})["state"]

    assert final_state.attempt_count == 1
    assert final_state.status == JobStatus.FAILED
    assert final_state.quality.compile_passed is False
    assert final_state.quality.precision_passed is False
    assert final_state.last_failure_code == "BUILD_LINK_ERROR"
    assert final_state.precision_report is None


def test_repair_graph_compile_failure_clears_stale_precision_state():
    graph = build_repair_graph(
        renderer=FakeRenderer(),
        compile_runner=FailingCompileRunner(),
        precision_runner=PassingPrecisionRunner(),
    )
    state = make_state().model_copy(
        update={
            "status": JobStatus.FAILED,
            "last_failure_code": "BUILD_LINK_ERROR",
            "quality": make_state().quality.model_copy(update={"precision_passed": True}),
            "precision_report": {"success": True, "stale": True},
            "evidence": {
                **make_state().evidence,
                "precision": {"success": True, "stale": True},
            },
        }
    )

    final_state = graph.invoke({"state": state})["state"]

    assert final_state.status == JobStatus.FAILED
    assert final_state.quality.precision_passed is False
    assert final_state.precision_report is None
    assert "precision" not in final_state.evidence
