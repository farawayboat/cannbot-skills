"""Tests for scripts/fusion_ops/experiment/qualifier.py

Covers:
- QualifyResult.is_qualified property
- QualifyResult.to_dict() serialisation
- qualify_operator: code not found → disqualified
- qualify_operator: compile failure (mock subprocess returncode=1) → disqualified
- qualify_operator: success path (mocked subprocess + EvalBackend)
- qualify_manifest: summary counts
"""

import sys
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.benchmarks.op_create.qualifier import (
    QualifyResult,
    qualify_operator,
    qualify_manifest,
)
from scripts.fusion_ops.experiment.manifest import OpEntry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_op(op_name: str = "rsqrt", repo: str = "ops-math", category: str = "elementwise") -> OpEntry:
    return OpEntry(op_name=op_name, repo=repo, category=category)


def _qualified_result(op_name: str = "rsqrt") -> QualifyResult:
    return QualifyResult(
        op_name=op_name,
        status="qualified",
        compile_ok=True,
        perf_baseline={"shape": [4, 1024], "dtype": "fp16", "original_cycles": 5000, "elapsed_ms": None, "status": "OK"},
    )


def _disqualified_result(op_name: str = "bad_op", reason: str = "failed") -> QualifyResult:
    return QualifyResult(
        op_name=op_name,
        status="disqualified",
        compile_ok=False,
        perf_baseline=None,
        reason=reason,
    )


# ---------------------------------------------------------------------------
# QualifyResult dataclass
# ---------------------------------------------------------------------------

class TestQualifyResult:
    def test_is_qualified_true(self):
        r = _qualified_result()
        assert r.is_qualified is True

    def test_is_qualified_false(self):
        r = _disqualified_result()
        assert r.is_qualified is False

    def test_to_dict_keys(self):
        r = _qualified_result()
        d = r.to_dict()
        assert set(d.keys()) == {"op_name", "status", "compile_ok", "perf_baseline", "reason"}

    def test_to_dict_qualified_values(self):
        r = _qualified_result("relu")
        d = r.to_dict()
        assert d["op_name"] == "relu"
        assert d["status"] == "qualified"
        assert d["compile_ok"] is True
        assert d["perf_baseline"] is not None

    def test_to_dict_disqualified_values(self):
        r = _disqualified_result("bad_op", reason="no files found")
        d = r.to_dict()
        assert d["op_name"] == "bad_op"
        assert d["status"] == "disqualified"
        assert d["compile_ok"] is False
        assert d["perf_baseline"] is None
        assert "no files found" in d["reason"]

    def test_reason_defaults_empty(self):
        r = QualifyResult(op_name="x", status="qualified", compile_ok=True, perf_baseline=None)
        assert r.reason == ""


# ---------------------------------------------------------------------------
# qualify_operator: code not found
# ---------------------------------------------------------------------------

class TestQualifyOperatorCodeNotFound:
    """When the operator directory has no .cpp or .h files → disqualified."""

    def test_empty_dir_disqualified(self, tmp_path):
        op = _make_op("missing_op")
        op_dir = tmp_path / "ops-math" / "elementwise" / "missing_op"
        op_dir.mkdir(parents=True)  # directory exists but is empty

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.cfg") as mock_cfg:
            mock_cfg.workspace_root = tmp_path
            result = qualify_operator(op, platform="ascend950", cann=Path("/fake/cann"))

        assert result.status == "disqualified"
        assert result.compile_ok is False
        assert not result.is_qualified

    def test_missing_dir_disqualified(self, tmp_path):
        op = _make_op("nonexistent_op")
        # Do NOT create the directory at all

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.cfg") as mock_cfg:
            mock_cfg.workspace_root = tmp_path
            result = qualify_operator(op, platform="ascend950", cann=Path("/fake/cann"))

        assert result.status == "disqualified"
        assert result.compile_ok is False

    def test_reason_mentions_directory(self, tmp_path):
        op = _make_op("no_files_op")
        op_dir = tmp_path / "ops-math" / "elementwise" / "no_files_op"
        op_dir.mkdir(parents=True)

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.cfg") as mock_cfg:
            mock_cfg.workspace_root = tmp_path
            result = qualify_operator(op, platform="ascend950", cann=Path("/fake/cann"))

        assert result.reason  # non-empty reason
        assert "no_files_op" in result.reason or ".cpp" in result.reason or ".h" in result.reason


# ---------------------------------------------------------------------------
# qualify_operator: compile failure
# ---------------------------------------------------------------------------

