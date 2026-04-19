from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RunnerResult:
    status: str
    details: dict[str, object]


class CompileRunner(Protocol):
    def run(self, job_id: str) -> RunnerResult: ...


class PrecisionRunner(Protocol):
    def run(self, job_id: str) -> RunnerResult: ...
