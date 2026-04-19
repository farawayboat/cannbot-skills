from platforms.ascendc_operator_platform.app.models.design_ir import DesignIR
from platforms.ascendc_operator_platform.app.models.operator_spec import OperatorSpec
from platforms.ascendc_operator_platform.app.services.reference_retrieval import (
    retrieve_reference_bindings,
)


def build_design_ir(operator_spec: OperatorSpec) -> DesignIR:
    return DesignIR(
        compute_pattern=operator_spec.op_family,
        tiling_strategy={"mode": "full_load"},
        memory_plan={"ub_buffers": 1},
        pipeline_plan={"stages": ["copy_in", "compute", "copy_out"]},
        api_plan={"allowed": ["Add"]},
        kernel_layout={"files": [f"{operator_spec.op_name}_apt.cpp"]},
        reference_bindings=retrieve_reference_bindings(operator_spec),
        risk_points=[],
    )
