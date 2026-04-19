import json
import subprocess
import sys
from pathlib import Path

from platforms.ascendc_operator_platform.app.models.job_state import OperatorJobState
from platforms.ascendc_operator_platform.app.runners.base import RunnerResult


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
        details = json.loads(proc.stdout) if proc.stdout else {}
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
