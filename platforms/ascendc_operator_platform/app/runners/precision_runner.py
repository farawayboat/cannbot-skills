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

    def _parse_final_json(self, stdout: str) -> dict[str, object]:
        payload = stdout.strip()
        if not payload:
            return {}

        decoder = json.JSONDecoder()
        for start in range(len(payload) - 1, -1, -1):
            if payload[start] != "{":
                continue
            try:
                details, end = decoder.raw_decode(payload[start:])
            except json.JSONDecodeError:
                continue
            if start + end == len(payload) and isinstance(details, dict):
                return details

        raise json.JSONDecodeError("No complete JSON object found", payload, 0)

    def run(self, state: OperatorJobState) -> RunnerResult:
        spec_path = Path(state.workspace_dir) / "spec.json"
        try:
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
        except subprocess.TimeoutExpired as exc:
            return RunnerResult(
                status="failed",
                details={"error": f"TimeoutExpired: {exc}"},
                stdout=exc.output or "",
                stderr=exc.stderr or "",
                returncode=-1,
            )

        try:
            details = self._parse_final_json(proc.stdout)
        except json.JSONDecodeError as exc:
            return RunnerResult(
                status="failed",
                details={"error": f"JSONDecodeError: {exc}"},
                stdout=proc.stdout,
                stderr=proc.stderr,
                returncode=proc.returncode,
            )

        status = "passed" if details.get("success") else "failed"
        return RunnerResult(
            status=status,
            details=details,
            stdout=proc.stdout,
            stderr=proc.stderr,
            returncode=proc.returncode,
        )
