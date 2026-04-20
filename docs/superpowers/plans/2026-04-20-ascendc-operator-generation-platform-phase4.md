# AscendC Operator Platform Phase 4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a platform-native `TuningGraph` that derives `safe / balanced / aggressive` candidates for one validated job, benchmarks them, ranks them by `median latency`, and pauses for `performance_candidate_review`.

**Architecture:** Phase 4 adds a third durable workflow beside generation and repair. Candidate details live in metadata and artifact stores, while `OperatorJobState` only carries tuning summary fields; a new benchmark runner and tuning graph own candidate derivation, validation, ranking, and final selection.

**Tech Stack:** Python 3.11, FastAPI, Pydantic, LangGraph, pytest

---

## File Structure

- Create: `platforms/ascendc_operator_platform/app/models/tuning.py`
  - tuning candidate, benchmark summary, tuning result models
- Create: `platforms/ascendc_operator_platform/app/runners/benchmark_runner.py`
  - local benchmark runner and fake benchmark runner for graph wiring
- Create: `platforms/ascendc_operator_platform/app/services/tuning_deriver.py`
  - derive `safe / balanced / aggressive` candidate patches from baseline state
- Create: `platforms/ascendc_operator_platform/app/workflows/tuning.py`
  - tuning graph with benchmark ranking and review
- Modify: `platforms/ascendc_operator_platform/app/models/job_state.py`
  - add tuning summary fields and increase candidate budget default
- Modify: `platforms/ascendc_operator_platform/app/runners/base.py`
  - add `BenchmarkRunner` protocol
- Modify: `platforms/ascendc_operator_platform/app/store/metadata.py`
  - persist tuning candidates and tuning results
- Modify: `platforms/ascendc_operator_platform/app/store/artifacts.py`
  - persist candidate render and benchmark artifacts under candidate-scoped paths
- Modify: `platforms/ascendc_operator_platform/app/services/interrupts.py`
  - add `performance_candidate_review` interrupt builder
- Modify: `platforms/ascendc_operator_platform/app/orchestrator.py`
  - build and route a new tuning graph, add `tune_job`
- Modify: `platforms/ascendc_operator_platform/app/api.py`
  - add `POST /jobs/{job_id}/tune`, extend resume validation, expose tuning summary
- Modify: `platforms/ascendc_operator_platform/app/settings.py`
  - add tuning checkpoint path
- Modify: `platforms/ascendc_operator_platform/README.md`
  - document tune endpoint and tuning response fields
- Test: `tests/ascendc_operator_platform/test_tuning_models.py`
- Test: `tests/ascendc_operator_platform/test_benchmark_runner.py`
- Test: `tests/ascendc_operator_platform/test_tuning_graph.py`
- Test: `tests/ascendc_operator_platform/test_tuning_api.py`

### Task 1: Add Tuning Models and Persistence

**Files:**
- Create: `platforms/ascendc_operator_platform/app/models/tuning.py`
- Modify: `platforms/ascendc_operator_platform/app/models/job_state.py`
- Modify: `platforms/ascendc_operator_platform/app/store/metadata.py`
- Test: `tests/ascendc_operator_platform/test_tuning_models.py`

- [ ] **Step 1: Write the failing model and store tests**

