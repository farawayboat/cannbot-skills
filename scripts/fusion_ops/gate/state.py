#!/usr/bin/env python3
"""workflow_state.json helpers for workflow ownership and transition checks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


StateDict = dict[str, object]

ALLOWED_CONFIRM_ACTORS = {"gate", "master-confirm"}
ALLOWED_FLAGS = {
    "spec_user_confirmed",
    "design_user_confirmed",
    "fragment_mode",
    "all_fragments_passed",
    "compile_passed",
    "precision_passed",
}
KNOWN_STEPS = {
    "D1",
    "D1.5",
    "D2",
    "D2-QC",
    "D2.5",
    "D2-CONFIRM",
    "D3",
    "D4",
    "D4.5",
    "D4.5a",
    "D4.5b",
    "D4.5c",
    "D5",
    "D5.1",
    "D6",
    "D7",
    "D7.1",
    "D8",
}
PRECONDITIONS = {
    "D2": {"steps": {"D1": "passed"}, "flags": {"spec_user_confirmed": True}},
    "D3": {"flags": {"cross_review_passed": True, "design_user_confirmed": True}},
    "D4.5c": {"steps": {"D4.5b": "passed"}, "flags": {"all_fragments_passed": True}},
    "D5": {"flags_blocked": {"fragment_mode": True}},
}


def load_state(path: Path) -> dict:
    """Load workflow state from JSON."""
    if not path.exists():
        return {"steps": {}, "flags": {}}

    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("workflow state must be a JSON object")

    steps = data.setdefault("steps", {})
    flags = data.setdefault("flags", {})
    if not isinstance(steps, dict):
        raise ValueError("workflow state 'steps' must be an object")
    if not isinstance(flags, dict):
        raise ValueError("workflow state 'flags' must be an object")

    for step_name, step_state in steps.items():
        if not isinstance(step_state, dict):
            raise ValueError(f"workflow state step '{step_name}' must be an object")

    return data


def _save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _ensure_known_step(step: str) -> None:
    if step not in KNOWN_STEPS:
        raise ValueError(f"Unknown step: {step}")


def _get_step_state(state: dict, step: str) -> dict:
    _ensure_known_step(step)
    steps = state.setdefault("steps", {})
    step_state = steps.setdefault(step, {})
    step_state.setdefault("status", "pending")
    return step_state


def can_enter_step(path: Path, step: str) -> tuple[bool, str]:
    """Check whether a step is currently allowed to start."""
    if step not in KNOWN_STEPS:
        return False, f"Unknown step: {step}"

    state = load_state(path)
    step_rules = PRECONDITIONS.get(step, {})
    flags = state.get("flags", {})
    steps = state.get("steps", {})

    for required_step, required_status in step_rules.get("steps", {}).items():
        actual_status = steps.get(required_step, {}).get("status", "pending")
        if actual_status != required_status:
            return False, f"{step} requires {required_step} == {required_status}"

    for flag_name, expected in step_rules.get("flags", {}).items():
        actual = flags.get(flag_name)
        if actual is not expected:
            return False, f"{step} requires {flag_name} == {expected}"

    for flag_name, blocked_value in step_rules.get("flags_blocked", {}).items():
        actual = flags.get(flag_name)
        if actual is blocked_value:
            return False, f"{step} blocked when {flag_name} == {blocked_value}"

    return True, ""


def start_step(path: Path, step: str, actor: str) -> None:
    """Move a step from pending to in_progress."""
    if actor != "master":
        raise ValueError("only actor='master' can start steps")

    allowed, reason = can_enter_step(path, step)
    if not allowed:
        raise ValueError(reason)

    state = load_state(path)
    step_state = _get_step_state(state, step)
    if step_state["status"] != "pending":
        raise ValueError(f"{step} must be pending before start")

    step_state["status"] = "in_progress"
    step_state["started_by"] = actor
    _save_state(path, state)


def pass_step(path: Path, step: str, actor: str, artifacts: list[str] | None = None) -> None:
    """Move a step from in_progress to passed."""
    if actor != "gate":
        raise ValueError("only actor='gate' can pass steps")

    state = load_state(path)
    step_state = _get_step_state(state, step)
    if step_state["status"] not in {"in_progress", "passed"}:
        raise ValueError(f"{step} must be in_progress or passed before pass")

    step_state["status"] = "passed"
    step_state["passed_by"] = actor
    if artifacts is not None:
        step_state["artifacts"] = list(artifacts)
    _save_state(path, state)


def confirm_flag(path: Path, flag: str, value: bool, actor: str) -> None:
    """Persist a confirmed flag value."""
    if actor not in ALLOWED_CONFIRM_ACTORS:
        raise ValueError("only actor in {'gate', 'master-confirm'} can confirm flags")
    if flag == "cross_review_passed":
        raise ValueError("cross_review_passed must be written via confirm-cross-review")
    if flag not in ALLOWED_FLAGS:
        raise ValueError(f"Unknown flag: {flag}")

    state = load_state(path)
    flags = state.setdefault("flags", {})
    flags[flag] = value
    _save_state(path, state)


def confirm_cross_review(path: Path, review_path: Path, actor: str) -> None:
    """Persist cross_review_passed only when the review artifact verdict is PASS."""
    if actor != "gate":
        raise ValueError("only actor='gate' can confirm cross review")
    if not review_path.exists():
        raise FileNotFoundError(f"cross review artifact not found: {review_path}")

    with review_path.open(encoding="utf-8") as handle:
        review = json.load(handle)
    verdict = review.get("verdict")
    if verdict != "PASS":
        raise ValueError("cross review requires verdict=PASS")

    state = load_state(path)
    flags = state.setdefault("flags", {})
    flags["cross_review_passed"] = True
    _save_state(path, state)


def derive_fragment_mode(path: Path, design_path: Path, actor: str) -> bool:
    """Derive fragment_mode from design.md and persist it into workflow state."""
    from scripts.fusion_ops.gate.direct_invoke import (
        extract_markdown_section,
        parse_fragment_table_from_kernel_decomposition,
    )

    if actor != "gate":
        raise ValueError("only actor='gate' can derive fragment_mode")
    if not design_path.exists():
        raise FileNotFoundError(f"design.md not found: {design_path}")

    design_text = design_path.read_text(encoding="utf-8", errors="replace")
    decomposition_section = extract_markdown_section(design_text, "## Kernel Decomposition")
    fragment_names = parse_fragment_table_from_kernel_decomposition(design_text)
    if decomposition_section is not None and not fragment_names:
        raise ValueError("Kernel Decomposition is present but Fragment Table is missing or invalid")

    fragment_mode = bool(fragment_names)

    state = load_state(path)
    flags = state.setdefault("flags", {})
    flags["fragment_mode"] = fragment_mode
    _save_state(path, state)
    return fragment_mode


def _parse_bool(raw: str) -> bool:
    normalized = raw.strip().lower()
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    raise ValueError("--value must be true or false")


def main() -> int:
    parser = argparse.ArgumentParser(description="workflow_state.json transition helper")
    subparsers = parser.add_subparsers(dest="command", required=True)

    start_parser = subparsers.add_parser("start", help="mark a step in progress")
    start_parser.add_argument("--state-file", required=True, type=Path)
    start_parser.add_argument("--step", required=True)
    start_parser.add_argument("--actor", required=True)

    pass_parser = subparsers.add_parser("pass", help="mark a step passed")
    pass_parser.add_argument("--state-file", required=True, type=Path)
    pass_parser.add_argument("--step", required=True)
    pass_parser.add_argument("--actor", required=True)
    pass_parser.add_argument("--artifact", action="append", default=[])

    confirm_parser = subparsers.add_parser("confirm", help="confirm a workflow flag")
    confirm_parser.add_argument("--state-file", required=True, type=Path)
    confirm_parser.add_argument("--flag", required=True)
    confirm_parser.add_argument("--value", required=True)
    confirm_parser.add_argument("--actor", required=True)

    confirm_cross_review_parser = subparsers.add_parser(
        "confirm-cross-review",
        help="confirm cross_review_passed from cross_review_design.json",
    )
    confirm_cross_review_parser.add_argument("--state-file", required=True, type=Path)
    confirm_cross_review_parser.add_argument("--review", required=True, type=Path)
    confirm_cross_review_parser.add_argument("--actor", required=True)

    derive_fragment_mode_parser = subparsers.add_parser(
        "derive-fragment-mode",
        help="derive fragment_mode from design.md and persist it",
    )
    derive_fragment_mode_parser.add_argument("--state-file", required=True, type=Path)
    derive_fragment_mode_parser.add_argument("--design", required=True, type=Path)
    derive_fragment_mode_parser.add_argument("--actor", required=True)

    check_parser = subparsers.add_parser("check", help="check whether a step can start")
    check_parser.add_argument("--state-file", required=True, type=Path)
    check_parser.add_argument("--step", required=True)

    args = parser.parse_args()

    try:
        if args.command == "start":
            start_step(args.state_file, args.step, args.actor)
            print(f"started {args.step}")
            return 0

        if args.command == "pass":
            artifacts = args.artifact or None
            pass_step(args.state_file, args.step, args.actor, artifacts=artifacts)
            print(f"passed {args.step}")
            return 0

        if args.command == "confirm":
            confirm_flag(args.state_file, args.flag, _parse_bool(args.value), args.actor)
            print(f"confirmed {args.flag}")
            return 0

        if args.command == "confirm-cross-review":
            confirm_cross_review(args.state_file, args.review, args.actor)
            print("confirmed cross_review_passed")
            return 0

        if args.command == "derive-fragment-mode":
            fragment_mode = derive_fragment_mode(args.state_file, args.design, args.actor)
            print(f"fragment_mode={str(fragment_mode).lower()}")
            return 0

        allowed, reason = can_enter_step(args.state_file, args.step)
        if allowed:
            print(f"{args.step}: allowed")
            return 0

        print(f"{args.step}: blocked: {reason}")
        return 1
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
