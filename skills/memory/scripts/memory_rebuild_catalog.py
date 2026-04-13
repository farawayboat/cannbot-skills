#!/usr/bin/env python3
"""Rebuild memory/CATALOG.md from the current markdown entries."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from _memory_common import MemoryError, ensure_memory_root, write_catalog


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rebuild memory/CATALOG.md.")
    parser.add_argument("--memory-root", required=True, help="Path to <project>/memory")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    memory_root = ensure_memory_root(Path(args.memory_root).resolve())
    catalog_path = write_catalog(memory_root)
    print(catalog_path)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MemoryError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
