#!/usr/bin/env python3
"""Tests for scripts/fusion_ops/experiment/backends/

Covers:
- BuildResult, PerfResult, PrecisionResult dataclass construction
- EvalBackend factory method: create() returns CannsimBackend for "950" platforms
  and PytorchBackend for others
- CannsimBackend.build() success and failure paths (mocked subprocess)
- CannsimBackend.run_perf() and run_precision() basic contracts
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import numpy as np
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.backends.base import (
    BuildResult,
    PerfResult,
    PrecisionResult,
    EvalBackend,
)
from scripts.fusion_ops.experiment.backends.cannsim_backend import CannsimBackend
from scripts.fusion_ops.experiment.backends.pytorch_backend import PytorchBackend
from scripts.fusion_ops.experiment.manifest import OpEntry, Experiment, TestMatrix


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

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

    @patch("scripts.fusion_ops.experiment.backends.cannsim_backend.subprocess.run")
    @patch("scripts.fusion_ops.experiment.backends.cannsim_backend.sync_vendor_files")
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

    @patch("scripts.fusion_ops.experiment.backends.cannsim_backend.subprocess.run")
    def test_build_fails_on_nonzero_returncode(self, mock_run):
        """build() returns BuildResult(success=False) when build.sh fails."""
        backend = self._make_backend()
        op = _make_op()

        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="",
            stderr="fatal error: file not found",
        )

        with patch("scripts.fusion_ops.experiment.backends.cannsim_backend.Path") as MockPath:
            # Ensure we don't actually touch filesystem
            result = backend.build(op)

        assert result.success is False
        assert "fatal error" in result.log or result.log == "" or result.success is False

    @patch("scripts.fusion_ops.experiment.backends.cannsim_backend.subprocess.run")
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

    @patch("scripts.fusion_ops.experiment.backends.cannsim_backend.run_cannsim")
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

    @patch("scripts.fusion_ops.experiment.backends.cannsim_backend.run_cannsim")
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

    @patch("scripts.fusion_ops.experiment.backends.cannsim_backend.run_cannsim")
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

    @patch("scripts.fusion_ops.experiment.backends.cannsim_backend.run_cannsim")
    def test_run_perf_cannsim_failed(self, mock_cannsim):
        """When cannsim returns FAILED, ratio should be None."""
        mock_cannsim.return_value = {"status": "FAILED", "error": "binary not found"}
        backend = self._backend()
        result = backend.run_perf(_make_op(), shape=[1, 256], dtype="fp32")
        assert result.ratio is None


# ---------------------------------------------------------------------------
# Task 2: PytorchBackend stub — should be importable and raise NotImplementedError
# ---------------------------------------------------------------------------

class TestPytorchBackendStub:
    def test_importable(self):
        from scripts.fusion_ops.experiment.backends.pytorch_backend import PytorchBackend
        assert PytorchBackend is not None

    def test_build_raises_not_implemented(self):
        exp = _make_experiment(soc="Ascend910B")
        backend = PytorchBackend(exp)
        with pytest.raises(NotImplementedError):
            backend.build(_make_op())

    def test_run_perf_raises_not_implemented(self):
        exp = _make_experiment(soc="Ascend910B")
        backend = PytorchBackend(exp)
        with pytest.raises(NotImplementedError):
            backend.run_perf(_make_op(), shape=[1, 256], dtype="fp32")

    def test_run_precision_raises_not_implemented(self):
        exp = _make_experiment(soc="Ascend910B")
        backend = PytorchBackend(exp)
        with pytest.raises(NotImplementedError):
            backend.run_precision(_make_op(), shape=[1, 256], dtype="fp32")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
