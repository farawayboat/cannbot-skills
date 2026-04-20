from dataclasses import dataclass, field
from typing import Protocol

from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState


@dataclass(frozen=True)
class RunnerResult:
    status: str
    details: dict[str, object]
    stdout: str = ""
    stderr: str = ""
    returncode: int = 0
    artifacts: list[str] = field(default_factory=list)


class CompileRunner(Protocol):
    def run(self, state: OperatorJobState) -> RunnerResult: ...


class PrecisionRunner(Protocol):
    def run(self, state: OperatorJobState) -> RunnerResult: ...


class BenchmarkRunner(Protocol):
    def run(
        self, state: OperatorJobState, *, candidate_id: str, profile: str
    ) -> RunnerResult: ...
