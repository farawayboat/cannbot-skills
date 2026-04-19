from platforms.ascendc_operator_platform.app.runners.base import RunnerResult


class FakePrecisionRunner:
    def run(self, job_id: str) -> RunnerResult:
        return RunnerResult(status="passed", details={"job_id": job_id, "status": "passed"})
