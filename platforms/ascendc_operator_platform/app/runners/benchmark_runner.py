from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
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

    def _build_summary(
        self,
        *,
        samples: list[float],
        failure_reason: str | None = None,
    ) -> BenchmarkSummary:
        def round_ms(value: float) -> float:
            return float(Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))

        if not samples:
            return BenchmarkSummary(
                iterations=self.config.iterations,
                warmup_iterations=self.config.warmup_iterations,
                latency_ms_median=0.0,
                latency_ms_mean=0.0,
                latency_ms_p95=0.0,
                samples=[],
                benchmark_passed=False,
                failure_reason=failure_reason,
            )

        sorted_samples = [Decimal(str(sample)) for sample in sorted(samples)]
        rank = Decimal("0.95") * Decimal(len(sorted_samples) - 1)
        lower_index = int(rank)
        upper_index = min(lower_index + 1, len(sorted_samples) - 1)
        fraction = rank - Decimal(lower_index)
        latency_ms_p95 = round_ms(
            sorted_samples[lower_index]
            + (sorted_samples[upper_index] - sorted_samples[lower_index]) * fraction
        )

        return BenchmarkSummary(
            iterations=self.config.iterations,
            warmup_iterations=self.config.warmup_iterations,
            latency_ms_median=round(median(samples), 3),
            latency_ms_mean=round(mean(samples), 3),
            latency_ms_p95=latency_ms_p95,
            samples=samples,
            benchmark_passed=True,
            failure_reason=failure_reason,
        )

    def run(
        self, state: OperatorJobState, *, candidate_id: str, profile: str
    ) -> RunnerResult:
        samples = PROFILE_LATENCY_PRESETS.get(profile)
        if samples is None:
            failure_reason = f"Unsupported benchmark profile: {profile}"
            summary = self._build_summary(samples=[], failure_reason=failure_reason)
            return RunnerResult(
                status="failed",
                details={
                    "job_id": state.job_id,
                    "candidate_id": candidate_id,
                    "profile": profile,
                    "error": failure_reason,
                    "benchmark_summary": summary.model_dump(),
                },
                returncode=1,
            )

        if self.config.iterations <= 0:
            failure_reason = "Benchmark iterations must be positive"
            summary = self._build_summary(samples=[], failure_reason=failure_reason)
            return RunnerResult(
                status="failed",
                details={
                    "job_id": state.job_id,
                    "candidate_id": candidate_id,
                    "profile": profile,
                    "error": failure_reason,
                    "benchmark_summary": summary.model_dump(),
                },
                returncode=1,
            )

        if self.config.iterations <= len(samples):
            measured_samples = samples[: self.config.iterations]
        else:
            measured_samples = [
                samples[index % len(samples)] for index in range(self.config.iterations)
            ]

        summary = self._build_summary(samples=measured_samples)

        return RunnerResult(
            status="passed",
            details={
                "job_id": state.job_id,
                "candidate_id": candidate_id,
                "profile": profile,
                "benchmark_summary": summary.model_dump(),
            },
        )
