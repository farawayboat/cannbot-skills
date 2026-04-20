from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.runners.base import RunnerResult
from platforms.ascendc_operator_platform.app.store.artifacts import ArtifactStore
from platforms.ascendc_operator_platform.app.store.metadata import MetadataStore
from platforms.ascendc_operator_platform.app.workflows.tuning import build_tuning_graph


def make_state(tmp_path: Path, **overrides) -> OperatorJobState:
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.SUCCEEDED,
        request=RequestSpec(
            op_name="demo",
            goal_type="tune",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir=str(tmp_path / "workspace" / "job-001"),
        rendered_files=["project/op_host/demo.cpp", "spec.json"],
        compile_report={"compile": {"compile_status": "success"}},
        precision_report={"precision": {"precision_status": "success"}},
        evidence={
            "compile": {"compile_status": "success"},
            "precision": {"precision_status": "success"},
        },
    )
    state = state.model_copy(
        update={
            "quality": state.quality.model_copy(
                update={"compile_passed": True, "precision_passed": True}
            )
        }
    )
    return state.model_copy(update=overrides)


class FakeRenderer:
    def render(self, state: OperatorJobState) -> OperatorJobState:
        return state.model_copy(
            update={
                "workspace_dir": f"{state.workspace_dir}/rendered",
                "rendered_files": [
                    *state.rendered_files,
                    f"project/{Path(state.workspace_dir).name}/kernel.cu",
                ],
            }
        )


class PassingCompileRunner:
    def __init__(self):
        self.calls = 0

    def run(self, state: OperatorJobState) -> RunnerResult:
        self.calls += 1
        return RunnerResult(
            status="passed",
            details={"compile": {"compile_status": "success"}},
        )


class PassingPrecisionRunner:
    def __init__(self):
        self.calls = 0

    def run(self, state: OperatorJobState) -> RunnerResult:
        self.calls += 1
        return RunnerResult(
            status="passed",
            details={"precision": {"precision_status": "success"}},
        )


class StableBenchmarkRunner:
    def __init__(self):
        self.calls: list[tuple[str, str]] = []
        self.latencies = {
            "safe": 1.42,
            "balanced": 1.11,
            "aggressive": 0.97,
        }

    def run(
        self, state: OperatorJobState, *, candidate_id: str, profile: str
    ) -> RunnerResult:
        self.calls.append((candidate_id, profile))
        latency = self.latencies[profile]
        return RunnerResult(
            status="passed",
            details={
                "candidate_id": candidate_id,
                "profile": profile,
                "benchmark_summary": {
                    "iterations": 4,
                    "warmup_iterations": 1,
                    "latency_ms_median": latency,
                    "latency_ms_mean": latency,
                    "latency_ms_p95": latency + 0.02,
                    "samples": [latency, latency + 0.01],
                    "benchmark_passed": True,
                    "failure_reason": None,
                },
            },
            artifacts=["benchmarks/raw.csv"],
        )


class MixedBenchmarkRunner(StableBenchmarkRunner):
    def run(
        self, state: OperatorJobState, *, candidate_id: str, profile: str
    ) -> RunnerResult:
        if profile == "safe":
            return RunnerResult(
                status="failed",
                details={
                    "candidate_id": candidate_id,
                    "profile": profile,
                    "benchmark_summary": {
                        "iterations": 4,
                        "warmup_iterations": 1,
                        "latency_ms_median": 0.0,
                        "latency_ms_mean": 0.0,
                        "latency_ms_p95": 0.0,
                        "samples": [],
                        "benchmark_passed": False,
                        "failure_reason": "benchmark timeout",
                    },
                },
            )
        return super().run(state, candidate_id=candidate_id, profile=profile)


def test_tuning_graph_ranks_candidates_and_updates_summary_fields(tmp_path: Path):
    metadata_store = MetadataStore(tmp_path / "meta")
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    benchmark_runner = StableBenchmarkRunner()
    graph = build_tuning_graph(
        renderer=FakeRenderer(),
        compile_runner=PassingCompileRunner(),
        precision_runner=PassingPrecisionRunner(),
        benchmark_runner=benchmark_runner,
        metadata_store=metadata_store,
        artifact_store=artifact_store,
    )

    final_state = graph.invoke({"state": make_state(tmp_path)})["state"]
    tuning_result = metadata_store.load_tuning_result("job-001")
    aggressive = metadata_store.load_tuning_candidate("job-001-cand-aggressive")
    balanced = metadata_store.load_tuning_candidate("job-001-cand-balanced")
    safe = metadata_store.load_tuning_candidate("job-001-cand-safe")

    assert benchmark_runner.calls == [
        ("job-001-cand-safe", "safe"),
        ("job-001-cand-balanced", "balanced"),
        ("job-001-cand-aggressive", "aggressive"),
    ]
    assert final_state.tuning_candidates == [
        "job-001-cand-aggressive",
        "job-001-cand-balanced",
        "job-001-cand-safe",
    ]
    assert final_state.best_candidate_id == "job-001-cand-aggressive"
    assert final_state.selected_candidate_id == "job-001-cand-aggressive"
    assert final_state.tuning_status == "COMPLETED"
    assert tuning_result.ranked_candidates == [
        "job-001-cand-aggressive",
        "job-001-cand-balanced",
        "job-001-cand-safe",
    ]
    assert tuning_result.best_candidate_id == "job-001-cand-aggressive"
    assert tuning_result.selected_candidate_id == "job-001-cand-aggressive"
    assert aggressive.rank == 1
    assert balanced.rank == 2
    assert safe.rank == 3
    assert final_state.rendered_files == artifact_store.list_files("job-001")


