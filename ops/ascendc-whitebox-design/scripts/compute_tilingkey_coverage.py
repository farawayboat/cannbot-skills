#!/usr/bin/env python3
"""Compute tiling key coverage from plog and S2P2_param_def.json.

Usage:
    python compute_tilingkey_coverage.py \
        --log-path /path/to/{op_name}_full.log \
        --param-def /path/to/S2P2_param_def.json \
        --output-dir /path/to/output/

Output:
    {output_dir}/S6_tilingkey_coverage.json
"""
import argparse
import json
import os
import re
import sys


def parse_args():
    parser = argparse.ArgumentParser(description="Compute tiling key coverage")
    parser.add_argument("--log-path", required=True, help="Path to full plog log file")
    parser.add_argument("--param-def", required=True, help="Path to S2P2_param_def.json")
    parser.add_argument("--output-dir", required=True, help="Output directory for coverage JSON")
    return parser.parse_args()


def extract_keys_from_plog(log_path):
    """Extract all tiling key values from plog file, in execution order."""
    pattern = re.compile(r"Tiling Key:\s*(\d+)")
    keys = []
    try:
        with open(log_path, errors="ignore") as f:
            for line in f:
                m = pattern.search(line)
                if m:
                    keys.append(int(m.group(1)))
    except FileNotFoundError:
        pass
    return keys


def compute_coverage(expected_keys, actual_keys):
    """Compute coverage statistics."""
    expected = set(expected_keys)
    actual = set(actual_keys)
    covered = expected & actual
    uncovered = expected - actual

    per_key = []
    for k in sorted(expected):
        per_key.append({
            "key": k,
            "hit": k in actual,
            "case_count": actual_keys.count(k) if k in actual else 0,
        })

    total = len(expected)
    covered_count = len(covered)
    rate = covered_count / total if total > 0 else 0.0

    return {
        "total_keys": total,
        "expected_keys": sorted(expected),
        "covered_keys": sorted(covered),
        "uncovered_keys": sorted(uncovered),
        "coverage_rate": round(rate, 4),
        "details": per_key,
    }


def compute_per_group_coverage(groups, actual_set):
    """逐 group 计算覆盖率，消费 groups[].group_tilingkeys。"""
    per_group = {}
    for g in groups:
        expected = g.get("group_tilingkeys", [])
        if not expected:
            continue
        expected_set = set(expected)
        covered = sorted(expected_set & actual_set)
        uncovered = sorted(expected_set - actual_set)
        per_group[g["id"]] = {
            "expected": sorted(expected),
            "covered": covered,
            "uncovered": uncovered,
            "rate": round(len(covered) / len(expected), 4) if expected else 0.0,
        }
    return per_group


def main():
    args = parse_args()

    if not os.path.exists(args.log_path):
        print(f"SKIPPED: no plog found at {args.log_path}")
        sys.exit(0)

    if not os.path.exists(args.param_def):
        print(f"ERROR: param-def not found at {args.param_def}")
        sys.exit(1)

    with open(args.param_def) as f:
        param_def = json.load(f)

    expected_keys = param_def.get("tiling_keys", [])
    if not expected_keys:
        print("WARNING: no tiling_keys field in param-def, coverage cannot be computed")
        sys.exit(0)

    actual_keys = extract_keys_from_plog(args.log_path)

    report = compute_coverage(expected_keys, actual_keys)
    report["operator"] = os.path.basename(args.log_path).replace("_full.log", "")
    report["total_cases_executed"] = len(actual_keys)

    groups = param_def.get("groups", [])
    report["per_group"] = compute_per_group_coverage(groups, set(actual_keys))

    output_path = os.path.join(args.output_dir, "S6_tilingkey_coverage.json")
    os.makedirs(args.output_dir, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2)

    uncovered = report["uncovered_keys"]
    print(
        f"TilingKey coverage: {report['coverage_rate']*100:.1f}% "
        f"({report['covered_keys'].__len__()}/{report['total_keys']})"
    )
    if uncovered:
        print(f"Uncovered keys: {uncovered}")


if __name__ == "__main__":
    main()
