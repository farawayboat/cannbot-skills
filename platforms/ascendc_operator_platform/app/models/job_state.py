from enum import Enum

from pydantic import BaseModel, Field

from .codegen_plan import CodegenPlan
from .design_ir import DesignIR
from .operator_spec import OperatorSpec
from .request_spec import RequestSpec


class JobStatus(str, Enum):
    INTAKE = "INTAKE"
    READY_FOR_DESIGN = "READY_FOR_DESIGN"
    READY_FOR_IMPLEMENT = "READY_FOR_IMPLEMENT"
    READY_FOR_COMPILE = "READY_FOR_COMPILE"
    READY_FOR_PRECISION = "READY_FOR_PRECISION"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class JobBudget(BaseModel):
    max_repairs: int = 3
    max_candidates: int = 3


class JobQuality(BaseModel):
    compile_passed: bool = False
    precision_passed: bool = False
    perf_grade: str | None = None


class OperatorJobState(BaseModel):
    job_id: str
    session_id: str
    status: JobStatus
    request: RequestSpec
    workspace_dir: str | None = None
    rendered_files: list[str] = Field(default_factory=list)
    last_failure_code: str | None = None
    attempt_count: int = 0
    compile_report: dict[str, object] | None = None
    precision_report: dict[str, object] | None = None
    operator_spec: OperatorSpec | None = None
    design_ir: DesignIR | None = None
    codegen_plan: CodegenPlan | None = None
    budgets: JobBudget = Field(default_factory=JobBudget)
    quality: JobQuality = Field(default_factory=JobQuality)
    tuning_candidates: list[str] = Field(default_factory=list)
    best_candidate_id: str | None = None
    selected_candidate_id: str | None = None
    tuning_status: str | None = None
    evidence: dict[str, object] = Field(default_factory=dict)
    review_flags: list[str] = Field(default_factory=list)
    cancel_requested: bool = False

    def runtime_status_summary(self, *, is_paused: bool = False) -> str:
        summary = "PAUSED" if is_paused else self.status.value
        if self.cancel_requested:
            return f"{summary}_CANCEL_REQUESTED"
        return summary