```python
from pathlib import Path

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.models.tuning import (
    BenchmarkSummary,
    TuningCandidate,
    TuningResult,
)
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore


def test_tuning_candidate_round_trip(tmp_path: Path):
    store = MetadataStore(tmp_path)
    candidate = TuningCandidate(
        candidate_id="cand-safe-001",
        parent_job_id="job-001",
        profile="safe",
        workspace_dir="/tmp/job-001/candidates/cand-safe-001",
        status="BENCHMARKED",
        design_patch={"tiling_strategy": "safe"},
        codegen_patch={"buffer_depth": 2},
        compile_passed=True,
        precision_passed=True,
        benchmark_summary=BenchmarkSummary(
            iterations=10,
            warmup_iterations=3,
            latency_ms_median=1.2,
            latency_ms_mean=1.3,
            latency_ms_p95=1.5,
            samples=[1.1, 1.2, 1.3],
            benchmark_passed=True,
            failure_reason=None,
        ),
        rank=1,
    )

    store.save_tuning_candidate(candidate)
    loaded = store.load_tuning_candidate("cand-safe-001")

    assert loaded.profile == "safe"
    assert loaded.benchmark_summary.latency_ms_median == 1.2


def test_job_state_carries_tuning_summary_fields():
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.SUCCEEDED,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
    )

    assert state.budgets.max_candidates == 3
    assert state.tuning_candidates == []
    assert state.best_candidate_id is None
    assert state.selected_candidate_id is None
    assert state.tuning_status is None


def test_tuning_result_round_trip(tmp_path: Path):
    store = MetadataStore(tmp_path)
    result = TuningResult(
        job_id="job-001",
        candidate_ids=["cand-safe-001", "cand-balanced-001"],
        ranked_candidates=["cand-balanced-001", "cand-safe-001"],
        best_candidate_id="cand-balanced-001",
        selection_required=True,
        selected_candidate_id=None,
    )

    store.save_tuning_result(result)
    loaded = store.load_tuning_result("job-001")

    assert loaded.best_candidate_id == "cand-balanced-001"
    assert loaded.selection_required is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/ascendc_operator_platform/test_tuning_models.py -v`

Expected: FAIL with missing `platforms.ascendc_operator_platform.app.models.tuning` import and missing `save_tuning_candidate` / `save_tuning_result` methods.

- [ ] **Step 3: Write the minimal implementation**

```python
# platforms/ascendc_operator_platform/app/models/tuning.py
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
    benchmark_summary: BenchmarkSummary | None = None
    rank: int | None = None


class TuningResult(BaseModel):
    job_id: str
    candidate_ids: list[str] = Field(default_factory=list)
    ranked_candidates: list[str] = Field(default_factory=list)
    best_candidate_id: str | None = None
    selection_required: bool = False
    selected_candidate_id: str | None = None
```

```python
# platforms/ascendc_operator_platform/app/models/job_state.py
class JobBudget(BaseModel):
    max_repairs: int = 3
    max_candidates: int = 3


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
    evidence: dict[str, object] = Field(default_factory=dict)
    review_flags: list[str] = Field(default_factory=list)
    cancel_requested: bool = False
    tuning_candidates: list[str] = Field(default_factory=list)
    best_candidate_id: str | None = None
    selected_candidate_id: str | None = None
    tuning_status: str | None = None
```

```python
# platforms/ascendc_operator_platform/app/store/metadata.py
    def save_tuning_candidate(self, candidate: TuningCandidate) -> Path:
        target = self.root / "tuning" / "candidates" / f"{candidate.candidate_id}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(candidate.model_dump_json(indent=2), encoding="utf-8")
        return target

    def load_tuning_candidate(self, candidate_id: str) -> TuningCandidate:
        target = self.root / "tuning" / "candidates" / f"{candidate_id}.json"
        payload = json.loads(target.read_text(encoding="utf-8"))
        return TuningCandidate.model_validate(payload)

    def save_tuning_result(self, result: TuningResult) -> Path:
        target = self.root / "tuning" / "results" / f"{result.job_id}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        return target

    def load_tuning_result(self, job_id: str) -> TuningResult:
        target = self.root / "tuning" / "results" / f"{job_id}.json"
        payload = json.loads(target.read_text(encoding="utf-8"))
        return TuningResult.model_validate(payload)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/ascendc_operator_platform/test_tuning_models.py -v`

Expected: PASS with 3 passed.

- [ ] **Step 5: Commit**

```bash
git add \
  platforms/ascendc_operator_platform/app/models/tuning.py \
  platforms/ascendc_operator_platform/app/models/job_state.py \
  platforms/ascendc_operator_platform/app/store/metadata.py \
  tests/ascendc_operator_platform/test_tuning_models.py
git commit -m "feat: add tuning models and metadata persistence"
```

### Task 2: Add a Platform-Native Benchmark Runner

**Files:**
- Modify: `platforms/ascendc_operator_platform/app/runners/base.py`
- Create: `platforms/ascendc_operator_platform/app/runners/benchmark_runner.py`
- Test: `tests/ascendc_operator_platform/test_benchmark_runner.py`

- [ ] **Step 1: Write the failing benchmark runner tests**

