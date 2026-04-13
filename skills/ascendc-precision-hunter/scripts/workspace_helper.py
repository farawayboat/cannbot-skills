#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import hashlib
import shutil
import sys
from pathlib import Path
from typing import Any


def iter_workspace_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if path.is_file() and path.name != ".DS_Store":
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


def copy_workspace(source_root: Path, workspace_root: Path) -> None:
    if workspace_root.exists():
        raise ValueError(f"workspace root already exists: {workspace_root}")
    workspace_root.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        source_root,
        workspace_root,
        ignore=shutil.ignore_patterns(".git"),
        dirs_exist_ok=False,
    )


def cmd_prepare(args: argparse.Namespace) -> int:
    source_root = args.source_root.resolve()
    workspace_root = args.workspace_root.resolve()

    if not source_root.exists():
        raise FileNotFoundError(f"source root does not exist: {source_root}")
    if not source_root.is_dir():
        raise ValueError(f"source root must be a directory: {source_root}")

    copy_workspace(source_root, workspace_root)
    snapshot_hash, file_count = hash_workspace(workspace_root)
    manifest: dict[str, Any] = {
        "copy_mode": args.copy_mode,
        "source_root": str(source_root),
        "workspace_name": args.workspace_name,
        "workspace_root": str(workspace_root),
        "workspace_strategy": "copy",
        "workspace_type": "plain",
        "copied_file_count": file_count,
        "snapshot_hash": snapshot_hash,
    }
    sys.stdout.write(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare isolated precision hunter workspaces")
    subparsers = parser.add_subparsers(dest="command", required=True)

    prepare_parser = subparsers.add_parser("prepare", help="copy a source tree into an isolated workspace")
    prepare_parser.add_argument("--source-root", type=Path, required=True)
    prepare_parser.add_argument("--workspace-root", type=Path, required=True)
    prepare_parser.add_argument("--workspace-name", required=True)
    prepare_parser.add_argument("--copy-mode", default="copy", choices=("copy",))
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
