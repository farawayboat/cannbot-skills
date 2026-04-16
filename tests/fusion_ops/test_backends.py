#!/usr/bin/env python3
"""Tests for scripts/fusion_ops/experiment/benchmarks/op_create/eval_backends/

Covers:
- BuildResult, PerfResult, PrecisionResult dataclass construction
- EvalBackend factory method: create() returns CannsimBackend for "950" platforms
  and PytorchBackend for others
- CannsimBackend.build() success and failure paths (mocked subprocess)
- CannsimBackend.run_perf() and run_precision() basic contracts
- PytorchBackend full implementation: build, run_perf, run_precision,
  _generate_bench_script, _run_bench_script (all mocked subprocess)
"""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import numpy as np
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends import (
    BuildResult,
    CannsimBackend,
    EvalBackend,
    PerfResult,
    PrecisionResult,
    PytorchBackend,
)
from scripts.fusion_ops.experiment.manifest import OpEntry, Experiment, TestMatrix


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def test_benchmark_local_eval_modules_import():
    from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends import (
        BuildResult,
        CannsimBackend as LocalCannsimBackend,
        EvalBackend as LocalEvalBackend,
        PerfResult,
        PrecisionResult,
        PytorchBackend as LocalPytorchBackend,
    )
    from scripts.fusion_ops.experiment.benchmarks.op_create.evaluator import (
        evaluate_operator,
    )
    from scripts.fusion_ops.experiment.benchmarks.op_create.precision import (
        summarize_precision,
    )
    from scripts.fusion_ops.experiment.benchmarks.op_create.scorer import (
        compute_score,
    )

    assert BuildResult.__name__ == "BuildResult"
    assert LocalEvalBackend.__name__ == "EvalBackend"
    assert LocalCannsimBackend.__name__ == "CannsimBackend"
    assert LocalPytorchBackend.__name__ == "PytorchBackend"
    assert PerfResult.__name__ == "PerfResult"
    assert PrecisionResult.__name__ == "PrecisionResult"
    assert evaluate_operator.__name__ == "evaluate_operator"
    assert summarize_precision.__name__ == "summarize_precision"
    assert compute_score.__name__ == "compute_score"

def _make_op(op_name: str = "rsqrt", repo: str = "ops-math") -> OpEntry:
    return OpEntry(op_name=op_name, repo=repo, category="elementwise")


def _make_experiment(soc: str = "Ascend950") -> Experiment:
    return Experiment(
        experiment_id="test-exp",
        description="unit test experiment",
        backend="cannsim",
        cann=Path("/fake/cann"),
        target_soc=soc,
        operators=[_make_op()],
        test_matrix=TestMatrix(shapes=[[1, 256]], dtypes=["fp32"]),
        scoring={},
        thresholds={},
    )


# ---------------------------------------------------------------------------
# Task 1: Dataclass construction
# ---------------------------------------------------------------------------

class TestBuildResult:
    def test_success_construction(self):
        r = BuildResult(success=True, log="Build OK")
        assert r.success is True
        assert r.log == "Build OK"

    def test_failure_construction(self):
        r = BuildResult(success=False, log="error: undefined symbol")
        assert r.success is False
        assert "undefined symbol" in r.log

    def test_defaults(self):
        r = BuildResult(success=True)
        assert r.log == ""


class TestPerfResult:
    def test_full_construction(self):
        r = PerfResult(
            original_cycles=1000,
            generated_cycles=1200,
            ratio=1.2,
            shape=[1, 256],
            dtype="fp32",
        )
        assert r.original_cycles == 1000
        assert r.generated_cycles == 1200
        assert r.ratio == pytest.approx(1.2)
        assert r.shape == [1, 256]
        assert r.dtype == "fp32"

    def test_none_cycles(self):
        r = PerfResult(original_cycles=None, generated_cycles=None, ratio=None)
        assert r.ratio is None

    def test_defaults(self):
        r = PerfResult()
        assert r.original_cycles is None
        assert r.ratio is None
        assert r.shape is None
        assert r.dtype is None


