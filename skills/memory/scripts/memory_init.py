#!/usr/bin/env python3
"""Initialize a project-local memory wiki."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from _memory_common import MemoryError, initialize_memory_root, resolve_memory_root


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Initialize <project>/memory for memory.")
    parser.add_argument("--project-root", required=True, help="Project root where memory/ will be created.")
    parser.add_argument("--memory-root", help="Optional override for memory root path.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project_root = Path(args.project_root).resolve()
    memory_root = resolve_memory_root(project_root, args.memory_root)
    initialize_memory_root(memory_root)
    print(memory_root)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MemoryError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