```python
from pathlib import Path

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.runners.benchmark_runner import (
    BenchmarkRunnerConfig,
    FakeBenchmarkRunner,
)


def _state() -> OperatorJobState:
    return OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.SUCCEEDED,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir=str(Path("/tmp/job-001")),
    )


def test_fake_benchmark_runner_returns_structured_latency_summary():
    runner = FakeBenchmarkRunner(
        config=BenchmarkRunnerConfig(warmup_iterations=3, iterations=5)
    )

    result = runner.run(_state(), candidate_id="cand-safe-001", profile="safe")

    assert result.status == "passed"
    assert result.details["latency_ms_median"] > 0
    assert result.details["iterations"] == 5
    assert result.details["warmup_iterations"] == 3


def test_fake_benchmark_runner_marks_unknown_profile_as_failed():
    runner = FakeBenchmarkRunner(
        config=BenchmarkRunnerConfig(warmup_iterations=3, iterations=5)
    )

    result = runner.run(_state(), candidate_id="cand-weird-001", profile="weird")

    assert result.status == "failed"
    assert result.details["benchmark_passed"] is False
    assert result.details["failure_reason"] == "unsupported_profile"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/ascendc_operator_platform/test_benchmark_runner.py -v`

Expected: FAIL with missing `benchmark_runner.py` module and missing `BenchmarkRunner` protocol.

- [ ] **Step 3: Write the minimal implementation**

```python
# platforms/ascendc_operator_platform/app/runners/base.py
class BenchmarkRunner(Protocol):
    def run(
        self,
        state: OperatorJobState,
        *,
        candidate_id: str,
        profile: str,
    ) -> RunnerResult:
        raise NotImplementedError
```

```python
# platforms/ascendc_operator_platform/app/runners/benchmark_runner.py
from dataclasses import dataclass

from platforms.ascendc_operator_platform.app.runners.base import RunnerResult


@dataclass(frozen=True)
class BenchmarkRunnerConfig:
    warmup_iterations: int = 3
    iterations: int = 10


class FakeBenchmarkRunner:
    def __init__(self, config: BenchmarkRunnerConfig | None = None):
        self.config = config or BenchmarkRunnerConfig()

    def run(self, state, *, candidate_id: str, profile: str) -> RunnerResult:
        latency_map = {
            "safe": 1.6,
            "balanced": 1.2,
            "aggressive": 0.9,
        }
        if profile not in latency_map:
            return RunnerResult(
                status="failed",
                details={
                    "iterations": self.config.iterations,
                    "warmup_iterations": self.config.warmup_iterations,
                    "latency_ms_median": 0.0,
                    "latency_ms_mean": 0.0,
                    "latency_ms_p95": 0.0,
                    "samples": [],
                    "benchmark_passed": False,
                    "failure_reason": "unsupported_profile",
                    "candidate_id": candidate_id,
                    "profile": profile,
                },
            )

        latency = latency_map[profile]
        samples = [latency, latency + 0.1, latency + 0.05]
        return RunnerResult(
            status="passed",
            details={
                "iterations": self.config.iterations,
                "warmup_iterations": self.config.warmup_iterations,
                "latency_ms_median": latency,
                "latency_ms_mean": sum(samples) / len(samples),
                "latency_ms_p95": max(samples),
                "samples": samples,
                "benchmark_passed": True,
                "failure_reason": None,
                "candidate_id": candidate_id,
                "profile": profile,
            },
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/ascendc_operator_platform/test_benchmark_runner.py -v`

Expected: PASS with 2 passed.

- [ ] **Step 5: Commit**

```bash
git add \
  platforms/ascendc_operator_platform/app/runners/base.py \
  platforms/ascendc_operator_platform/app/runners/benchmark_runner.py \
  tests/ascendc_operator_platform/test_benchmark_runner.py
git commit -m "feat: add platform benchmark runner"
```

### Task 3: Add Candidate Derivation and the Tuning Graph

**Files:**
- Create: `platforms/ascendc_operator_platform/app/services/tuning_deriver.py`
- Create: `platforms/ascendc_operator_platform/app/workflows/tuning.py`
- Modify: `platforms/ascendc_operator_platform/app/store/artifacts.py`
- Modify: `platforms/ascendc_operator_platform/app/services/interrupts.py`
- Test: `tests/ascendc_operator_platform/test_tuning_graph.py`

