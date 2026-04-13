#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_EXECUTION_LIMITS = {
    "hypotheses_per_round": 3,
    "attempts_per_hypothesis": 3,
    "next_round_requires_new_evidence": True,
}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
        tmp_path = Path(handle.name)
    os.replace(tmp_path, path)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def merge_patch(base: Any, patch: Any) -> Any:
    if isinstance(base, dict) and isinstance(patch, dict):
        merged = dict(base)
        for key, value in patch.items():
            merged[key] = merge_patch(merged.get(key), value)
        return merged
    return patch


def build_session_id(op_name: str) -> str:
    timestamp = now_iso().replace(":", "-")
    return f"pl-{timestamp}-{op_name}"


def build_initial_state(
    state_path: Path,
    op_name: str,
    symptom_kind: str,
    *,
    workspace_root: str | None = None,
    symptom_fingerprint: str = "",
) -> dict[str, Any]:
    timestamp = now_iso()
    session: dict[str, Any] = {
        "id": build_session_id(op_name),
        "op_name": op_name,
        "started_at": timestamp,
        "updated_at": timestamp,
        "status": "running",
        "state_path": str(state_path),
    }
    if workspace_root is not None:
        session["workspace_root"] = workspace_root

    return {
        "schema_version": "1",
        "session": session,
        "symptom_kind": symptom_kind,
        "symptom_fingerprint": symptom_fingerprint,
        "memory_hits_used": [],
        "rounds": [],
        "execution_limits": dict(DEFAULT_EXECUTION_LIMITS),
    }


def write_state(state_path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    payload = dict(payload)
    session = dict(payload.get("session", {}))
    session["updated_at"] = now_iso()
    payload["session"] = session
    atomic_write_json(state_path, payload)
    return payload


def read_state(state_path: Path) -> dict[str, Any]:
    if not state_path.exists():
        raise FileNotFoundError(f"state file does not exist: {state_path}")
    payload = load_json(state_path)
    if not isinstance(payload, dict):
        raise ValueError("state file must contain a JSON object")
    return payload


def cmd_init(args: argparse.Namespace) -> int:
    payload = build_initial_state(
        args.state_path,
        args.op_name,
        args.symptom_kind,
        workspace_root=args.workspace_root,
        symptom_fingerprint=args.symptom_fingerprint or "",
    )
    write_state(args.state_path, payload)
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    payload = read_state(args.state_path)
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


def cmd_patch(args: argparse.Namespace) -> int:
    base = read_state(args.state_path)
    patch = load_json(args.patch_path)
    if not isinstance(patch, dict):
        raise ValueError("patch file must contain a JSON object")
    merged = merge_patch(base, patch)
    write_state(args.state_path, merged)
    return 0


def cmd_close(args: argparse.Namespace) -> int:
    payload = read_state(args.state_path)
    session = dict(payload.get("session", {}))
    session["status"] = args.status
    payload["session"] = session
    write_state(args.state_path, payload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Precision hunter session state CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="initialize a new state file")
    init_parser.add_argument("--state-path", type=Path, required=True)
    init_parser.add_argument("--op-name", required=True)
    init_parser.add_argument("--symptom-kind", required=True)
    init_parser.add_argument("--workspace-root")
    init_parser.add_argument("--symptom-fingerprint")
    init_parser.set_defaults(func=cmd_init)

    show_parser = subparsers.add_parser("show", help="print a state file as JSON")
    show_parser.add_argument("--state-path", type=Path, required=True)
    show_parser.set_defaults(func=cmd_show)

    patch_parser = subparsers.add_parser("patch", help="apply a JSON patch to a state file")
    patch_parser.add_argument("--state-path", type=Path, required=True)
    patch_parser.add_argument("--patch-path", type=Path, required=True)
    patch_parser.set_defaults(func=cmd_patch)

    close_parser = subparsers.add_parser("close", help="mark a session as closed")
    close_parser.add_argument("--state-path", type=Path, required=True)
    close_parser.add_argument(
        "--status",
        choices=("closed_success", "closed_giveup", "awaiting_user"),
        default="closed_success",
    )
    close_parser.set_defaults(func=cmd_close)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (FileNotFoundError, ValueError) as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