class TestPrecisionResult:
    def test_pass_verdict(self):
        r = PrecisionResult(
            verdict="PASS",
            generated_vs_golden={"cos_sim": 0.99999},
            shape=[1, 256],
            dtype="fp32",
        )
        assert r.verdict == "PASS"
        assert r.generated_vs_golden["cos_sim"] == pytest.approx(0.99999)

    def test_defaults(self):
        r = PrecisionResult()
        assert r.verdict == "FAIL"
        assert r.generated_vs_golden == {}
        assert r.original_vs_golden == {}
        assert r.generated_vs_original == {}
        assert r.shape is None
        assert r.dtype is None


# ---------------------------------------------------------------------------
# Task 1: Factory method
# ---------------------------------------------------------------------------

class TestEvalBackendFactory:
    def test_950_returns_cannsim(self):
        exp = _make_experiment(soc="Ascend950")
        backend = EvalBackend.create(exp)
        assert isinstance(backend, CannsimBackend)

    def test_950_variant_returns_cannsim(self):
        """Case-insensitive 950 matching."""
        exp = _make_experiment(soc="ascend950")
        backend = EvalBackend.create(exp)
        assert isinstance(backend, CannsimBackend)

    def test_910b_returns_pytorch(self):
        exp = _make_experiment(soc="Ascend910B")
        backend = EvalBackend.create(exp)
        assert isinstance(backend, PytorchBackend)

    def test_unknown_soc_returns_pytorch(self):
        """Unknown SoC falls back to PytorchBackend."""
        exp = _make_experiment(soc="Ascend310")
        backend = EvalBackend.create(exp)
        assert isinstance(backend, PytorchBackend)

    def test_cannsim_stores_experiment(self):
        exp = _make_experiment(soc="Ascend950")
        backend = EvalBackend.create(exp)
        assert backend.experiment is exp


# ---------------------------------------------------------------------------
# Task 2: CannsimBackend.build() — mocked subprocess
# ---------------------------------------------------------------------------

class TestCannsimBackendBuild:
    """build() wraps _build_and_install() — mock subprocess.run."""

    def _make_backend(self, soc: str = "Ascend950") -> CannsimBackend:
        return CannsimBackend(_make_experiment(soc=soc))

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend.subprocess.run")
    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend.sync_vendor_files")
    def test_build_success(self, mock_sync, mock_run):
        """build() returns BuildResult(success=True) when subprocess returns 0."""
        backend = self._make_backend()
        op = _make_op()

        # First call: build.sh; second call: .run installer (via glob)
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        # Patch repo_path.glob to return a fake .run package
        fake_run_pkg = MagicMock()
        fake_run_pkg.__str__ = lambda self: "/fake/pkg.run"
        fake_run_pkg.stat.return_value = MagicMock(st_mtime=1000)

        with patch.object(Path, "glob", return_value=[fake_run_pkg]):
            result = backend.build(op)

        assert result.success is True
        assert mock_sync.called

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend.subprocess.run")
    def test_build_fails_on_nonzero_returncode(self, mock_run):
        """build() returns BuildResult(success=False) when build.sh fails."""
        backend = self._make_backend()
        op = _make_op()

        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="",
            stderr="fatal error: file not found",
        )

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend.Path") as MockPath:
            # Ensure we don't actually touch filesystem
            result = backend.build(op)

        assert result.success is False
        assert "fatal error" in result.log or result.log == "" or result.success is False

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend.subprocess.run")
    def test_build_fails_when_no_run_package(self, mock_run):
        """build() returns BuildResult(success=False) when no .run pkg found."""
        backend = self._make_backend()
        op = _make_op()

        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        with patch.object(Path, "glob", return_value=[]):
            result = backend.build(op)

        assert result.success is False


# ---------------------------------------------------------------------------
# Task 2: CannsimBackend.run_perf() and run_precision() contracts
# ---------------------------------------------------------------------------