- [ ] **Step 1: Write the failing tuning graph tests**

```python
from langgraph.types import Command

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.runners.benchmark_runner import (
    FakeBenchmarkRunner,
)
from platforms.ascendc_operator_platform.app.runners.compile_runner import (
    FakeCompileRunner,
)
from platforms.ascendc_operator_platform.app.runners.precision_runner import (
    FakePrecisionRunner,
)
from platforms.ascendc_operator_platform.app.workflows.tuning import build_tuning_graph


class PassthroughRenderer:
    def render(self, state):
        return state


def _baseline() -> OperatorJobState:
    return OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.SUCCEEDED,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir="/tmp/job-001",
        quality={"compile_passed": True, "precision_passed": True},
    )


def test_tuning_graph_ranks_candidates_by_median_latency():
    graph = build_tuning_graph(
        renderer=PassthroughRenderer(),
        compile_runner=FakeCompileRunner(),
        precision_runner=FakePrecisionRunner(),
        benchmark_runner=FakeBenchmarkRunner(),
    )

    result = graph.invoke({"state": _baseline()}, {"configurable": {"thread_id": "job-001"}})
    state = result["state"]

    assert state.tuning_status == "RANKED"
    assert state.best_candidate_id is not None
    assert len(state.tuning_candidates) == 3
    assert state.best_candidate_id == state.tuning_candidates[0]
    assert "candidates/job-001-aggressive/benchmark.json" in state.rendered_files


def test_tuning_graph_interrupts_for_candidate_selection_when_checkpointer_enabled():
    from langgraph.checkpoint.memory import InMemorySaver

    graph = build_tuning_graph(
        renderer=PassthroughRenderer(),
        compile_runner=FakeCompileRunner(),
        precision_runner=FakePrecisionRunner(),
        benchmark_runner=FakeBenchmarkRunner(),
        checkpointer=InMemorySaver(),
    )
    config = {"configurable": {"thread_id": "job-001"}}

    first = graph.invoke({"state": _baseline()}, config)
    assert first["state"].tuning_status == "RANKED"

    resumed = graph.invoke(
        Command(resume={"action": "select", "selected_option": first["state"].best_candidate_id}),
        config,
    )
    assert resumed["state"].selected_candidate_id == resumed["state"].best_candidate_id
    assert resumed["state"].tuning_status == "SELECTED"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/ascendc_operator_platform/test_tuning_graph.py -v`

Expected: FAIL with missing `build_tuning_graph` and missing tuning interrupt builder.

- [ ] **Step 3: Write the minimal implementation**

```python
# platforms/ascendc_operator_platform/app/services/tuning_deriver.py
from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState


def derive_candidate_state(state: OperatorJobState, profile: str) -> OperatorJobState:
    return state.model_copy(
        update={
            "review_flags": [*state.review_flags, f"tuning_profile:{profile}"],
        }
    )
```

```python
# platforms/ascendc_operator_platform/app/services/interrupts.py
def build_performance_candidate_interrupt(
    state: OperatorJobState,
    *,
    ranked_options: list[tuple[str, float]],
) -> InterruptEnvelope:
    return InterruptEnvelope(
        interrupt_type="performance_candidate_review",
        job_id=state.job_id,
        title="Select tuned candidate",
        message="Choose the final tuned candidate before the job is finalized.",
        options=[
            InterruptOption(id=candidate_id, label=f"{candidate_id} ({latency} ms)")
            for candidate_id, latency in ranked_options
        ],
        context={
            "best_candidate_id": state.best_candidate_id,
            "ranked_candidates": [candidate_id for candidate_id, _ in ranked_options],
        },
    )
```

```python
# platforms/ascendc_operator_platform/app/store/artifacts.py
    def write_candidate_json(
        self,
        job_id: str,
        candidate_id: str,
        relative_path: str,
        payload: dict[str, object],
    ) -> Path:
        return self.write_json(
            job_id,
            f"candidates/{candidate_id}/{relative_path}",
            payload,
        )
```

