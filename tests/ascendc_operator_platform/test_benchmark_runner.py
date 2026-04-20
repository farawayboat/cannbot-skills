from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.runners.benchmark_runner import (
    BenchmarkRunnerConfig,
    FakeBenchmarkRunner,
)


def make_state(tmp_path: Path) -> OperatorJobState:
    return OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.READY_FOR_PRECISION,
        request=RequestSpec(
            op_name="demo",
            goal_type="tune",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir=str(tmp_path / "demo"),
    )


def test_fake_benchmark_runner_returns_latency_summary_for_supported_profile(
    tmp_path: Path,
):
    runner = FakeBenchmarkRunner(
        config=BenchmarkRunnerConfig(warmup_iterations=2, iterations=4)
    )

    result = runner.run(
        make_state(tmp_path),
        candidate_id="cand-safe-001",
        profile="safe",
    )

    assert result.status == "passed"
    assert result.details["candidate_id"] == "cand-safe-001"
    assert result.details["profile"] == "safe"

    summary = result.details["benchmark_summary"]
    assert summary["warmup_iterations"] == 2
    assert summary["iterations"] == 4
    assert summary["samples"] == [1.18, 1.16, 1.17, 1.15]
    assert summary["latency_ms_median"] == 1.165
    assert summary["latency_ms_mean"] == 1.165
    assert summary["latency_ms_p95"] == 1.179
    assert summary["benchmark_passed"] is True
    assert summary["failure_reason"] is None


def test_fake_benchmark_runner_marks_unsupported_profile_failed(tmp_path: Path):
    runner = FakeBenchmarkRunner()

    result = runner.run(
        make_state(tmp_path),
        candidate_id="cand-unknown-001",
        profile="turbo",
    )

    assert result.status == "failed"
    assert result.details["candidate_id"] == "cand-unknown-001"
    assert result.details["profile"] == "turbo"
    assert "Unsupported benchmark profile" in result.details["error"]

    summary = result.details["benchmark_summary"]
    assert summary["warmup_iterations"] == 5
    assert summary["iterations"] == 10
    assert summary["samples"] == []
    assert summary["latency_ms_median"] == 0.0
    assert summary["latency_ms_mean"] == 0.0
    assert summary["latency_ms_p95"] == 0.0
    assert summary["benchmark_passed"] is False
    assert summary["failure_reason"] == "Unsupported benchmark profile: turbo"
