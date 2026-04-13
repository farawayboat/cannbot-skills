#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


SNAPSHOT_DIR_NAME = ".precision_hunter_snapshots"


def iter_workspace_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if path.is_file() and SNAPSHOT_DIR_NAME not in path.parts and ".git" not in path.parts:
            files.append(path)
    return sorted(files, key=lambda item: item.relative_to(root).as_posix())


def snapshot_workspace(workspace: Path) -> dict[str, Any]:
    files: dict[str, str] = {}
    digest = hashlib.sha256()
    for path in iter_workspace_files(workspace):
        rel_path = path.relative_to(workspace).as_posix()
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        files[rel_path] = file_hash
        digest.update(rel_path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("utf-8"))
        digest.update(b"\0")
    return {
        "workspace": str(workspace.resolve()),
        "workspace_type": "plain",
        "snapshot_hash": digest.hexdigest(),
        "files": files,
    }


def snapshot_path(workspace: Path, label: str) -> Path:
    return workspace / SNAPSHOT_DIR_NAME / f"{label}.json"


def write_snapshot(workspace: Path, label: str, payload: dict[str, Any]) -> None:
    path = snapshot_path(workspace, label)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_snapshot(workspace: Path, label: str) -> dict[str, Any]:
    path = snapshot_path(workspace, label)
    if not path.exists():
        raise FileNotFoundError(f"snapshot label does not exist: {label}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"snapshot must be a JSON object: {path}")
    return payload


def diff_snapshots(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    before_files = before.get("files", {})
    after_files = after.get("files", {})
    if not isinstance(before_files, dict) or not isinstance(after_files, dict):
        raise ValueError("snapshot files must be JSON objects")

    before_paths = set(before_files)
    after_paths = set(after_files)
    added_paths = sorted(after_paths - before_paths)
    removed_paths = sorted(before_paths - after_paths)
    modified_paths = sorted(
        path for path in sorted(before_paths & after_paths) if before_files[path] != after_files[path]
    )

    changed_files = sorted({*added_paths, *removed_paths, *modified_paths})
    return {
        "changed_files": changed_files,
        "summary": {
            "added": len(added_paths),
            "modified": len(modified_paths),
            "removed": len(removed_paths),
        },
    }


def cmd_capture(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    if not workspace.exists():
        raise FileNotFoundError(f"workspace does not exist: {workspace}")
    if not workspace.is_dir():
        raise ValueError(f"workspace must be a directory: {workspace}")

    payload = snapshot_workspace(workspace)
    payload["label"] = args.label
    write_snapshot(workspace, args.label, payload)
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    workspace = args.workspace.resolve()
    if not workspace.exists():
        raise FileNotFoundError(f"workspace does not exist: {workspace}")
    if not workspace.is_dir():
        raise ValueError(f"workspace must be a directory: {workspace}")

    before = read_snapshot(workspace, args.from_label)
    after = snapshot_workspace(workspace)
    payload = diff_snapshots(before, after)
    payload["workspace"] = str(workspace)
    payload["from_label"] = args.from_label
    payload["to_label"] = "current"
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Capture and diff precision hunter workspace snapshots")
    subparsers = parser.add_subparsers(dest="command", required=True)

    capture_parser = subparsers.add_parser("capture", help="store a labeled workspace snapshot")
    capture_parser.add_argument("--workspace", type=Path, required=True)
    capture_parser.add_argument("--label", required=True)
    capture_parser.set_defaults(func=cmd_capture)

    diff_parser = subparsers.add_parser("diff", help="compare a workspace against a labeled snapshot")
    diff_parser.add_argument("--workspace", type=Path, required=True)
    diff_parser.add_argument("--from-label", required=True)
    diff_parser.set_defaults(func=cmd_diff)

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