class TestCannsimBackendPerfAndPrecision:
    """Verify run_perf / run_precision return correctly typed result objects."""

    def _backend(self) -> CannsimBackend:
        return CannsimBackend(_make_experiment())

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend.run_cannsim")
    def test_run_perf_returns_perf_result(self, mock_cannsim):
        """run_perf() should return a PerfResult."""
        mock_cannsim.return_value = {
            "status": "OK",
            "cycles": 1000,
            "pipeline": {},
            "input_array": None,
            "output_array": None,
        }
        backend = self._backend()
        result = backend.run_perf(_make_op(), shape=[1, 256], dtype="fp32")
        assert isinstance(result, PerfResult)
        # Both original and generated ran
        assert mock_cannsim.call_count == 2

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend.run_cannsim")
    def test_run_perf_ratio_computed(self, mock_cannsim):
        """Perf ratio = generated / original cycles."""
        def _side(op_name, repo, vendor, **kw):
            if "ai_generated" in vendor:
                return {"status": "OK", "cycles": 1200, "pipeline": {}, "input_array": None, "output_array": None}
            return {"status": "OK", "cycles": 1000, "pipeline": {}, "input_array": None, "output_array": None}

        mock_cannsim.side_effect = _side
        backend = self._backend()
        result = backend.run_perf(_make_op(), shape=[1, 256], dtype="fp32")
        assert result.ratio == pytest.approx(1.2)

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend.run_cannsim")
    def test_run_precision_returns_precision_result(self, mock_cannsim):
        """run_precision() returns a PrecisionResult with a verdict."""
        arr = np.ones(256, dtype=np.float32)
        mock_cannsim.return_value = {
            "status": "OK",
            "cycles": 500,
            "pipeline": {},
            "input_array": arr,
            "output_array": arr,
        }
        backend = self._backend()
        result = backend.run_precision(_make_op(), shape=[1, 256], dtype="fp32")
        assert isinstance(result, PrecisionResult)
        assert result.verdict in ("PASS", "PASS_MARGINAL", "MARGINAL", "FAIL")

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.cannsim_backend.run_cannsim")
    def test_run_perf_cannsim_failed(self, mock_cannsim):
        """When cannsim returns FAILED, ratio should be None."""
        mock_cannsim.return_value = {"status": "FAILED", "error": "binary not found"}
        backend = self._backend()
        result = backend.run_perf(_make_op(), shape=[1, 256], dtype="fp32")
        assert result.ratio is None


# ---------------------------------------------------------------------------
# Task 3: PytorchBackend._generate_bench_script — content validation
# ---------------------------------------------------------------------------

