from platforms.ascendc_operator_platform.app.runners.base import RunnerResult
from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState


class FakePrecisionRunner:
    def run(self, state: OperatorJobState) -> RunnerResult:
        return RunnerResult(
            status="passed",
            details={"job_id": state.job_id, "status": "passed"},
            stdout="",
            stderr="",
            returncode=0,
            artifacts=[],
        )
