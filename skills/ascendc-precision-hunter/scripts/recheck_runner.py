#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


RUNTIME_LIKE_SYMPTOMS = {"aic_error", "hang_timeout", "no_output"}
AIC_KEYWORDS = ("aic error", "aicerror", "core exception")
CONFIRMED_STATUSES = {"confirmed_fixed", "confirmed_unblocked"}
VALID_SYMPTOM_KINDS = ("numeric_mismatch", "aic_error", "hang_timeout", "no_output", "mixed")


def run_command(command: str, cwd: Path, timeout_seconds: int) -> dict[str, Any]:
    started_at = time.monotonic()
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            shell=True,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds,
        )
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        elapsed_seconds = time.monotonic() - started_at
        stdout = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout.decode("utf-8", errors="replace") if exc.stdout else "")
        stderr = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr.decode("utf-8", errors="replace") if exc.stderr else "")
        return {
            "command": command,
            "returncode": None,
            "timed_out": True,
            "timeout_seconds": timeout_seconds,
            "stdout": stdout,
            "stderr": stderr,
            "elapsed_seconds": round(elapsed_seconds, 3),
        }

    elapsed_seconds = time.monotonic() - started_at
    return {
        "command": command,
        "returncode": result.returncode,
        "timed_out": timed_out,
        "timeout_seconds": timeout_seconds,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "elapsed_seconds": round(elapsed_seconds, 3),
    }


def detect_aic_error(stdout: str, stderr: str) -> bool:
    combined = f"{stdout}\n{stderr}".lower()
    return any(keyword in combined for keyword in AIC_KEYWORDS)


def detect_runtime_symptom(build_result: dict[str, Any], run_result: dict[str, Any], missing_outputs: list[str]) -> str:
    for result in (build_result, run_result):
        if result["timed_out"]:
            return "hang_timeout"
        if detect_aic_error(result["stdout"], result["stderr"]):
            return "aic_error"
    if missing_outputs:
        return "no_output"
    return ""


def verify_result_passed(result: dict[str, Any]) -> bool:
    if result["timed_out"]:
        return False
    combined = "\n".join(part for part in (result["stdout"], result["stderr"]) if part).strip()
    if result["returncode"] != 0:
        return False
    if not combined:
        return False
    lines = [line.strip().upper() for line in combined.splitlines() if line.strip()]
    saw_pass = False
    for line in lines:
        if line == "FAIL" or line.startswith("FAIL ") or line.endswith(" FAIL"):
            return False
        if line.startswith("[FAIL]"):
            return False
        if line == "PASS" or line.startswith("PASS ") or line.endswith(" PASS"):
            saw_pass = True
        if line.startswith("[PASS]"):
            saw_pass = True
    return saw_pass


def classify_confidence(
    symptom_kind: str,
    build_ok: bool,
    run_ok: bool,
    outputs_ok: bool,
    verify_present: bool,
    verify_ok: bool | None,
) -> str:
    if not build_ok or not run_ok or not outputs_ok:
        return "candidate_fixed"
    if verify_present:
        return "confirmed_fixed" if verify_ok else "candidate_fixed"
    if symptom_kind in RUNTIME_LIKE_SYMPTOMS:
        return "confirmed_unblocked"
    return "candidate_fixed"


def status_from_confidence(confidence: str) -> str:
    return "pass" if confidence in CONFIRMED_STATUSES else "fail"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a clean-workspace precision recheck")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--symptom-kind", choices=VALID_SYMPTOM_KINDS, required=True)
    parser.add_argument("--build-cmd", required=True)
    parser.add_argument("--run-cmd", required=True)
    parser.add_argument("--verify-cmd")
    parser.add_argument("--required-output", action="append", default=[])
    parser.add_argument("--timeout-seconds", type=int, default=300)
    return parser