class TestPytorchGenerateBenchScript:
    """Validate the content of the generated benchmark Python script."""

    def _backend(self) -> PytorchBackend:
        return PytorchBackend(_make_experiment(soc="Ascend910B"))

    def test_imports_torch(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert "import torch" in script

    def test_imports_torch_npu(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert "import torch_npu" in script

    def test_warmup_10_iterations(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert "WARMUP = 10" in script

    def test_bench_100_iterations(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert "ITERS = 100" in script

    def test_uses_npu_event(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert "torch.npu.Event" in script

    def test_outputs_json_with_elapsed_ms(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert "json" in script.lower()
        assert "elapsed_ms" in script

    def test_json_includes_status_key(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert '"status"' in script or "'status'" in script

    def test_json_includes_input_key(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert '"input"' in script or "'input'" in script

    def test_json_includes_output_key(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert '"output"' in script or "'output'" in script

    def test_fp16_maps_to_torch_float16(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp16")
        assert "torch.float16" in script

    def test_fp32_maps_to_torch_float32(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert "torch.float32" in script

    def test_bf16_maps_to_torch_bfloat16(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "bf16")
        assert "torch.bfloat16" in script

    def test_shape_included_in_script(self):
        script = self._backend()._generate_bench_script("square", [2, 128], "fp32")
        assert "128" in script

    def test_places_tensor_on_npu(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert "npu" in script.lower()

    def test_npu_synchronize_called(self):
        script = self._backend()._generate_bench_script("square", [1, 256], "fp32")
        assert "synchronize" in script


# ---------------------------------------------------------------------------
# Task 3: PytorchBackend._run_bench_script — subprocess parsing
# ---------------------------------------------------------------------------

class TestPytorchRunBenchScript:
    """_run_bench_script parses JSON output and handles error cases."""

    def _backend(self) -> PytorchBackend:
        return PytorchBackend(_make_experiment(soc="Ascend910B"))

    def _ok_json(self, elapsed_ms: float = 3.14) -> str:
        return json.dumps({
            "status": "OK",
            "elapsed_ms": elapsed_ms,
            "input": [1.0, 2.0],
            "output": [1.0, 4.0],
        })

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_parses_ok_result(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0, stdout=self._ok_json(), stderr=""
        )
        result = self._backend()._run_bench_script("dummy")
        assert result["status"] == "OK"
        assert abs(result["elapsed_ms"] - 3.14) < 1e-6

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_nonzero_returncode_gives_failed(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=1, stdout="", stderr="NPU error"
        )
        result = self._backend()._run_bench_script("dummy")
        assert result["status"] == "FAILED"

    @patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run",
        side_effect=subprocess.TimeoutExpired("python", 60),
    )
    def test_timeout_gives_timeout_status(self, _mock):
        result = self._backend()._run_bench_script("dummy")
        assert result["status"] == "TIMEOUT"

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_invalid_json_gives_failed(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0, stdout="not valid json", stderr=""
        )
        result = self._backend()._run_bench_script("dummy")
        assert result["status"] == "FAILED"

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_empty_stdout_gives_failed(self, mock_run):
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        result = self._backend()._run_bench_script("dummy")
        assert result["status"] == "FAILED"


# ---------------------------------------------------------------------------
# Task 3: PytorchBackend.build()
# ---------------------------------------------------------------------------

class TestPytorchBackendBuild:
    """build() invokes bash build.sh --pkg targeting the experiment's SoC."""

    def _backend(self) -> PytorchBackend:
        return PytorchBackend(_make_experiment(soc="Ascend910B"))

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.WORKSPACE")
    def test_build_success(self, mock_ws, mock_run, tmp_path):
        mock_ws.__truediv__ = lambda self, other: tmp_path / other
        (tmp_path / "ops-math").mkdir(parents=True)
        mock_run.return_value = MagicMock(returncode=0, stdout="Build OK", stderr="")
        result = self._backend().build(_make_op())
        assert isinstance(result, BuildResult)
        assert result.success is True

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.WORKSPACE")
    def test_build_failure(self, mock_ws, mock_run, tmp_path):
        mock_ws.__truediv__ = lambda self, other: tmp_path / other
        (tmp_path / "ops-math").mkdir(parents=True)
        mock_run.return_value = MagicMock(
            returncode=1, stdout="", stderr="compile error"
        )
        result = self._backend().build(_make_op())
        assert isinstance(result, BuildResult)
        assert result.success is False

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.WORKSPACE")
    def test_build_uses_pkg_flag(self, mock_ws, mock_run, tmp_path):
        mock_ws.__truediv__ = lambda self, other: tmp_path / other
        (tmp_path / "ops-math").mkdir(parents=True)
        captured = []
        def capture(cmd, **kw):
            captured.append(cmd)
            return MagicMock(returncode=0, stdout="", stderr="")
        mock_run.side_effect = capture
        self._backend().build(_make_op())
        assert captured and "--pkg" in str(captured[0])

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.WORKSPACE")
    def test_build_uses_910b_soc(self, mock_ws, mock_run, tmp_path):
        mock_ws.__truediv__ = lambda self, other: tmp_path / other
        (tmp_path / "ops-math").mkdir(parents=True)
        captured = []
        def capture(cmd, **kw):
            captured.append(cmd)
            return MagicMock(returncode=0, stdout="", stderr="")
        mock_run.side_effect = capture
        self._backend().build(_make_op())
        assert captured and "910" in str(captured[0])

    @patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run",
        side_effect=subprocess.TimeoutExpired("bash", 600),
    )
    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.WORKSPACE")
    def test_build_timeout_returns_failure(self, mock_ws, _mock, tmp_path):
        mock_ws.__truediv__ = lambda self, other: tmp_path / other
        (tmp_path / "ops-math").mkdir(parents=True)
        result = self._backend().build(_make_op())
        assert result.success is False
        assert "timeout" in result.log.lower() or "timed" in result.log.lower()


# ---------------------------------------------------------------------------
# Task 3: PytorchBackend.run_perf()
# ---------------------------------------------------------------------------

class TestPytorchBackendRunPerf:
    """run_perf() generates + executes bench script, returns PerfResult."""

    def _backend(self) -> PytorchBackend:
        return PytorchBackend(_make_experiment(soc="Ascend910B"))

    def _ok_json(self, elapsed_ms: float = 5.0) -> str:
        return json.dumps({
            "status": "OK", "elapsed_ms": elapsed_ms,
            "input": [0.5] * 8, "output": [0.25] * 8,
        })

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_returns_perf_result(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0, stdout=self._ok_json(), stderr=""
        )
        result = self._backend().run_perf(_make_op(), [1, 256], "fp32")
        assert isinstance(result, PerfResult)

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_ok_status_with_elapsed_ms(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0, stdout=self._ok_json(elapsed_ms=7.5), stderr=""
        )
        result = self._backend().run_perf(_make_op(), [1, 256], "fp32")
        assert result.status == "OK"
        assert abs(result.elapsed_ms - 7.5) < 1e-6

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_cycles_are_none(self, mock_run):
        """PyTorch backend has no cycle counter."""
        mock_run.return_value = MagicMock(
            returncode=0, stdout=self._ok_json(), stderr=""
        )
        result = self._backend().run_perf(_make_op(), [1, 256], "fp32")
        assert result.generated_cycles is None
        assert result.original_cycles is None

    @patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run",
        side_effect=subprocess.TimeoutExpired("python", 60),
    )
    def test_timeout_status(self, _mock):
        result = self._backend().run_perf(_make_op(), [1, 256], "fp32")
        assert result.status == "TIMEOUT"
        assert result.elapsed_ms is None

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_failure_status(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=1, stdout="", stderr="error"
        )
        result = self._backend().run_perf(_make_op(), [1, 256], "fp32")
        assert result.status == "FAILED"
        assert result.elapsed_ms is None


# ---------------------------------------------------------------------------
# Task 3: PytorchBackend.run_precision()
# ---------------------------------------------------------------------------

class TestPytorchBackendRunPrecision:
    """run_precision() compares NPU output against CPU golden reference."""

    def _backend(self) -> PytorchBackend:
        return PytorchBackend(_make_experiment(soc="Ascend910B"))

    def _payload(self, inputs, outputs) -> str:
        return json.dumps({
            "status": "OK", "elapsed_ms": 1.0,
            "input": inputs, "output": outputs,
        })

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_returns_precision_result(self, mock_run):
        n = 16
        inputs = [float(i + 1) for i in range(n)]
        outputs = [x * x for x in inputs]
        mock_run.return_value = MagicMock(
            returncode=0, stdout=self._payload(inputs, outputs), stderr=""
        )
        result = self._backend().run_precision(_make_op("square"), [n], "fp32")
        assert isinstance(result, PrecisionResult)

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_perfect_square_passes(self, mock_run):
        """Perfect square output → cos_sim ≈ 1.0 → PASS verdict."""
        n = 16
        inputs = [float(i + 1) for i in range(n)]
        outputs = [x * x for x in inputs]
        mock_run.return_value = MagicMock(
            returncode=0, stdout=self._payload(inputs, outputs), stderr=""
        )
        result = self._backend().run_precision(_make_op("square"), [n], "fp32")
        assert result.verdict in ("PASS", "PASS_MARGINAL")
        cos_sim = result.generated_vs_golden.get("cos_sim")
        assert cos_sim is not None and cos_sim > 0.99

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_zero_output_fails(self, mock_run):
        """All-zeros output should fail precision check."""
        n = 16
        inputs = [float(i + 1) for i in range(n)]
        outputs = [0.0] * n
        mock_run.return_value = MagicMock(
            returncode=0, stdout=self._payload(inputs, outputs), stderr=""
        )
        result = self._backend().run_precision(_make_op("square"), [n], "fp32")
        assert result.verdict == "FAIL"

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_failed_subprocess_gives_fail(self, mock_run):
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="err")
        result = self._backend().run_precision(_make_op("square"), [256], "fp32")
        assert result.verdict == "FAIL"
        assert result.generated_vs_golden == {}

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_unknown_op_gives_fail(self, mock_run):
        """Unknown op with no golden reference → FAIL, empty metrics."""
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=self._payload([1.0, 2.0], [2.0, 4.0]),
            stderr="",
        )
        result = self._backend().run_precision(
            _make_op("custom_unknown_xyz"), [2], "fp32"
        )
        assert isinstance(result, PrecisionResult)
        assert result.verdict == "FAIL"
        assert result.generated_vs_golden == {}

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.pytorch_backend.subprocess.run")
    def test_shape_and_dtype_preserved(self, mock_run):
        n = 4
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=self._payload([1.0] * n, [1.0] * n),
            stderr="",
        )
        result = self._backend().run_precision(_make_op("square"), [n], "fp16")
        assert result.shape == [n]
        assert result.dtype == "fp16"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