def test_tuning_graph_writes_candidate_benchmark_artifacts_under_candidate_scope(
    tmp_path: Path,
):
    metadata_store = MetadataStore(tmp_path / "meta")
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    graph = build_tuning_graph(
        renderer=FakeRenderer(),
        compile_runner=PassingCompileRunner(),
        precision_runner=PassingPrecisionRunner(),
        benchmark_runner=StableBenchmarkRunner(),
        metadata_store=metadata_store,
        artifact_store=artifact_store,
    )

    graph.invoke({"state": make_state(tmp_path)})

    assert artifact_store.list_files("job-001") == [
        "candidates/job-001-cand-aggressive/benchmarks/benchmark_summary.json",
        "candidates/job-001-cand-balanced/benchmarks/benchmark_summary.json",
        "candidates/job-001-cand-safe/benchmarks/benchmark_summary.json",
    ]


def test_tuning_graph_interrupts_for_candidate_selection_and_resumes(
    tmp_path: Path,
):
    metadata_store = MetadataStore(tmp_path / "meta")
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    graph = build_tuning_graph(
        renderer=FakeRenderer(),
        compile_runner=PassingCompileRunner(),
        precision_runner=PassingPrecisionRunner(),
        benchmark_runner=StableBenchmarkRunner(),
        metadata_store=metadata_store,
        artifact_store=artifact_store,
        checkpointer=InMemorySaver(),
    )
    config = {"configurable": {"thread_id": "job-001"}}

    list(graph.stream({"state": make_state(tmp_path)}, config))
    snapshot = graph.get_state(config)
    interrupt_value = snapshot.tasks[0].interrupts[0].value

    assert interrupt_value["interrupt_type"] == "performance_candidate_review"
    assert interrupt_value["context"]["ranked_candidates"] == [
        {
            "candidate_id": "job-001-cand-aggressive",
            "profile": "aggressive",
            "latency_ms_median": 0.97,
            "benchmark_passed": True,
            "rank": 1,
        },
        {
            "candidate_id": "job-001-cand-balanced",
            "profile": "balanced",
            "latency_ms_median": 1.11,
            "benchmark_passed": True,
            "rank": 2,
        },
        {
            "candidate_id": "job-001-cand-safe",
            "profile": "safe",
            "latency_ms_median": 1.42,
            "benchmark_passed": True,
            "rank": 3,
        },
    ]

    resumed = graph.invoke(
        Command(resume={"selected_option": "job-001-cand-balanced"}),
        config,
    )
    final_state = resumed["state"]
    tuning_result = metadata_store.load_tuning_result("job-001")

    assert final_state.best_candidate_id == "job-001-cand-aggressive"
    assert final_state.selected_candidate_id == "job-001-cand-balanced"
    assert final_state.tuning_status == "SELECTED"
    assert tuning_result.selection_required is True
    assert tuning_result.selected_candidate_id == "job-001-cand-balanced"


def test_tuning_graph_final_summary_excludes_filtered_candidates(tmp_path: Path):
    metadata_store = MetadataStore(tmp_path / "meta")
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    graph = build_tuning_graph(
        renderer=FakeRenderer(),
        compile_runner=PassingCompileRunner(),
        precision_runner=PassingPrecisionRunner(),
        benchmark_runner=MixedBenchmarkRunner(),
        metadata_store=metadata_store,
        artifact_store=artifact_store,
    )

    final_state = graph.invoke({"state": make_state(tmp_path)})["state"]
    tuning_result = metadata_store.load_tuning_result("job-001")
    safe = metadata_store.load_tuning_candidate("job-001-cand-safe")

    assert final_state.tuning_candidates == [
        "job-001-cand-aggressive",
        "job-001-cand-balanced",
    ]
    assert tuning_result.ranked_candidates == [
        "job-001-cand-aggressive",
        "job-001-cand-balanced",
    ]
    assert safe.benchmark_summary is not None
    assert safe.benchmark_summary.benchmark_passed is False
    assert safe.rank is None


def test_tuning_graph_rejects_invalid_baseline_before_candidate_derivation(
    tmp_path: Path,
):
    metadata_store = MetadataStore(tmp_path / "meta")
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    compile_runner = PassingCompileRunner()
    precision_runner = PassingPrecisionRunner()
    graph = build_tuning_graph(
        renderer=FakeRenderer(),
        compile_runner=compile_runner,
        precision_runner=precision_runner,
        benchmark_runner=StableBenchmarkRunner(),
        metadata_store=metadata_store,
        artifact_store=artifact_store,
    )
    invalid_state = make_state(
        tmp_path,
        workspace_dir=None,
        rendered_files=[],
        quality=make_state(tmp_path).quality.model_copy(
            update={"precision_passed": False}
        ),
    )

    with pytest.raises(ValueError, match="accepted baseline"):
        graph.invoke({"state": invalid_state})

    assert compile_runner.calls == 0
    assert precision_runner.calls == 0
    assert artifact_store.list_files("job-001") == []
    with pytest.raises(FileNotFoundError):
        metadata_store.load_tuning_result("job-001")