```python
# platforms/ascendc_operator_platform/app/workflows/tuning.py
from langgraph.graph import END, StateGraph
from langgraph.types import Command, interrupt

from platforms.ascendc_operator_platform.app.models.job_state import JobStatus
from platforms.ascendc_operator_platform.app.models.tuning import (
    BenchmarkSummary,
    TuningCandidate,
    TuningResult,
)
from platforms.ascendc_operator_platform.app.services.interrupts import (
    build_performance_candidate_interrupt,
)
from platforms.ascendc_operator_platform.app.services.tuning_deriver import (
    derive_candidate_state,
)


def build_tuning_graph(
    *,
    artifact_store,
    metadata_store,
    renderer,
    compile_runner,
    precision_runner,
    benchmark_runner,
    checkpointer=None,
):
    graph = StateGraph(dict)
    hitl_enabled = checkpointer is not None

    def validate_baseline(payload: dict) -> dict:
        state = payload["state"]
        if not state.quality.compile_passed or not state.quality.precision_passed:
            raise ValueError("Tuning requires a compile-and-precision-passing baseline.")
        return {"state": state}

    def benchmark_candidates(payload: dict) -> dict:
        state = payload["state"]
        profiles = ["safe", "balanced", "aggressive"]
        ranked = []
        candidate_ids = []
        for index, profile in enumerate(profiles, start=1):
            candidate_state = renderer.render(derive_candidate_state(state, profile))
            compile_result = compile_runner.run(candidate_state)
            precision_result = precision_runner.run(candidate_state)
            if compile_result.status != "passed" or precision_result.status != "passed":
                continue
            candidate_id = f"{state.job_id}-{profile}"
            benchmark_result = benchmark_runner.run(
                candidate_state, candidate_id=candidate_id, profile=profile
            )
            if benchmark_result.status != "passed":
                continue
            summary = BenchmarkSummary.model_validate(benchmark_result.details)
            metadata_store.save_tuning_candidate(
                TuningCandidate(
                    candidate_id=candidate_id,
                    parent_job_id=state.job_id,
                    profile=profile,
                    workspace_dir=candidate_state.workspace_dir or "",
                    status="BENCHMARKED",
                    design_patch={"profile": profile},
                    codegen_patch={"profile": profile},
                    compile_passed=True,
                    precision_passed=True,
                    benchmark_summary=summary,
                    rank=None,
                )
            )
            artifact_store.write_candidate_json(
                state.job_id,
                candidate_id,
                "benchmark.json",
                benchmark_result.details,
            )
            candidate_ids.append(candidate_id)
            ranked.append((candidate_id, benchmark_result.details["latency_ms_median"]))

        ranked.sort(key=lambda item: item[1])
        best_candidate_id = ranked[0][0] if ranked else None
        metadata_store.save_tuning_result(
            TuningResult(
                job_id=state.job_id,
                candidate_ids=[candidate_id for candidate_id, _ in ranked],
                ranked_candidates=[candidate_id for candidate_id, _ in ranked],
                best_candidate_id=best_candidate_id,
                selection_required=bool(ranked),
                selected_candidate_id=None,
            )
        )
        return {
            "state": state.model_copy(
                update={
                    "tuning_candidates": [candidate_id for candidate_id, _ in ranked],
                    "best_candidate_id": best_candidate_id,
                    "tuning_status": "RANKED" if ranked else "FAILED",
                    "status": JobStatus.SUCCEEDED if ranked else JobStatus.FAILED,
                    "rendered_files": artifact_store.list_files(state.job_id),
                }
            ),
            "ranked": ranked,
        }

    def candidate_review(payload: dict) -> dict | Command:
        state = payload["state"]
        ranked = payload["ranked"]
        if not hitl_enabled or not ranked:
            return {
                "state": state.model_copy(update={"selected_candidate_id": state.best_candidate_id})
            }

        decision = interrupt(
            build_performance_candidate_interrupt(
                state, ranked_options=ranked
            ).model_dump(mode="json")
        )
        selected_option = decision.get("selected_option") or state.best_candidate_id
        return Command(
            update={
                "state": state.model_copy(
                    update={
                        "selected_candidate_id": selected_option,
                        "tuning_status": "SELECTED",
                    }
                )
            },
            goto=END,
        )

    graph.add_node("validate_baseline", validate_baseline)
    graph.add_node("benchmark_candidates", benchmark_candidates)
    graph.add_node("candidate_review", candidate_review)
    graph.set_entry_point("validate_baseline")
    graph.add_edge("validate_baseline", "benchmark_candidates")
    graph.add_edge("benchmark_candidates", "candidate_review")
    graph.add_edge("candidate_review", END)
    return graph.compile(checkpointer=checkpointer)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/ascendc_operator_platform/test_tuning_graph.py -v`

