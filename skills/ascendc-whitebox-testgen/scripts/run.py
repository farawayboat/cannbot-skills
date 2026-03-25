#!/usr/bin/env python3
"""CLI entry point: validate dimensions.json and run enumerator.

Usage:
    python run.py --dimensions <path> --output_dir <dir> [--coverage medium] [--seed 42]
"""
import argparse
import json
import os
import sys

from engine.enumerator import enumerate_params


def main():
    parser = argparse.ArgumentParser(description="Whitebox test parameter enumerator")
    parser.add_argument("--dimensions", required=True, help="Path to dimensions.json")
    parser.add_argument("--output_dir", required=True, help="Output directory")
    parser.add_argument("--coverage", default=None, choices=["low", "medium", "high"],
                        help="Override coverage level")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    args = parser.parse_args()

    try:
        with open(args.dimensions, encoding="utf-8") as f:
            spec = json.load(f)
    except (json.JSONDecodeError, FileNotFoundError) as e:
        print(f"Error loading {args.dimensions}: {e}", file=sys.stderr)
        sys.exit(1)

    if "dimensions" not in spec and "groups" not in spec:
        print("Error: dimensions.json must have 'dimensions' or 'groups' key", file=sys.stderr)
        sys.exit(1)

    params = enumerate_params(spec, seed=args.seed, coverage=args.coverage)

    os.makedirs(args.output_dir, exist_ok=True)
    out_path = os.path.join(args.output_dir, "params.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(params, f, indent=2, ensure_ascii=False)

    print(f"Generated {len(params)} parameter combinations")
    if any("_group" in p for p in params):
        from collections import Counter
        by_group = Counter(p.get("_group", "flat") for p in params)
        for g, cnt in sorted(by_group.items()):
            print(f"  {g}: {cnt}")
    print(f"Written to {out_path}")


if __name__ == "__main__":
    main()
