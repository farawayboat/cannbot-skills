from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.failures import FailureCode
from platforms.ascendc_operator_platform.app.models.codegen_plan import CodegenPlan
from platforms.ascendc_operator_platform.app.models.design_ir import DesignIR
from platforms.ascendc_operator_platform.app.models.job_state import (
    JobBudget,
    JobQuality,
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.operator_spec import OperatorSpec
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec


def test_request_spec_normalizes_priority_profile():
    spec = RequestSpec(
        op_name="rmsnorm_dynamic_mx_quant",
        goal_type="create",
        target_soc="ascend950",
        kernel_mode="regbase",
        math_definition="y = rmsnorm(x) |> quantize()",
        priority_profile=["compile", "precision", "perf"],
    )

    assert spec.priority_profile == ("compile", "precision", "perf")


def test_operator_job_state_holds_phase_artifacts():
    request = RequestSpec(
        op_name="demo_op",
        goal_type="create",
        target_soc="ascend950",
        kernel_mode="regbase",
        math_definition="y=x",
    )
    operator = OperatorSpec(
        op_name="demo_op",
        op_family="elementwise",
        dtype_matrix={"inputs": ["fp16"], "outputs": ["fp16"], "accum": "fp32"},
        shape_semantics={"rank": 2},
        numerical_contract={"tolerance": "1e-3"},
        platform_constraints={"kernel_mode": "regbase"},
        test_contract={"required_cases": ["smoke"]},
    )
    design = DesignIR(
        compute_pattern="elementwise",
        tiling_strategy={"mode": "full_load"},
        memory_plan={"ub_buffers": 1},
        pipeline_plan={"stages": ["copy_in", "compute", "copy_out"]},
        api_plan={"allowed": ["Add"]},
        kernel_layout={"files": ["demo_op_apt.cpp"]},
        reference_bindings=[],
        risk_points=[],
    )
    codegen = CodegenPlan(
        file_plan=["demo_op_apt.cpp"],
        symbol_plan={"kernel": "DemoOp"},
        template_selection={"kernel": "regbase_elementwise"},
        patch_units=["kernel_body"],
        verification_hooks=["post_implement"],
    )

    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.READY_FOR_COMPILE,
        request=request,
        operator_spec=operator,
        design_ir=design,
        codegen_plan=codegen,
        budgets=JobBudget(max_repairs=3, max_candidates=2),
        quality=JobQuality(),
    )

    assert state.request.op_name == "demo_op"
    assert state.design_ir.compute_pattern == "elementwise"
    assert state.codegen_plan.file_plan == ["demo_op_apt.cpp"]


def test_operator_job_state_tracks_workspace_and_failure_reports():
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.INTAKE,
        request=RequestSpec(
            op_name="demo_op",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
    )

    assert state.workspace_dir is None
    assert state.rendered_files == []
    assert state.last_failure_code is None
    assert state.attempt_count == 0
    assert state.compile_report is None
    assert state.precision_report is None


def test_failure_code_includes_precision_and_compile_classes():
    assert FailureCode.API_ILLEGAL.value == "API_ILLEGAL"
    assert (
        FailureCode.PRECISION_ACCUMULATION_ERROR.value
        == "PRECISION_ACCUMULATION_ERROR"
    )