class TestQualifyOperatorCompileFailure:
    """When build.sh returns non-zero → disqualified."""

    def _setup_op_dir(self, tmp_path: Path, op_name: str) -> None:
        op_dir = tmp_path / "ops-math" / "elementwise" / op_name
        op_dir.mkdir(parents=True)
        (op_dir / f"{op_name}.cpp").write_text("// placeholder")

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.subprocess.run")
    def test_compile_failure_disqualified(self, mock_run, tmp_path):
        op = _make_op("broken_op")
        self._setup_op_dir(tmp_path, "broken_op")

        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="",
            stderr="fatal error: compilation failed",
        )

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.cfg") as mock_cfg:
            mock_cfg.workspace_root = tmp_path
            result = qualify_operator(op, platform="ascend950", cann=Path("/fake/cann"))

        assert result.status == "disqualified"
        assert result.compile_ok is False
        assert not result.is_qualified

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.subprocess.run")
    def test_compile_failure_reason_contains_error(self, mock_run, tmp_path):
        op = _make_op("broken_op2")
        self._setup_op_dir(tmp_path, "broken_op2")

        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="",
            stderr="undefined reference to foo",
        )

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.cfg") as mock_cfg:
            mock_cfg.workspace_root = tmp_path
            result = qualify_operator(op, platform="ascend950", cann=Path("/fake/cann"))

        assert "undefined reference" in result.reason or "Compile failed" in result.reason

    @patch(
        "scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.subprocess.run",
        side_effect=subprocess.TimeoutExpired("bash", 600),
    )
    def test_compile_timeout_disqualified(self, mock_run, tmp_path):
        op = _make_op("slow_op")
        op_dir = tmp_path / "ops-math" / "elementwise" / "slow_op"
        op_dir.mkdir(parents=True)
        (op_dir / "slow_op.cpp").write_text("// placeholder")

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.cfg") as mock_cfg:
            mock_cfg.workspace_root = tmp_path
            result = qualify_operator(op, platform="ascend950", cann=Path("/fake/cann"))

        assert result.status == "disqualified"
        assert result.compile_ok is False
        assert "timeout" in result.reason.lower() or "timed" in result.reason.lower()


# ---------------------------------------------------------------------------
# qualify_operator: success path
# ---------------------------------------------------------------------------

class TestQualifyOperatorSuccess:
    """When code exists, compile passes, and perf runs → qualified."""

    def _setup_op_dir(self, tmp_path: Path, op_name: str = "rsqrt") -> None:
        op_dir = tmp_path / "ops-math" / "elementwise" / op_name
        op_dir.mkdir(parents=True)
        (op_dir / f"{op_name}.cpp").write_text("// placeholder")
        (op_dir / f"{op_name}.h").write_text("// placeholder header")

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.subprocess.run")
    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base.EvalBackend.create")
    def test_qualified_when_compile_and_perf_ok(self, mock_create, mock_run, tmp_path):
        op = _make_op("rsqrt")
        self._setup_op_dir(tmp_path)

        mock_run.return_value = MagicMock(returncode=0, stdout="Build OK", stderr="")

        mock_backend = MagicMock()
        from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base import PerfResult
        mock_backend.run_perf.return_value = PerfResult(
            original_cycles=5000,
            generated_cycles=None,
            ratio=None,
            shape=[4, 1024],
            dtype="fp16",
            status="OK",
        )
        mock_create.return_value = mock_backend

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.cfg") as mock_cfg:
            mock_cfg.workspace_root = tmp_path
            result = qualify_operator(op, platform="ascend950", cann=Path("/fake/cann"))

        assert result.status == "qualified"
        assert result.compile_ok is True
        assert result.is_qualified is True

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.subprocess.run")
    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base.EvalBackend.create")
    def test_perf_baseline_contains_shape_and_dtype(self, mock_create, mock_run, tmp_path):
        op = _make_op("rsqrt")
        self._setup_op_dir(tmp_path)

        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        mock_backend = MagicMock()
        from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base import PerfResult
        mock_backend.run_perf.return_value = PerfResult(
            original_cycles=3000,
            shape=[4, 1024],
            dtype="fp16",
            status="OK",
        )
        mock_create.return_value = mock_backend

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.cfg") as mock_cfg:
            mock_cfg.workspace_root = tmp_path
            result = qualify_operator(
                op, platform="ascend950", cann=Path("/fake/cann"),
                baseline_shape=[4, 1024], baseline_dtype="fp16",
            )

        assert result.perf_baseline is not None
        assert result.perf_baseline["shape"] == [4, 1024]
        assert result.perf_baseline["dtype"] == "fp16"

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.subprocess.run")
    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base.EvalBackend.create")
    def test_compile_uses_soc_from_platform(self, mock_create, mock_run, tmp_path):
        """build.sh command should include the correct --soc= value."""
        op = _make_op("rsqrt")
        self._setup_op_dir(tmp_path)

        captured_cmds = []
        def capture(cmd, **kw):
            captured_cmds.append(cmd)
            return MagicMock(returncode=0, stdout="", stderr="")
        mock_run.side_effect = capture

        mock_backend = MagicMock()
        from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base import PerfResult
        mock_backend.run_perf.return_value = PerfResult(status="OK")
        mock_create.return_value = mock_backend

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.cfg") as mock_cfg:
            mock_cfg.workspace_root = tmp_path
            qualify_operator(op, platform="ascend950", cann=Path("/fake/cann"))

        assert captured_cmds
        assert "ascend950" in captured_cmds[0] or "--soc=" in captured_cmds[0]

    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.subprocess.run")
    @patch("scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base.EvalBackend.create")
    def test_default_baseline_shape_is_4x1024(self, mock_create, mock_run, tmp_path):
        op = _make_op("rsqrt")
        self._setup_op_dir(tmp_path)

        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        mock_backend = MagicMock()
        from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base import PerfResult
        mock_backend.run_perf.return_value = PerfResult(status="OK")
        mock_create.return_value = mock_backend

        with patch("scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.cfg") as mock_cfg:
            mock_cfg.workspace_root = tmp_path
            qualify_operator(op, platform="ascend950", cann=Path("/fake/cann"))

        call_args = mock_backend.run_perf.call_args
        assert call_args.kwargs.get("shape") == [4, 1024] or call_args[1].get("shape") == [4, 1024] or (
            len(call_args[0]) >= 2 and call_args[0][1] == [4, 1024]
        )


