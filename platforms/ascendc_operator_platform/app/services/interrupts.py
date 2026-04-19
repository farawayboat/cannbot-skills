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


def build_repair_budget_interrupt(state: OperatorJobState) -> InterruptEnvelope:
    return InterruptEnvelope(
        interrupt_type="repair_budget_review",
        job_id=state.job_id,
        title="Repair budget exhausted",
        message="Repair attempts reached the configured budget. Review before continuing.",
        options=[
            InterruptOption(id="continue", label="Continue repair"),
            InterruptOption(id="stop", label="Stop repair"),
        ],
        context={
            "op_name": state.request.op_name,
            "attempt_count": state.attempt_count,
            "max_repairs": state.budgets.max_repairs,
            "last_failure_code": state.last_failure_code,
        },
    )


def build_large_change_interrupt(state: OperatorJobState) -> InterruptEnvelope:
    return InterruptEnvelope(
        interrupt_type="large_change_review",
        job_id=state.job_id,
        title="Large change approval required",
        message="The repair requires a large change. Approve before continuing.",
        options=[
            InterruptOption(id="approve", label="Approve change"),
            InterruptOption(id="reject", label="Reject change"),
        ],
        context={
            "op_name": state.request.op_name,
            "review_flags": state.review_flags,
            "last_failure_code": state.last_failure_code,
        },
    )
