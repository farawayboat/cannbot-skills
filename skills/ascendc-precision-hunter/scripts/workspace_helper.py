#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any


def iter_workspace_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if path.is_file() and ".precision_hunter_snapshots" not in path.parts and ".git" not in path.parts:
            files.append(path)
    return sorted(files, key=lambda item: item.relative_to(root).as_posix())


def hash_workspace(root: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    count = 0
    for path in iter_workspace_files(root):
        rel_path = path.relative_to(root).as_posix()
        content = path.read_bytes()
        file_hash = hashlib.sha256(content).hexdigest()
        digest.update(rel_path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(len(content)).encode("utf-8"))
        digest.update(b"\0")
        count += 1
    return digest.hexdigest(), count


def prepare_workspace(source: Path, workspace_root: Path, round_id: str, hypothesis_id: str) -> Path:
    target = workspace_root / f"{round_id}_{hypothesis_id}"
    if target.exists():
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, target, ignore=_copytree_ignore(source.resolve(), workspace_root.resolve()))
    return target


def _copytree_ignore(source: Path, workspace_root: Path):
    workspace_relative: Path | None = None
    try:
        workspace_relative = workspace_root.relative_to(source)
    except ValueError:
        workspace_relative = None

    def ignore(current_dir: str, entries: list[str]) -> set[str]:
        ignored: set[str] = {name for name in entries if name == ".git"}
        if workspace_relative is None:
            return ignored

        current_path = Path(current_dir).resolve()
        relative_current = current_path.relative_to(source)
        for entry in entries:
            candidate = relative_current / entry
            if candidate == workspace_relative:
                ignored.add(entry)
        return ignored

    return ignore


def cmd_prepare(args: argparse.Namespace) -> int:
    source = args.source.resolve()
    workspace_root = args.workspace_root.resolve()

    if not source.exists():
        raise FileNotFoundError(f"source does not exist: {source}")
    if not source.is_dir():
        raise ValueError(f"source must be a directory: {source}")

    workspace = prepare_workspace(source, workspace_root, args.round_id, args.hypothesis_id)
    snapshot_hash, file_count = hash_workspace(workspace)
    payload: dict[str, Any] = {
        "workspace": str(workspace),
        "mode": "copy",
        "source": str(source),
        "round_id": args.round_id,
        "hypothesis_id": args.hypothesis_id,
        "file_count": file_count,
        "snapshot_hash": snapshot_hash,
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare isolated precision hunter workspaces")
    subparsers = parser.add_subparsers(dest="command", required=True)

    prepare_parser = subparsers.add_parser("prepare", help="copy a source tree into a derived workspace")
    prepare_parser.add_argument("--source", type=Path, required=True)
    prepare_parser.add_argument("--workspace-root", type=Path, required=True)
    prepare_parser.add_argument("--round-id", required=True)
    prepare_parser.add_argument("--hypothesis-id", required=True)
    prepare_parser.set_defaults(func=cmd_prepare)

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