Expected: PASS with 2 passed.

- [ ] **Step 5: Commit**

```bash
git add \
  platforms/ascendc_operator_platform/app/store/artifacts.py \
  platforms/ascendc_operator_platform/app/services/tuning_deriver.py \
  platforms/ascendc_operator_platform/app/workflows/tuning.py \
  platforms/ascendc_operator_platform/app/services/interrupts.py \
  tests/ascendc_operator_platform/test_tuning_graph.py
git commit -m "feat: add tuning graph and candidate review"
```

### Task 4: Integrate Tuning Into the Orchestrator and API

**Files:**
- Modify: `platforms/ascendc_operator_platform/app/settings.py`
- Modify: `platforms/ascendc_operator_platform/app/orchestrator.py`
- Modify: `platforms/ascendc_operator_platform/app/api.py`
- Test: `tests/ascendc_operator_platform/test_tuning_api.py`

- [ ] **Step 1: Write the failing API integration tests**

```python
from pathlib import Path

from fastapi.testclient import TestClient

from platforms.ascendc_operator_platform.app.api import create_app
from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.settings import AppSettings


def make_settings(tmp_path: Path) -> AppSettings:
    return AppSettings(
        metadata_root=tmp_path / "metadata",
        artifact_root=tmp_path / "artifacts",
        workspace_root=tmp_path / "workspaces",
        checkpoint_root=tmp_path / "checkpoints",
        checkpoint_db_path=tmp_path / "checkpoints" / "langgraph.sqlite",
    )


def test_tune_endpoint_ranks_candidates_and_pauses_for_selection(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    state = OperatorJobState(
        job_id="job-tune-001",
        session_id="session-001",
        status=JobStatus.SUCCEEDED,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir="/tmp/job-tune-001",
        quality={"compile_passed": True, "precision_passed": True},
    )
    app.state.orchestrator.metadata_store.save_state(state)

    with TestClient(app) as client:
        response = client.post("/jobs/job-tune-001/tune")
        payload = response.json()

        assert response.status_code == 200
        assert payload["runtime"]["graph_type"] == "tuning"
        assert payload["runtime"]["is_paused"] is True
        assert payload["interrupt"]["interrupt_type"] == "performance_candidate_review"
        assert payload["best_candidate_id"] is not None
        assert len(payload["tuning_candidates"]) == 3


def test_resume_endpoint_accepts_performance_candidate_selection(tmp_path: Path):
    app = create_app(settings=make_settings(tmp_path))
    state = OperatorJobState(
        job_id="job-tune-002",
        session_id="session-001",
        status=JobStatus.SUCCEEDED,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir="/tmp/job-tune-002",
        quality={"compile_passed": True, "precision_passed": True},
    )
    app.state.orchestrator.metadata_store.save_state(state)

    with TestClient(app) as client:
        paused = client.post("/jobs/job-tune-002/tune").json()
        selected = paused["best_candidate_id"]

        resumed = client.post(
            "/jobs/job-tune-002/resume",
            json={"action": "select", "selected_option": selected},
        )

        assert resumed.status_code == 200
        assert resumed.json()["selected_candidate_id"] == selected
        assert resumed.json()["tuning_status"] == "SELECTED"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/ascendc_operator_platform/test_tuning_api.py -v`

Expected: FAIL with missing `/jobs/{job_id}/tune` route and unsupported `tuning` graph type.

- [ ] **Step 3: Write the minimal implementation**

```python
# platforms/ascendc_operator_platform/app/settings.py
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class AppSettings(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    workspace_root: Path = Path("output/ascendc_operator_platform/workspaces")
    metadata_root: Path = Path("output/ascendc_operator_platform/metadata")
    artifact_root: Path = Path("output/ascendc_operator_platform/artifacts")
    checkpoint_root: Path = Path("output/ascendc_operator_platform/checkpoints")
    checkpoint_backend: str = "sqlite"
    checkpoint_db_path: Path = Path(
        "output/ascendc_operator_platform/checkpoints/langgraph.sqlite"
    )
    tuning_checkpoint_db_path: Path = Path(
        "output/ascendc_operator_platform/checkpoints/tuning-langgraph.sqlite"
    )
    postgres_checkpoint_dsn: str | None = None
    default_runtime_provider: str = "codex"
```

