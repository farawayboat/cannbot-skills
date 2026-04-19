from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.failures import FailureCode
from platforms.ascendc_operator_platform.app.gates.service import GateService
from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec


def make_state() -> OperatorJobState:
    return OperatorJobState(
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


def test_post_spec_gate_fails_when_operator_spec_missing():
    service = GateService()
    result = service.evaluate("post_spec", make_state())

    assert result.passed is False
    assert result.failures == [FailureCode.SPEC_MISSING_CONSTRAINT]


def test_post_compile_gate_passes_when_compile_evidence_present():
    state = make_state()
    state.evidence["compile"] = {"status": "passed"}
    service = GateService()

    result = service.evaluate("post_compile", state)

    assert result.passed is True
    assert result.failures == []
