from platforms.ascendc_operator_platform.app.models.codegen_plan import CodegenPlan
from platforms.ascendc_operator_platform.app.models.design_ir import DesignIR


def build_codegen_plan(design_ir: DesignIR, op_name: str) -> CodegenPlan:
    return CodegenPlan(
        file_plan=[f"{op_name}_apt.cpp"],
        symbol_plan={"kernel": op_name.title().replace("_", "")},
        template_selection={"kernel": "regbase_elementwise"},
        patch_units=["kernel_body"],
        verification_hooks=["post_implement", "post_compile"],
    )
