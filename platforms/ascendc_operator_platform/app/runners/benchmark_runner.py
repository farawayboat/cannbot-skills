from dataclasses import dataclass
from statistics import mean, median

from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState
from platforms.ascendc_operator_platform.app.models.tuning import BenchmarkSummary
from platforms.ascendc_operator_platform.app.runners.base import BenchmarkRunner, RunnerResult


@dataclass(frozen=True)
class BenchmarkRunnerConfig:
    warmup_iterations: int = 5
    iterations: int = 10


PROFILE_LATENCY_PRESETS: dict[str, list[float]] = {
    "safe": [1.18, 1.16, 1.17, 1.15],
    "balanced": [1.06, 1.04, 1.05, 1.03],
    "aggressive": [0.96, 0.94, 0.95, 0.93],
}


class FakeBenchmarkRunner(BenchmarkRunner):
    def __init__(self, config: BenchmarkRunnerConfig | None = None):
        self.config = config or BenchmarkRunnerConfig()

    def run(
        self, state: OperatorJobState, *, candidate_id: str, profile: str
    ) -> RunnerResult:
        samples = PROFILE_LATENCY_PRESETS.get(profile)
        if samples is None:
            return RunnerResult(
                status="failed",
                details={
                    "job_id": state.job_id,
                    "candidate_id": candidate_id,
                    "profile": profile,
                    "error": f"Unsupported benchmark profile: {profile}",
                },
                returncode=1,
            )

        if self.config.iterations <= 0:
            return RunnerResult(
                status="failed",
                details={
                    "job_id": state.job_id,
                    "candidate_id": candidate_id,
                    "profile": profile,
                    "error": "Benchmark iterations must be positive",
                },
                returncode=1,
            )

        if self.config.iterations <= len(samples):
            measured_samples = samples[: self.config.iterations]
        else:
            measured_samples = [
                samples[index % len(samples)] for index in range(self.config.iterations)
            ]

        latency_ms_mean = round(mean(measured_samples), 3)
        latency_ms_median = round(median(measured_samples), 3)
        latency_ms_p95 = round(max(measured_samples), 3)

        summary = BenchmarkSummary(
            iterations=self.config.iterations,
            warmup_iterations=self.config.warmup_iterations,
            latency_ms_median=latency_ms_median,
            latency_ms_mean=latency_ms_mean,
            latency_ms_p95=latency_ms_p95,
            samples=measured_samples,
            benchmark_passed=True,
        )

        return RunnerResult(
            status="passed",
            details={
                "job_id": state.job_id,
                "candidate_id": candidate_id,
                "profile": profile,
                "benchmark_summary": summary.model_dump(),
            },
        )
