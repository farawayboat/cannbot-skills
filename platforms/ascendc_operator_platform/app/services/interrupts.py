from platforms.ascendc_operator_platform.app.models.hitl import (
    InterruptEnvelope,
    InterruptOption,
)
from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState


def build_platform_selection_interrupt(
    state: OperatorJobState,
) -> InterruptEnvelope:
    return InterruptEnvelope(
        interrupt_type="platform_selection",
        job_id=state.job_id,
        title="Select target platform",
        message="Choose the execution platform before generation continues.",
        options=[
            InterruptOption(id="ascend950-regbase", label="Ascend950 RegBase"),
            InterruptOption(id="ascend950-dag", label="Ascend950 DAG"),
            InterruptOption(id="ascend910b-membase", label="Ascend910B MemBase"),
        ],
        context={"op_name": state.request.op_name},
    )
