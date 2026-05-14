#!/usr/bin/env python3
"""Record and validate ops-registry-invoke workflow trace events.

The trace is an append-only JSONL file under the operator directory:
tests/reports/workflow_trace.jsonl. It is a process observation aid: it detects
missing events, bad ordering, wrong actor/skill dispatch, and tampered event
hash chains. It is not a cryptographic audit log unless the file is written to
trusted storage outside the editable workspace.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time
from typing import Any


TRACE_REL_PATH = Path("tests/reports/workflow_trace.jsonl")
AUDIT_SCHEMA_VERSION = 1
PASS_VALUES = {"pass", "passed", "success", "ok", "✅通过"}
START_VALUES = {"start", "started", "running", "in_progress"}

REQUIRED_EVENTS = {
    "cp2": [
        "workflow.start",
        "cp1.approved",
        "blackbox_design.start",
        "blackbox_design.pass",
        "code_dev.iter3.pass",
    ],
    "cp3": [
        "workflow.start",
        "cp1.approved",
        "blackbox_design.start",
        "blackbox_design.pass",
        "code_dev.iter3.pass",
        "cp2.approved",
        "whitebox_design.start",
        "whitebox_design.pass",
        "basic_acceptance.pass",
        "test_branch_merge.start",
        "test_branch_merge.pass",
    ],
}

EVENT_CONSTRAINTS = {
    "workflow.start": {"actor": "main_agent"},
    "cp1.approved": {"actor": "user"},
    "blackbox_design.start": {"actor": "ascendc-ops-tester", "skill_name": "ascendc-st-design"},
    "blackbox_design.pass": {"actor": "ascendc-ops-tester", "skill_name": "ascendc-st-design"},
    "code_dev.iter3.pass": {"actor": "main_agent"},
    "cp2.approved": {"actor": "user"},
    "whitebox_design.start": {"actor": "main_agent", "skill_name": "ascendc-whitebox-design"},
    "whitebox_design.pass": {"actor": "main_agent", "skill_name": "ascendc-whitebox-design"},
    "basic_acceptance.pass": {"actor": "ascendc-ops-tester"},
    "test_branch_merge.start": {"actor": "ascendc-ops-tester"},
    "test_branch_merge.pass": {"actor": "ascendc-ops-tester"},
}

BANNED_EVENT_TOKENS = ("1.4b", "C-Whitebox", "c-")


def normalize_status(value: Any) -> str:
    return str(value).strip().lower()


def is_pass(value: Any) -> bool:
    return normalize_status(value) in PASS_VALUES


def is_start(value: Any) -> bool:
    return normalize_status(value) in START_VALUES


def trace_path(operator_dir: Path) -> Path:
    return operator_dir / TRACE_REL_PATH


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_event(event: dict[str, Any]) -> str:
    data = {key: value for key, value in event.items() if key != "event_hash"}
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def hash_event(event: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_event(event).encode("utf-8")).hexdigest()


def resolve_operator_file(operator_dir: Path, rel_path: str, context: str, errors: list[str]) -> Path | None:
    if not rel_path or Path(rel_path).is_absolute():
        errors.append(f"{context}: path must be operator-relative: {rel_path or 'missing'}")
        return None
    path = (operator_dir / rel_path).resolve()
    try:
        path.relative_to(operator_dir.resolve())
    except ValueError:
        errors.append(f"{context}: path escapes operator directory: {rel_path}")
        return None
    if not path.is_file():
        errors.append(f"{context}: referenced file missing: {rel_path}")
        return None
    return path


def file_entries(operator_dir: Path, paths: list[str], field: str) -> list[dict[str, str]]:
    errors: list[str] = []
    entries: list[dict[str, str]] = []
    for rel_path in paths:
        path = resolve_operator_file(operator_dir, rel_path, f"emit {field}", errors)
        if path is not None:
            entries.append({"path": rel_path, "sha256": sha256_file(path)})
    if errors:
        raise ValueError("; ".join(errors))
    return entries


def load_trace(operator_dir: Path) -> tuple[list[dict[str, Any]], list[str]]:
    path = trace_path(operator_dir)
    errors: list[str] = []
    if not path.is_file():
        return [], [f"missing required file: {TRACE_REL_PATH}"]

    events: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                event = json.loads(stripped)
            except Exception as exc:  # noqa: BLE001 - validation output
                errors.append(f"{TRACE_REL_PATH}:{line_no}: invalid json: {exc}")
                continue
            if not isinstance(event, dict):
                errors.append(f"{TRACE_REL_PATH}:{line_no}: expected object")
                continue
            events.append(event)
    return events, errors


def append_event(
    operator_dir: Path,
    event_name: str,
    *,
    actor: str,
    status: str,
    skill_name: str | None,
    inputs: list[str],
    outputs: list[str],
    note: str | None,
) -> dict[str, Any]:
    trace = trace_path(operator_dir)
    trace.parent.mkdir(parents=True, exist_ok=True)

    existing, errors = load_trace(operator_dir) if trace.is_file() else ([], [])
    if errors:
        raise ValueError("; ".join(errors))

    entry: dict[str, Any] = {
        "schema_version": 1,
        "sequence": len(existing) + 1,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "event": event_name,
        "actor": actor,
        "status": status,
        "skill_name": skill_name,
        "inputs": file_entries(operator_dir, inputs, "input"),
        "outputs": file_entries(operator_dir, outputs, "output"),
        "prev_event_hash": existing[-1].get("event_hash", "") if existing else "",
    }
    if note:
        entry["note"] = note
    entry["event_hash"] = hash_event(entry)

    with trace.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    return entry


def validate_path_hashes(operator_dir: Path, event: dict[str, Any], field: str, context: str) -> list[str]:
    errors: list[str] = []
    entries = event.get(field, [])
    if not isinstance(entries, list):
        return [f"{context}: {field} must be a list"]
    for index, item in enumerate(entries):
        item_context = f"{context}: {field}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{item_context} must be an object")
            continue
        rel_path = str(item.get("path", "")).strip()
        path = resolve_operator_file(operator_dir, rel_path, item_context, errors)
        expected = str(item.get("sha256", "")).strip()
        if not expected:
            errors.append(f"{item_context}: missing sha256")
        elif path is not None:
            actual = sha256_file(path)
            if actual != expected:
                errors.append(f"{item_context}: sha256 mismatch for {rel_path} ({actual} != {expected})")
    return errors


def validate_trace(operator_dir: Path, stage: str) -> list[str]:
    events, errors = load_trace(operator_dir)
    if errors:
        return errors
    if not events:
        return [f"{TRACE_REL_PATH}: no events recorded"]

    first_event_name = str(events[0].get("event", "")).strip()
    if first_event_name != "workflow.start":
        errors.append(f"{TRACE_REL_PATH}: workflow.start must be the first trace event")

    previous_hash = ""
    first_index_by_event: dict[str, int] = {}
    for index, event in enumerate(events, start=1):
        context = f"{TRACE_REL_PATH}:{index}"
        sequence = event.get("sequence")
        if sequence != index:
            errors.append(f"{context}: expected sequence {index}, got {sequence or 'missing'}")

        event_name = str(event.get("event", "")).strip()
        if not event_name:
            errors.append(f"{context}: missing event")
        for banned in BANNED_EVENT_TOKENS:
            if banned in event_name:
                errors.append(f"{context}: banned legacy event token {banned}")

        expected_prev = event.get("prev_event_hash", "")
        if expected_prev != previous_hash:
            errors.append(f"{context}: prev_event_hash mismatch")
        expected_hash = event.get("event_hash")
        actual_hash = hash_event(event)
        if expected_hash != actual_hash:
            errors.append(f"{context}: event_hash mismatch")
        previous_hash = str(expected_hash or "")

        if event_name and event_name not in first_index_by_event:
            first_index_by_event[event_name] = index

        constraints = EVENT_CONSTRAINTS.get(event_name)
        if constraints:
            for key, expected_value in constraints.items():
                actual_value = event.get(key)
                if actual_value != expected_value:
                    errors.append(
                        f"{event_name}: expected {key} {expected_value}, got {actual_value or 'missing'}"
                    )

        status = event.get("status")
        if event_name.endswith(".start"):
            if not (is_start(status) or is_pass(status)):
                errors.append(f"{event_name}: expected started status, got {status or 'missing'}")
        elif event_name.endswith(".pass") or event_name.endswith(".approved"):
            if not is_pass(status):
                errors.append(f"{event_name}: expected passed status, got {status or 'missing'}")

        errors.extend(validate_path_hashes(operator_dir, event, "inputs", context))
        errors.extend(validate_path_hashes(operator_dir, event, "outputs", context))

    required = REQUIRED_EVENTS[stage]
    missing = [event for event in required if event not in first_index_by_event]
    for event_name in missing:
        errors.append(f"{TRACE_REL_PATH}: missing required event {event_name}")

    for previous, current in zip(required, required[1:]):
        if previous in first_index_by_event and current in first_index_by_event:
            if first_index_by_event[current] <= first_index_by_event[previous]:
                errors.append(
                    "event order violation: "
                    f"{current} must occur after {previous}"
                )

    return errors


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def summarize_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summary: list[dict[str, Any]] = []
    for event in events:
        summary.append(
            {
                "sequence": event.get("sequence"),
                "event": event.get("event"),
                "timestamp": event.get("timestamp"),
                "actor": event.get("actor"),
                "skill_name": event.get("skill_name"),
                "status": event.get("status"),
                "event_hash": event.get("event_hash"),
            }
        )
    return summary


def build_audit_snapshot(operator_dir: Path, stage: str) -> dict[str, Any]:
    events, load_errors = load_trace(operator_dir)
    validation_errors = validate_trace(operator_dir, stage)
    trace_file = trace_path(operator_dir)
    trace_hash = sha256_file(trace_file) if trace_file.is_file() else None

    if not validation_errors:
        status = "passed"
    elif load_errors and not events:
        status = "waiting"
    else:
        status = "failed"

    latest = events[-1] if events else {}
    return {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "observed_at": utc_now_iso(),
        "operator_dir": str(operator_dir.resolve()),
        "stage": stage,
        "trace_path": str(trace_file),
        "trace_sha256": trace_hash,
        "events_count": len(events),
        "latest_event": latest.get("event"),
        "latest_sequence": latest.get("sequence"),
        "latest_actor": latest.get("actor"),
        "latest_status": latest.get("status"),
        "status": status,
        "errors": validation_errors,
        "events": summarize_events(events),
    }


def append_audit_snapshot(audit_log: Path, snapshot: dict[str, Any]) -> None:
    audit_log.parent.mkdir(parents=True, exist_ok=True)
    with audit_log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(snapshot, ensure_ascii=False, sort_keys=True) + "\n")


def load_audit_log(audit_log: Path) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    if not audit_log.is_file():
        return [], [f"observer audit log missing: {audit_log}"]

    entries: list[dict[str, Any]] = []
    with audit_log.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                entry = json.loads(stripped)
            except Exception as exc:  # noqa: BLE001 - validation output
                errors.append(f"{audit_log}:{line_no}: invalid json: {exc}")
                continue
            if not isinstance(entry, dict):
                errors.append(f"{audit_log}:{line_no}: expected object")
                continue
            entries.append(entry)
    if not entries and not errors:
        errors.append(f"observer audit log is empty: {audit_log}")
    return entries, errors


def is_relative_to(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def parse_observed_at(entry: dict[str, Any], context: str, errors: list[str]) -> datetime | None:
    observed_at = str(entry.get("observed_at", "")).strip()
    if not observed_at:
        errors.append(f"{context}: missing observed_at")
        return None
    try:
        return datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"{context}: invalid observed_at {observed_at}")
        return None


def validate_audit_log(operator_dir: Path, stage: str, audit_log: Path) -> list[str]:
    errors: list[str] = []
    if is_relative_to(audit_log, operator_dir):
        errors.append("observer audit log must be outside the operator directory")

    entries, load_errors = load_audit_log(audit_log)
    errors.extend(load_errors)
    if load_errors:
        return errors

    operator_resolved = str(operator_dir.resolve())
    accepted_stages = {stage}
    if stage == "cp2":
        accepted_stages.add("cp3")

    relevant: list[tuple[int, dict[str, Any]]] = []
    previous_observed_at: datetime | None = None
    for index, entry in enumerate(entries, start=1):
        context = f"{audit_log}:{index}"
        if entry.get("schema_version") != AUDIT_SCHEMA_VERSION:
            errors.append(f"{context}: expected schema_version {AUDIT_SCHEMA_VERSION}")
        observed_at = parse_observed_at(entry, context, errors)
        if observed_at is not None and previous_observed_at is not None and observed_at < previous_observed_at:
            errors.append(f"{context}: observed_at moved backwards")
        if observed_at is not None:
            previous_observed_at = observed_at
        if entry.get("operator_dir") == operator_resolved and entry.get("stage") in accepted_stages:
            relevant.append((index, entry))

    if not relevant:
        errors.append(f"observer audit log has no entries for operator {operator_resolved} stage {stage}")
        return errors

    current_trace = trace_path(operator_dir)
    if current_trace.is_file():
        latest_trace_hash = relevant[-1][1].get("trace_sha256")
        current_trace_hash = sha256_file(current_trace)
        if latest_trace_hash != current_trace_hash:
            errors.append("observer audit log does not observe the current workflow_trace.jsonl state")

    required = REQUIRED_EVENTS[stage]
    first_seen: dict[str, int] = {}
    for audit_index, entry in relevant:
        events = entry.get("events", [])
        if not isinstance(events, list):
            errors.append(f"{audit_log}:{audit_index}: events must be a list")
            continue
        for item in events:
            if not isinstance(item, dict):
                continue
            event_name = str(item.get("event", "")).strip()
            if event_name in required and event_name not in first_seen:
                first_seen[event_name] = audit_index

    for event_name in required:
        if event_name not in first_seen:
            errors.append(f"observer audit log never observed required event {event_name}")

    for previous, current in zip(required, required[1:]):
        if previous in first_seen and current in first_seen:
            if first_seen[current] <= first_seen[previous]:
                errors.append(
                    "observer audit order violation: "
                    f"{current} must be first observed after {previous}"
                )

    return errors


def print_validation(operator_dir: Path, stage: str) -> int:
    errors = validate_trace(operator_dir, stage)
    if errors:
        print("STATUS: FAILED")
        for error in errors:
            print(f"- {error}")
        return 1
    events, _ = load_trace(operator_dir)
    print("STATUS: PASSED")
    print(f"stage: {stage}")
    print(f"operator: {operator_dir}")
    print(f"trace: {trace_path(operator_dir)}")
    print(f"events: {len(events)}")
    return 0


def print_audit_validation(operator_dir: Path, stage: str, audit_log: Path) -> int:
    errors = validate_audit_log(operator_dir, stage, audit_log)
    if errors:
        print("STATUS: FAILED")
        for error in errors:
            print(f"- {error}")
        return 1
    print("STATUS: PASSED")
    print(f"stage: {stage}")
    print(f"operator: {operator_dir}")
    print(f"audit_log: {audit_log}")
    return 0


def print_watch(operator_dir: Path, stage: str, audit_log: Path | None = None) -> int:
    snapshot = build_audit_snapshot(operator_dir, stage)
    if audit_log is not None:
        append_audit_snapshot(audit_log, snapshot)

    errors = list(snapshot.get("errors", []))
    if snapshot.get("status") == "waiting":
        print("STATUS: WAITING")
        for error in errors:
            print(f"- {error}")
        return 1

    latest = {
        "sequence": snapshot.get("latest_sequence"),
        "event": snapshot.get("latest_event"),
        "actor": snapshot.get("latest_actor"),
        "status": snapshot.get("latest_status"),
    }
    print(f"trace: {trace_path(operator_dir)}")
    print(f"events: {snapshot.get('events_count')}")
    if latest.get("event"):
        print(
            "latest: "
            f"#{latest.get('sequence')} {latest.get('event')} "
            f"actor={latest.get('actor')} status={latest.get('status')}"
        )
    if errors:
        print("STATUS: FAILED")
        for error in errors:
            print(f"- {error}")
        return 1
    print("STATUS: PASSED")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Observe ops-registry-invoke workflow trace events")
    subparsers = parser.add_subparsers(dest="command", required=True)

    emit_parser = subparsers.add_parser("emit", help="Append one workflow trace event")
    emit_parser.add_argument("operator_dir")
    emit_parser.add_argument("event")
    emit_parser.add_argument("--actor", required=True)
    emit_parser.add_argument("--status", default="passed")
    emit_parser.add_argument("--skill-name")
    emit_parser.add_argument("--input", action="append", default=[])
    emit_parser.add_argument("--output", action="append", default=[])
    emit_parser.add_argument("--note")

    validate_parser = subparsers.add_parser("validate", help="Validate workflow trace order and hash chain")
    validate_parser.add_argument("operator_dir")
    validate_parser.add_argument("--stage", choices=["cp2", "cp3"], required=True)

    audit_validate_parser = subparsers.add_parser(
        "audit-validate",
        help="Validate an external observer audit log for this workflow trace",
    )
    audit_validate_parser.add_argument("operator_dir")
    audit_validate_parser.add_argument("--stage", choices=["cp2", "cp3"], required=True)
    audit_validate_parser.add_argument("--audit-log", required=True)

    watch_parser = subparsers.add_parser("watch", help="Print current trace status, optionally in a loop")
    watch_parser.add_argument("operator_dir")
    watch_parser.add_argument("--stage", choices=["cp2", "cp3"], default="cp3")
    watch_parser.add_argument("--follow", action="store_true")
    watch_parser.add_argument("--interval", type=float, default=2.0)
    watch_parser.add_argument("--audit-log")

    args = parser.parse_args()
    operator_dir = Path(args.operator_dir)

    try:
        if args.command == "emit":
            entry = append_event(
                operator_dir,
                args.event,
                actor=args.actor,
                status=args.status,
                skill_name=args.skill_name,
                inputs=args.input,
                outputs=args.output,
                note=args.note,
            )
            print("STATUS: RECORDED")
            print(f"sequence: {entry['sequence']}")
            print(f"event: {entry['event']}")
            print(f"event_hash: {entry['event_hash']}")
            return 0
        if args.command == "validate":
            return print_validation(operator_dir, args.stage)
        if args.command == "audit-validate":
            return print_audit_validation(operator_dir, args.stage, Path(args.audit_log))
        if args.command == "watch":
            if not args.follow:
                return print_watch(
                    operator_dir,
                    args.stage,
                    Path(args.audit_log) if args.audit_log else None,
                )
            while True:
                print_watch(
                    operator_dir,
                    args.stage,
                    Path(args.audit_log) if args.audit_log else None,
                )
                sys.stdout.flush()
                time.sleep(args.interval)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - command line tool
        print("STATUS: FAILED")
        print(f"- {exc}")
        return 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