def build_report(
    *,
    workspace: Path,
    symptom_kind: str,
    build_result: dict[str, Any],
    run_result: dict[str, Any],
    run_executed: bool,
    verify_result: dict[str, Any] | None,
    required_outputs: list[str],
    elapsed_seconds: float,
) -> dict[str, Any]:
    missing_outputs = [path for path in required_outputs if not (workspace / path).exists()]
    build_ok = not build_result["timed_out"] and build_result["returncode"] == 0 and not detect_aic_error(
        build_result["stdout"], build_result["stderr"]
    )
    run_ok = not run_result["timed_out"] and run_result["returncode"] == 0 and not detect_aic_error(
        run_result["stdout"], run_result["stderr"]
    )
    outputs_ok = not missing_outputs
    verify_ok = None if verify_result is None else verify_result_passed(verify_result)
    confidence = classify_confidence(
        symptom_kind,
        build_ok,
        run_ok,
        outputs_ok,
        verify_result is not None,
        verify_ok,
    )
    runtime_symptom = detect_runtime_symptom(build_result, run_result, missing_outputs)
    failed_cases: list[str] = []
    if build_result["timed_out"]:
        failed_cases.append("build timed out")
    elif build_result["returncode"] not in (0, None) or detect_aic_error(build_result["stdout"], build_result["stderr"]):
        failed_cases.append(f"build failed: {build_result['returncode']}")

    if run_result["timed_out"]:
        failed_cases.append("run timed out")
    elif run_result["returncode"] not in (0, None) or detect_aic_error(run_result["stdout"], run_result["stderr"]):
        failed_cases.append(f"run failed: {run_result['returncode']}")

    if run_executed:
        failed_cases.extend(f"missing required output: {path}" for path in missing_outputs)

    if verify_result is not None and not verify_ok:
        failed_cases.append("verify failed")

    return {
        "status": status_from_confidence(confidence),
        "confidence": confidence,
        "symptom_kind": symptom_kind,
        "runtime_symptom": runtime_symptom,
        "failed_cases": failed_cases,
        "elapsed_seconds": round(elapsed_seconds, 3),
        "workspace": str(workspace),
        "required_outputs": required_outputs,
        "build": build_result,
        "run": run_result,
        "verify": verify_result,
    }


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.workspace.exists():
        parser.error(f"workspace does not exist: {args.workspace}")
    if not args.workspace.is_dir():
        parser.error(f"workspace must be a directory: {args.workspace}")

    started = time.monotonic()
    build_result = run_command(args.build_cmd, args.workspace, args.timeout_seconds)
    run_result = {
        "command": args.run_cmd,
        "returncode": None,
        "timed_out": False,
        "timeout_seconds": args.timeout_seconds,
        "stdout": "",
        "stderr": "",
        "elapsed_seconds": 0.0,
    }
    verify_result: dict[str, Any] | None = None
    run_executed = False

    if not build_result["timed_out"] and build_result["returncode"] == 0 and not detect_aic_error(
        build_result["stdout"], build_result["stderr"]
    ):
        run_result = run_command(args.run_cmd, args.workspace, args.timeout_seconds)
        run_executed = True

    build_ok = not build_result["timed_out"] and build_result["returncode"] == 0 and not detect_aic_error(
        build_result["stdout"], build_result["stderr"]
    )
    run_ok = not run_result["timed_out"] and run_result["returncode"] == 0 and not detect_aic_error(
        run_result["stdout"], run_result["stderr"]
    )
    missing_outputs = [path for path in args.required_output if not (args.workspace / path).exists()]
    outputs_ok = not missing_outputs

    if build_ok and run_ok and outputs_ok and args.verify_cmd:
        verify_result = run_command(args.verify_cmd, args.workspace, args.timeout_seconds)

    report = build_report(
        workspace=args.workspace,
        symptom_kind=args.symptom_kind,
        build_result=build_result,
        run_result=run_result,
        run_executed=run_executed,
        verify_result=verify_result,
        required_outputs=args.required_output,
        elapsed_seconds=time.monotonic() - started,
    )

    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
