from pydantic import BaseModel, Field


class BenchmarkSummary(BaseModel):
    iterations: int
    warmup_iterations: int
    latency_ms_median: float
    latency_ms_mean: float
    latency_ms_p95: float
    samples: list[float] = Field(default_factory=list)
    benchmark_passed: bool
    failure_reason: str | None = None


class TuningCandidate(BaseModel):
    candidate_id: str
    parent_job_id: str
    profile: str
    workspace_dir: str
    status: str
    design_patch: dict[str, object] = Field(default_factory=dict)
    codegen_patch: dict[str, object] = Field(default_factory=dict)
    compile_passed: bool = False
    precision_passed: bool = False
    benchmark_summary: BenchmarkSummary
    rank: int


class TuningResult(BaseModel):
    job_id: str
    candidate_ids: list[str] = Field(default_factory=list)
    ranked_candidates: list[str] = Field(default_factory=list)
    best_candidate_id: str | None = None
    selection_required: bool = False
    selected_candidate_id: str | None = None
    tuning_status: str | None = None