# ---------------------------------------------------------------------------
# qualify_manifest
# ---------------------------------------------------------------------------

class TestQualifyManifest:
    """qualify_manifest aggregates multiple qualify_operator calls."""

    def _mock_qualify(self, statuses: dict[str, str]):
        """Return a side_effect that yields QualifyResult based on op_name → status map."""
        def _side(op, **kw):
            s = statuses.get(op.op_name, "disqualified")
            return QualifyResult(
                op_name=op.op_name,
                status=s,
                compile_ok=(s == "qualified"),
                perf_baseline={"status": "OK"} if s == "qualified" else None,
            )
        return _side

    def test_summary_counts_qualified(self):
        ops = [_make_op("op_a"), _make_op("op_b"), _make_op("op_c")]
        statuses = {"op_a": "qualified", "op_b": "disqualified", "op_c": "qualified"}

        with patch(
            "scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.qualify_operator",
            side_effect=self._mock_qualify(statuses),
        ):
            manifest = qualify_manifest(ops, platform="ascend950", cann=Path("/fake/cann"))

        assert manifest["total_scanned"] == 3
        assert manifest["qualified"] == 2

    def test_summary_all_disqualified(self):
        ops = [_make_op("x"), _make_op("y")]
        statuses = {"x": "disqualified", "y": "disqualified"}

        with patch(
            "scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.qualify_operator",
            side_effect=self._mock_qualify(statuses),
        ):
            manifest = qualify_manifest(ops, platform="ascend950", cann=Path("/fake/cann"))

        assert manifest["qualified"] == 0
        assert manifest["total_scanned"] == 2

    def test_summary_all_qualified(self):
        ops = [_make_op("a"), _make_op("b")]
        statuses = {"a": "qualified", "b": "qualified"}

        with patch(
            "scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.qualify_operator",
            side_effect=self._mock_qualify(statuses),
        ):
            manifest = qualify_manifest(ops, platform="ascend910b", cann=Path("/fake/cann"))

        assert manifest["qualified"] == 2

    def test_manifest_contains_operators_dict(self):
        ops = [_make_op("relu"), _make_op("sigmoid")]
        statuses = {"relu": "qualified", "sigmoid": "disqualified"}

        with patch(
            "scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.qualify_operator",
            side_effect=self._mock_qualify(statuses),
        ):
            manifest = qualify_manifest(ops, platform="ascend950", cann=Path("/fake/cann"))

        assert "operators" in manifest
        assert "relu" in manifest["operators"]
        assert "sigmoid" in manifest["operators"]
        assert manifest["operators"]["relu"]["status"] == "qualified"
        assert manifest["operators"]["sigmoid"]["status"] == "disqualified"

    def test_manifest_platform_preserved(self):
        ops = [_make_op("tanh")]
        with patch(
            "scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.qualify_operator",
            side_effect=self._mock_qualify({"tanh": "qualified"}),
        ):
            manifest = qualify_manifest(ops, platform="ascend910b", cann=Path("/fake/cann"))

        assert manifest["platform"] == "ascend910b"

    def test_manifest_has_qualified_at_timestamp(self):
        ops = [_make_op("relu")]
        with patch(
            "scripts.fusion_ops.experiment.benchmarks.op_create.qualifier.qualify_operator",
            side_effect=self._mock_qualify({"relu": "qualified"}),
        ):
            manifest = qualify_manifest(ops, platform="ascend950", cann=Path("/fake/cann"))

        assert "qualified_at" in manifest
        # Should be an ISO 8601 string
        from datetime import datetime
        dt = datetime.fromisoformat(manifest["qualified_at"])
        assert dt is not None

    def test_empty_operator_list(self):
        manifest = qualify_manifest([], platform="ascend950", cann=Path("/fake/cann"))
        assert manifest["total_scanned"] == 0
        assert manifest["qualified"] == 0
        assert manifest["operators"] == {}


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
