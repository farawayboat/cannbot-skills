"""Minimal pipeline: extra_rules.json + parsed_info.json → test_cases."""

import json
import os

from engine.loader import load_ir_from_files
from engine.feasible_generator import FeasibleGenerator
from engine.case_serializer import CaseSerializer
from engine.json_to_csv import json_to_csv


def run_pipeline(
    extra_rules_path: str,
    parsed_info_path: str,
    output_dir: str = ".",
    coverage: str = "medium",
    seed: int = 42,
) -> dict:
    """Run the generation pipeline.

    Args:
        extra_rules_path: Path to extra_rules.json.
        parsed_info_path: Path to parsed_info.json.
        output_dir: Where to write outputs.
        coverage: "low" | "medium" | "high".
        seed: Random seed.

    Returns:
        Generation summary dict.
    """
    os.makedirs(output_dir, exist_ok=True)

    # 1. Load
    ir = load_ir_from_files(extra_rules_path, parsed_info_path)

    # 2. Generate
    generator = FeasibleGenerator(ir, coverage_level=coverage, seed=seed)
    candidates = generator.generate()

    positive = [c for c in candidates if c.generation_reason != "negative"]
    negative = [c for c in candidates if c.generation_reason == "negative"]

    # 3. Serialize
    serializer = CaseSerializer(
        inputs_meta=ir.inputs, outputs_meta=ir.outputs, op_name=ir.operator,
    )
    legacy_cases = serializer.serialize_all(candidates)

    # 4. Write test_cases.json (legacy dict-of-dicts format for json_to_csv compat)
    cases_dict = {}
    for i, case in enumerate(legacy_cases):
        case_id = case.get("testcase_name", f"case_{i:04d}")
        cases_dict[case_id] = case
    output_data = {"test_cases": cases_dict}

    cases_path = os.path.join(output_dir, "test_cases.json")
    with open(cases_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    # 5. Write CSV
    csv_path = os.path.join(output_dir, "test_cases.csv")
    json_to_csv(cases_path, csv_path)

    # 6. Build and write summary
    by_code_path: dict[str, int] = {}
    by_tiling_key: dict[str, int] = {}
    by_reason: dict[str, int] = {}
    for c in candidates:
        by_code_path[c.code_path_id] = by_code_path.get(c.code_path_id, 0) + 1
        key_str = str(c.claimed_tiling_key) if c.claimed_tiling_key else "none"
        by_tiling_key[key_str] = by_tiling_key.get(key_str, 0) + 1
        by_reason[c.generation_reason] = by_reason.get(c.generation_reason, 0) + 1

    summary = {
        "total": len(candidates),
        "positive": len(positive),
        "negative": len(negative),
        "coverage_level": coverage,
        "seed": seed,
        "by_code_path": by_code_path,
        "by_tiling_key": by_tiling_key,
        "by_reason": by_reason,
    }

    summary_path = os.path.join(output_dir, "generation_summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    return summary


def main():
    import argparse
    parser = argparse.ArgumentParser(description="White-box test case generator")
    parser.add_argument("--extra_rules", required=True, help="Path to extra_rules.json")
    parser.add_argument("--parsed_info", required=True, help="Path to parsed_info.json")
    parser.add_argument("--output_dir", required=True, help="Output directory")
    parser.add_argument("--coverage", default="medium", choices=["low", "medium", "high"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    summary = run_pipeline(
        extra_rules_path=args.extra_rules,
        parsed_info_path=args.parsed_info,
        output_dir=args.output_dir,
        coverage=args.coverage,
        seed=args.seed,
    )

    print(f"Generated {summary['total']} test cases ({args.coverage} coverage)")
    print(f"  Positive: {summary['positive']}, Negative: {summary['negative']}")
    print(f"  By code_path: {summary['by_code_path']}")
    print(f"  By tiling_key: {summary['by_tiling_key']}")
