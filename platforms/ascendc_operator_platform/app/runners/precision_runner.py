import json
import subprocess
import sys
from pathlib import Path

from platforms.ascendc_operator_platform.app.runners.base import RunnerResult
from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState


class FakePrecisionRunner:
    def run(self, state: OperatorJobState) -> RunnerResult:
        return RunnerResult(
            status="passed",
            details={"job_id": state.job_id, "status": "passed"},
        )


class PrecisionScriptRunner:
    def __init__(self, script_path: Path | None = None, python_bin: str | None = None):
        self.script_path = script_path or (
            Path(__file__).resolve().parents[4] / "scripts" / "fusion_ops" / "precision_test.py"
        )
        self.python_bin = python_bin or sys.executable

    def run(self, state: OperatorJobState) -> RunnerResult:
        spec_path = Path(state.workspace_dir) / "spec.json"
        proc = subprocess.run(
            [
                self.python_bin,
                str(self.script_path),
                "--op-name",
                state.request.op_name,
                "--op-dir",
                str(state.workspace_dir),
                "--soc",
                state.request.target_soc,
                "--spec",
                str(spec_path),
                "--json",
            ],
            capture_output=True,
            text=True,
            timeout=1800,
        )
        details = json.loads(proc.stdout) if proc.stdout else {}
        status = "passed" if details.get("success") else "failed"
        return RunnerResult(
            status=status,
            details=details,
            stdout=proc.stdout,
            stderr=proc.stderr,
            returncode=proc.returncode,
        )