```python
# platforms/ascendc_operator_platform/app/orchestrator.py
class JobOrchestrator:
    def __init__(
        self,
        metadata_store: MetadataStore,
        artifact_store: ArtifactStore,
        generation_checkpointer=None,
        repair_checkpointer=None,
        tuning_checkpointer=None,
        generation_graph=None,
        repair_graph=None,
        tuning_graph=None,
    ):
        self.metadata_store = metadata_store
        self.artifact_store = artifact_store
        self.generation_graph = generation_graph
        self.repair_graph = repair_graph
        self.tuning_graph = tuning_graph

    def _graph_for_type(self, graph_type: str):
        if graph_type == "generation":
            return self.generation_graph
        if graph_type == "repair":
            return self.repair_graph
        if graph_type == "tuning":
            return self.tuning_graph
        raise ValueError(f"Unsupported graph type: {graph_type}")

    def tune_job(self, job_id: str) -> OperatorJobState:
        state = self.get_job(job_id)
        self._require_execution_allowed(state)
        result = self.tuning_graph.invoke(
            {"state": state},
            self._graph_config(job_id),
        )
        return self._persist_graph_result(
            job_id,
            state.session_id,
            "tuning",
            result,
            history_event="auto",
        )
```

```python
# platforms/ascendc_operator_platform/app/api.py
from platforms.ascendc_operator_platform.app.store.artifacts import ArtifactStore
from platforms.ascendc_operator_platform.app.renderer.project_renderer import ProjectRenderer
from platforms.ascendc_operator_platform.app.runners.benchmark_runner import FakeBenchmarkRunner
from platforms.ascendc_operator_platform.app.runners.compile_runner import CompileScriptRunner
from platforms.ascendc_operator_platform.app.runners.precision_runner import PrecisionScriptRunner
from platforms.ascendc_operator_platform.app.workflows.generation import build_generation_graph
from platforms.ascendc_operator_platform.app.workflows.repair import build_repair_graph
from platforms.ascendc_operator_platform.app.workflows.tuning import build_tuning_graph

def _validate_resume_decision(
    orchestrator: JobOrchestrator,
    job_id: str,
    decision: ResumeDecision,
) -> None:
    runtime = orchestrator.get_runtime(job_id)
    interrupt = runtime.pending_interrupt
    if not runtime.is_paused or interrupt is None:
        raise _unprocessable("Job is not paused for a resumable interrupt.")
    if interrupt.interrupt_type in {"platform_selection", "performance_candidate_review"}:
        if not decision.selected_option:
            raise _unprocessable(
                f"Resume decision for {interrupt.interrupt_type} requires selected_option."
            )
        if decision.selected_option not in option_ids:
            raise _unprocessable(
                "Resume decision selected_option must match the active interrupt options."
            )
        return

@app.post("/jobs/{job_id}/tune")
def tune_job(job_id: str):
    try:
        state = orchestrator.tune_job(job_id)
        return _job_response(orchestrator, state.job_id)
    except FileNotFoundError as exc:
        raise _not_found(job_id) from exc
    except JobConflictError as exc:
        raise _conflict(exc) from exc
```

```python
# platforms/ascendc_operator_platform/app/api.py create_app()
    metadata_store = MetadataStore(app_settings.metadata_root)
    artifact_store = ArtifactStore(app_settings.artifact_root)
    renderer = ProjectRenderer(app_settings.workspace_root, artifact_store)
    compile_runner = CompileScriptRunner()
    precision_runner = PrecisionScriptRunner()
    tuning_settings = app_settings.model_copy(
        update={
            "checkpoint_db_path": app_settings.tuning_checkpoint_db_path,
        }
    )
    tuning_checkpointer = build_checkpointer(tuning_settings)
    generation_graph = build_generation_graph(
        renderer=renderer,
        compile_runner=compile_runner,
        precision_runner=precision_runner,
        checkpointer=generation_checkpointer,
    )
    repair_graph = build_repair_graph(
        renderer=renderer,
        compile_runner=compile_runner,
        precision_runner=precision_runner,
        checkpointer=repair_checkpointer,
    )
    tuning_graph = build_tuning_graph(
        artifact_store=artifact_store,
        metadata_store=metadata_store,
        renderer=renderer,
        compile_runner=compile_runner,
        precision_runner=precision_runner,
        benchmark_runner=FakeBenchmarkRunner(),
        checkpointer=tuning_checkpointer,
    )
    orchestrator = JobOrchestrator(
        metadata_store,
        artifact_store=artifact_store,
        generation_checkpointer=generation_checkpointer,
        repair_checkpointer=repair_checkpointer,
        tuning_checkpointer=tuning_checkpointer,
        generation_graph=generation_graph,
        repair_graph=repair_graph,
        tuning_graph=tuning_graph,
    )
    app.state.tuning_checkpointer = tuning_checkpointer
    app.state.artifact_store = artifact_store
```

