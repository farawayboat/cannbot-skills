import json
import subprocess
import sys
from pathlib import Path

from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState
from platforms.ascendc_operator_platform.app.runners.base import RunnerResult


class FakeCompileRunner:
    def run(self, state: OperatorJobState) -> RunnerResult:
        return RunnerResult(
            status="passed",
            details={"job_id": state.job_id, "status": "passed"},
        )


class CompileScriptRunner:
    def __init__(self, script_path: Path | None = None, python_bin: str | None = None):
        self.script_path = script_path or (
            Path(__file__).resolve().parents[4]
            / "scripts"
            / "fusion_ops"
            / "gate"
            / "compile_test.py"
        )
        self.python_bin = python_bin or sys.executable

    def run(self, state: OperatorJobState) -> RunnerResult:
        try:
            proc = subprocess.run(
                [
                    self.python_bin,
                    str(self.script_path),
                    str(state.workspace_dir),
                    "--soc",
                    state.request.target_soc,
                    "--json",
                ],
                capture_output=True,
                text=True,
                timeout=900,
            )
        except subprocess.TimeoutExpired as exc:
            return RunnerResult(
                status="failed",
                details={"error": f"TimeoutExpired: {exc}"},
                stdout=exc.stdout or "",
                stderr=exc.stderr or "",
                returncode=-1,
            )

        try:
            details = json.loads(proc.stdout) if proc.stdout else {}
        except json.JSONDecodeError as exc:
            return RunnerResult(
                status="failed",
                details={"error": f"JSONDecodeError: {exc}"},
                stdout=proc.stdout,
                stderr=proc.stderr,
                returncode=proc.returncode,
            )

        status = (
            "passed"
            if details.get("compile", {}).get("compile_status") == "success"
            else "failed"
        )
        return RunnerResult(
            status=status,
            details=details,
            stdout=proc.stdout,
            stderr=proc.stderr,
            returncode=proc.returncode,
        )
