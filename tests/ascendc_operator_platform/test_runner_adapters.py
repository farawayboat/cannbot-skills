from pathlib import Path
import json
import subprocess
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from platforms.ascendc_operator_platform.app.models.job_state import (
    JobStatus,
    OperatorJobState,
)
from platforms.ascendc_operator_platform.app.models.request_spec import RequestSpec
from platforms.ascendc_operator_platform.app.runners.compile_runner import (
    CompileScriptRunner,
)
from platforms.ascendc_operator_platform.app.runners.precision_runner import (
    PrecisionScriptRunner,
)


def test_compile_runner_invokes_compile_test_script(monkeypatch, tmp_path: Path):
    observed = {}

    class DummyProcess:
        returncode = 0
        stdout = json.dumps(
            {
                "op_name": "demo",
                "compile": {
                    "compile_status": "success",
                    "errors": [],
                    "warnings": [],
                },
            }
        )
        stderr = ""

    def fake_run(cmd, capture_output, text, timeout):
        observed["cmd"] = cmd
        return DummyProcess()

    monkeypatch.setattr("subprocess.run", fake_run)
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.READY_FOR_COMPILE,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir=str(tmp_path / "demo"),
    )

    result = CompileScriptRunner().run(state)

    assert observed["cmd"][0].endswith("python3") or "python" in observed["cmd"][0]
    assert "compile_test.py" in observed["cmd"][1]
    assert observed["cmd"][2] == state.workspace_dir
    assert result.status == "passed"
    assert result.details["compile"]["compile_status"] == "success"


def test_compile_runner_returns_failed_result_for_invalid_json(monkeypatch, tmp_path: Path):
    class DummyProcess:
        returncode = 0
        stdout = "not-json"
        stderr = "compiler output was malformed"

    def fake_run(cmd, capture_output, text, timeout):
        return DummyProcess()

    monkeypatch.setattr("subprocess.run", fake_run)
    state = OperatorJobState(
        job_id="job-002",
        session_id="session-002",
        status=JobStatus.READY_FOR_COMPILE,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir=str(tmp_path / "demo"),
    )

    result = CompileScriptRunner().run(state)

    assert result.status == "failed"
    assert result.stdout == "not-json"
    assert result.stderr == "compiler output was malformed"
    assert result.returncode == 0
    assert "JSONDecodeError" in result.details["error"]


def test_precision_runner_invokes_precision_test_script(monkeypatch, tmp_path: Path):
    observed = {}

    class DummyProcess:
        returncode = 0
        stdout = json.dumps(
            {
                "op_name": "demo",
                "success": True,
                "failure_type": None,
                "precision_summary": {"test_results": []},
            }
        )
        stderr = ""

    def fake_run(cmd, capture_output, text, timeout):
        observed["cmd"] = cmd
        return DummyProcess()

    monkeypatch.setattr("subprocess.run", fake_run)
    state = OperatorJobState(
        job_id="job-001",
        session_id="session-001",
        status=JobStatus.READY_FOR_PRECISION,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir=str(tmp_path / "demo"),
    )

    result = PrecisionScriptRunner().run(state)

    assert observed["cmd"][0].endswith("python3") or "python" in observed["cmd"][0]
    assert "precision_test.py" in observed["cmd"][1]
    assert observed["cmd"][2:4] == ["--op-name", "demo"]
    assert observed["cmd"][4:6] == ["--op-dir", state.workspace_dir]
    assert observed["cmd"][6:8] == ["--soc", "ascend950"]
    assert observed["cmd"][8:10] == ["--spec", str(Path(state.workspace_dir) / "spec.json")]
    assert observed["cmd"][10] == "--json"
    assert result.status == "passed"
    assert result.details["success"] is True


def test_precision_runner_parses_final_json_from_mixed_stdout(monkeypatch, tmp_path: Path):
    class DummyProcess:
        returncode = 0
        stdout = "\n".join(
            [
                "[precision] generating test cases",
                "[precision] running ttk",
                json.dumps(
                    {
                        "op_name": "demo",
                        "success": True,
                        "failure_type": None,
                        "precision_summary": {"test_results": []},
                    },
                    indent=2,
                ),
            ]
        )
        stderr = ""

    def fake_run(cmd, capture_output, text, timeout):
        return DummyProcess()

    monkeypatch.setattr("subprocess.run", fake_run)
    state = OperatorJobState(
        job_id="job-003",
        session_id="session-003",
        status=JobStatus.READY_FOR_PRECISION,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir=str(tmp_path / "demo"),
    )

    result = PrecisionScriptRunner().run(state)

    assert result.status == "passed"
    assert result.details["op_name"] == "demo"
    assert result.details["success"] is True


def test_precision_runner_returns_failed_result_on_timeout(monkeypatch, tmp_path: Path):
    def fake_run(cmd, capture_output, text, timeout):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=timeout, output="partial log", stderr="timed out")

    monkeypatch.setattr("subprocess.run", fake_run)
    state = OperatorJobState(
        job_id="job-004",
        session_id="session-004",
        status=JobStatus.READY_FOR_PRECISION,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir=str(tmp_path / "demo"),
    )

    result = PrecisionScriptRunner().run(state)

    assert result.status == "failed"
    assert "TimeoutExpired" in result.details["error"]
    assert result.stdout == "partial log"
    assert result.stderr == "timed out"


def test_precision_runner_returns_failed_result_on_malformed_stdout(monkeypatch, tmp_path: Path):
    class DummyProcess:
        returncode = 0
        stdout = "[precision] output without a JSON blob"
        stderr = "garbled output"

    def fake_run(cmd, capture_output, text, timeout):
        return DummyProcess()

    monkeypatch.setattr("subprocess.run", fake_run)
    state = OperatorJobState(
        job_id="job-005",
        session_id="session-005",
        status=JobStatus.READY_FOR_PRECISION,
        request=RequestSpec(
            op_name="demo",
            goal_type="create",
            target_soc="ascend950",
            kernel_mode="regbase",
            math_definition="y=x",
        ),
        workspace_dir=str(tmp_path / "demo"),
    )

    result = PrecisionScriptRunner().run(state)

    assert result.status == "failed"
    assert "JSONDecodeError" in result.details["error"]
    assert result.stdout == "[precision] output without a JSON blob"
    assert result.stderr == "garbled output"
