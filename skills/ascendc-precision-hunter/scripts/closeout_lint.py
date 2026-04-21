#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from state_cli import LEGACY_SINGLE_AGENT_ERROR, load_state


CONFIRMED_VERDICTS = {"confirmed_fixed", "confirmed_unblocked"}


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


def lint_closeout(state: dict[str, Any], merged: dict[str, Any], recheck: dict[str, Any] | None) -> list[str]:
    errors: list[str] = []
    mode = str(state.get("mode") or "")
    strategy = str(state.get("strategy") or merged.get("strategy") or "").strip()
    rounds = state.get("rounds") or []

    if mode != "multi-agent":
        errors.append("precision-hunter closeout requires multi-agent mode")
        if mode == "single-agent":
            errors.append(LEGACY_SINGLE_AGENT_ERROR)

    if not rounds:
        errors.append("preflight blocked or non-executed runs cannot close out as hunter")
        errors.append("state must contain at least one round before closeout")
        return errors

    latest_round = rounds[-1]
    scout_summary = str(((latest_round.get("scout_burst") or {}).get("summary")) or "").strip()
    if not scout_summary:
        errors.append("latest round is missing scout_burst.summary")
    for field in ("wave1_result", "wave2_result", "round_outcome", "next_round_action"):
        value = str(latest_round.get(field) or "").strip()
        if not value:
            errors.append(f"latest round is missing {field}")

    best_verdict = str(merged.get("best_verdict") or "").strip()

    if best_verdict in CONFIRMED_VERDICTS:
        if recheck is None:
            errors.append("confirmed verdict requires clean recheck evidence")
        else:
            confidence = str(recheck.get("confidence") or "").strip()
            if confidence not in CONFIRMED_VERDICTS:
                errors.append("clean recheck evidence must carry confirmed confidence")

    if best_verdict == "candidate_fixed":
        next_action = str(latest_round.get("next_round_action") or "").strip()
        if next_action in {"ready_to_close", "memory_write_pattern"}:
            errors.append("candidate_fixed cannot skip clean recheck and close directly")

    if strategy == "decomposition-first":
        target_case = state.get("target_case") or merged.get("target_case") or {}
        coverage = state.get("decomposition_coverage") or merged.get("decomposition_coverage") or []
        first_failing_unit = merged.get("first_failing_unit") or {}
        assembly_readiness = merged.get("assembly_readiness") or {}

        if not isinstance(target_case, dict) or not str(target_case.get("case_id") or "").strip():
            errors.append("decomposition-first closeout requires target case")

        if not isinstance(coverage, list) or not coverage:
            errors.append("decomposition-first closeout requires decomposition coverage")

        if not isinstance(assembly_readiness, dict) or not str(assembly_readiness.get("status") or "").strip():
            errors.append("assembly readiness must be recorded")
        else:
            if best_verdict in {"candidate_fixed", *CONFIRMED_VERDICTS} and assembly_readiness.get("status") != "ready_to_assemble":
                errors.append("decomposition-first closeout requires assembly readiness to reach ready_to_assemble")
            if assembly_readiness.get("status") != "ready_to_assemble":
                if not isinstance(first_failing_unit, dict) or not str(first_failing_unit.get("unit_id") or "").strip():
                    errors.append("first failing unit must be recorded")

    return errors


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Lint precision hunter closeout artifacts")
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--merged-report", type=Path, required=True)
    parser.add_argument("--recheck-report", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        state = load_state(args.state)
        merged = load_json(args.merged_report)
        recheck = load_json(args.recheck_report) if args.recheck_report is not None else None
        errors = lint_closeout(state, merged, recheck)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1

    if errors:
        sys.stderr.write("\n".join(errors) + "\n")
        return 1

    sys.stdout.write(json.dumps({"status": "ok"}, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
