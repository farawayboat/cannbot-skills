from platforms.ascendc_operator_platform.app.models.operator_spec import OperatorSpec
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec


def build_operator_spec(request: RequestSpec) -> OperatorSpec:
    return OperatorSpec(
        op_name=request.op_name,
        op_family="elementwise",
        dtype_matrix={"inputs": ["fp16"], "outputs": ["fp16"], "accum": "fp32"},
        platform_constraints={
            "target_soc": request.target_soc,
            "kernel_mode": request.kernel_mode,
        },
        numerical_contract={"mode": "default"},
        test_contract={"required_cases": ["smoke"]},
    )