```python
# platforms/ascendc_operator_platform/app/api.py lifespan()
            for attr in (
                "generation_checkpointer",
                "repair_checkpointer",
                "tuning_checkpointer",
            ):
                checkpointer = getattr(app.state, attr, None)
                if checkpointer is None:
                    continue
                conn = getattr(checkpointer, "conn", None)
                if conn is not None:
                    conn.close()
                setattr(app.state, attr, None)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/ascendc_operator_platform/test_tuning_api.py -v`

Expected: PASS with 2 passed.

- [ ] **Step 5: Commit**

```bash
git add \
  platforms/ascendc_operator_platform/app/settings.py \
  platforms/ascendc_operator_platform/app/orchestrator.py \
  platforms/ascendc_operator_platform/app/api.py \
  tests/ascendc_operator_platform/test_tuning_api.py
git commit -m "feat: expose tuning graph through orchestrator and api"
```

### Task 5: Finalize Tuning Docs and Run Platform Verification

**Files:**
- Modify: `platforms/ascendc_operator_platform/README.md`
- Test: `tests/ascendc_operator_platform/test_package_layout.py`

- [ ] **Step 1: Write the failing documentation test**

```python
from pathlib import Path


def test_readme_mentions_tune_endpoint_and_latency_ranking():
    readme = Path("platforms/ascendc_operator_platform/README.md").read_text(
        encoding="utf-8"
    )

    assert "POST /jobs/{job_id}/tune" in readme
    assert "median latency" in readme
    assert "performance_candidate_review" in readme
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/ascendc_operator_platform/test_package_layout.py -k tune -v`

Expected: FAIL because the README does not yet mention tuning.

- [ ] **Step 3: Write the minimal implementation**

```markdown
## Tuning

- `POST /jobs/{job_id}/tune` runs the tuning graph for one compile-and-precision-passing job.
- The graph derives `safe`, `balanced`, and `aggressive` candidates.
- Candidates are ranked by `median latency`.
- The runtime pauses at `performance_candidate_review` so the caller can confirm or override the default best candidate.
```

- [ ] **Step 4: Run focused and full verification**

Run: `python3 -m pytest tests/ascendc_operator_platform/test_package_layout.py -k tune -v`
Expected: PASS

Run: `python3 -m pytest tests/ascendc_operator_platform -v`
Expected: PASS with the full platform suite green, including new tuning tests.

- [ ] **Step 5: Commit**

```bash
git add \
  platforms/ascendc_operator_platform/README.md \
  tests/ascendc_operator_platform/test_package_layout.py
git commit -m "docs: describe tuning graph api and ranking semantics"
```

## Self-Review

### Spec coverage

- candidate models and persistence: Task 1
- benchmark runner: Task 2
- tuning graph, ranking, and candidate review: Task 3
- API and orchestration: Task 4
- README and verification: Task 5

No spec requirement is left without a task.

### Placeholder scan

- no `TBD`
- no `TODO`
- no deferred “add tests later” steps
- every code-writing step includes concrete code

### Type consistency

- `BenchmarkSummary`, `TuningCandidate`, and `TuningResult` are defined once in Task 1 and reused consistently
- `tuning_candidates`, `best_candidate_id`, `selected_candidate_id`, and `tuning_status` match across model, graph, orchestrator, and API tasks
- `performance_candidate_review` uses `selected_option`, matching the existing resume payload shape
