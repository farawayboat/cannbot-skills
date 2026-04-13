#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


def iter_workspace_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if path.is_file() and path.name != ".DS_Store":
            files.append(path)
    return sorted(files, key=lambda item: item.relative_to(root).as_posix())


def snapshot_workspace(root: Path) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    digest = hashlib.sha256()
    for path in iter_workspace_files(root):
        rel_path = path.relative_to(root).as_posix()
        content = path.read_bytes()
        file_hash = hashlib.sha256(content).hexdigest()
        entry = {"path": rel_path, "sha256": file_hash, "size": len(content)}
        entries.append(entry)
        digest.update(rel_path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(len(content)).encode("utf-8"))
        digest.update(b"\0")
    return {
        "workspace_root": str(root.resolve()),
        "workspace_type": "plain",
        "file_count": len(entries),
        "snapshot_hash": digest.hexdigest(),
        "entries": entries,
    }


def load_snapshot(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"snapshot must be a JSON object: {path}")
    return payload


def emit_json(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def cmd_capture(args: argparse.Namespace) -> int:
    workspace_root = args.workspace_root.resolve()
    if not workspace_root.exists():
        raise FileNotFoundError(f"workspace root does not exist: {workspace_root}")
    if not workspace_root.is_dir():
        raise ValueError(f"workspace root must be a directory: {workspace_root}")

    snapshot = snapshot_workspace(workspace_root)
    args.snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    emit_json(snapshot)
    return 0


def index_entries(snapshot: dict[str, Any]) -> dict[str, dict[str, Any]]:
    entries = snapshot.get("entries", [])
    if not isinstance(entries, list):
        raise ValueError("snapshot entries must be an array")
    index: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or "path" not in entry:
            raise ValueError("snapshot entries must contain path objects")
        index[str(entry["path"])] = entry
    return index


def cmd_diff(args: argparse.Namespace) -> int:
    baseline = load_snapshot(args.baseline)
    current = load_snapshot(args.current)

    baseline_entries = index_entries(baseline)
    current_entries = index_entries(current)

    baseline_paths = set(baseline_entries)
    current_paths = set(current_entries)
    added_paths = sorted(current_paths - baseline_paths)
    removed_paths = sorted(baseline_paths - current_paths)
    common_paths = sorted(baseline_paths & current_paths)
    modified_paths = sorted(
        path
        for path in common_paths
        if baseline_entries[path].get("sha256") != current_entries[path].get("sha256")
        or baseline_entries[path].get("size") != current_entries[path].get("size")
    )
    unchanged_paths = sorted(path for path in common_paths if path not in modified_paths)

    payload = {
        "workspace_type": current.get("workspace_type", "plain"),
        "baseline_hash": baseline.get("snapshot_hash", ""),
        "current_hash": current.get("snapshot_hash", ""),
        "added_paths": added_paths,
        "removed_paths": removed_paths,
        "modified_paths": modified_paths,
        "unchanged_paths": unchanged_paths,
    }
    emit_json(payload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Capture and diff precision hunter workspace snapshots")
    subparsers = parser.add_subparsers(dest="command", required=True)

    capture_parser = subparsers.add_parser("capture", help="hash a workspace tree into a snapshot")
    capture_parser.add_argument("--workspace-root", type=Path, required=True)
    capture_parser.add_argument("--snapshot-path", type=Path, required=True)
    capture_parser.set_defaults(func=cmd_capture)

    diff_parser = subparsers.add_parser("diff", help="diff two snapshot files")
    diff_parser.add_argument("--baseline", type=Path, required=True)
    diff_parser.add_argument("--current", type=Path, required=True)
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
