#!/usr/bin/env python3
"""Validate ops-registry-invoke workflow gate artifacts.

This script is intentionally independent from a specific operator. The primary
agent and tester agent can run it before CP2 and CP3 to prevent report-only
success when required blackbox, whitebox, or merge-execution evidence is absent.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import sys
from typing import Any


PASS_STATUS = "✅通过"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def report_status(path: Path) -> str | None:
    if not path.is_file():
        return None
    match = re.search(r"^\*\*状态\*\*:\s*(.+?)\s*$", read_text(path), re.MULTILINE)
    return match.group(1).strip() if match else None


def json_status(path: Path) -> str | None:
    data = load_json(path)
    status = data.get("status") if isinstance(data, dict) else None
    return str(status) if status is not None else None


def count_whitebox_cases(path: Path) -> int:
    data = load_json(path)
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict) and isinstance(data.get("cases"), list):
        return len(data["cases"])
    raise ValueError("cases.json must be a list or an object with a 'cases' list")


def collect_csv_case_ids(testcases_dir: Path) -> tuple[list[str], set[str], set[str]]:
    csv_files = sorted(testcases_dir.glob("*.csv"))
    case_ids: set[str] = set()
    levels: set[str] = set()

    for csv_path in csv_files:
        filename_level_match = re.search(r"(?:^|_)L[0-2](?:_|$)", csv_path.stem)
        filename_level = filename_level_match.group(0).strip("_") if filename_level_match else ""
        if filename_level:
            levels.add(filename_level)
        with csv_path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or "case_id" not in reader.fieldnames:
                raise ValueError(f"{csv_path}: missing case_id column")
            for row in reader:
                case_id = row.get("case_id", "").strip()
                if not case_id:
                    raise ValueError(f"{csv_path}: empty case_id")
                case_ids.add(case_id)
                level = row.get("level", "").strip()
                if level:
                    levels.add(level)

    return [str(p) for p in csv_files], case_ids, levels


class Validator:
    def __init__(self, operator_dir: Path, min_whitebox_cases: int) -> None:
        self.operator_dir = operator_dir
        self.min_whitebox_cases = min_whitebox_cases
        self.errors: list[str] = []

    def require_file(self, rel_path: str) -> Path | None:
        path = self.operator_dir / rel_path
        if not path.is_file():
            self.errors.append(f"missing required file: {rel_path}")
            return None
        return path

    def require_report_pass(self, rel_path: str) -> None:
        path = self.require_file(rel_path)
        if path is None:
            return
        status = report_status(path)
        if status != PASS_STATUS:
            self.errors.append(f"{rel_path}: expected status {PASS_STATUS}, got {status or 'missing'}")

    def require_json_status_pass(self, rel_path: str) -> None:
        path = self.require_file(rel_path)
        if path is None:
            return
        try:
            status = json_status(path)
        except Exception as exc:  # noqa: BLE001 - report validation detail
            self.errors.append(f"{rel_path}: invalid json: {exc}")
            return
        if status not in {"passed", "✅通过", PASS_STATUS}:
            self.errors.append(f"{rel_path}: expected passed status, got {status or 'missing'}")

    def check_cp2(self) -> None:
        self.require_report_pass("tests/reports/iter3-integration-report.md")

        testcases_dir = self.operator_dir / "tests/st/testcases"
        if not testcases_dir.is_dir():
            self.errors.append("missing required directory: tests/st/testcases")
            return

        try:
            csv_files, case_ids, levels = collect_csv_case_ids(testcases_dir)
        except Exception as exc:  # noqa: BLE001 - report validation detail
            self.errors.append(str(exc))
            return

        if not csv_files:
            self.errors.append("no blackbox CSV files found in tests/st/testcases")
        missing_levels = {"L0", "L1", "L2"} - levels
        if missing_levels:
            self.errors.append(f"blackbox CSV levels missing: {sorted(missing_levels)}")
        if not case_ids:
            self.errors.append("blackbox CSV case_id total is 0")

        coverage_path = self.require_file("tests/st/case_coverage.md")
        if coverage_path is None:
            return

        coverage_text = read_text(coverage_path)
        missing_case_ids = sorted(case_id for case_id in case_ids if case_id not in coverage_text)
        if missing_case_ids:
            self.errors.append(f"case_coverage.md missing case IDs: {missing_case_ids}")

        zero_uncovered = (
            re.search(r"未覆盖\s*[:：]\s*0\b", coverage_text)
            or re.search(r"\buncovered\s*[:=]\s*0\b", coverage_text, re.IGNORECASE)
        )
        if not zero_uncovered:
            self.errors.append("case_coverage.md must state uncovered/未覆盖 count is 0")

        expected_total_patterns = [
            rf"CSV case_id 总数\s*[:：]\s*{len(case_ids)}\b",
            rf"\bCSV case_id total\s*[:=]\s*{len(case_ids)}\b",
        ]
        if not any(re.search(pattern, coverage_text, re.IGNORECASE) for pattern in expected_total_patterns):
            self.errors.append(f"case_coverage.md must state CSV case_id total is {len(case_ids)}")

    def check_whitebox(self) -> None:
        required = [
            "tests/whitebox/path_list.json",
            "tests/whitebox/param_def.json",
            "tests/whitebox/test_design.md",
            "tests/whitebox/cases.json",
            "tests/whitebox/coverage_report.json",
        ]
        for rel_path in required:
            self.require_file(rel_path)

        if not list((self.operator_dir / "tests/whitebox").glob("test_*.py")):
            self.errors.append("missing required whitebox pytest: tests/whitebox/test_*.py")

        cases_path = self.operator_dir / "tests/whitebox/cases.json"
        if cases_path.is_file():
            try:
                case_count = count_whitebox_cases(cases_path)
            except Exception as exc:  # noqa: BLE001 - report validation detail
                self.errors.append(f"tests/whitebox/cases.json: {exc}")
            else:
                if case_count < self.min_whitebox_cases:
                    self.errors.append(
                        f"whitebox cases count {case_count} is below required minimum {self.min_whitebox_cases}"
                    )

        coverage_path = self.operator_dir / "tests/whitebox/coverage_report.json"
        if coverage_path.is_file():
            try:
                coverage = load_json(coverage_path)
                avg = coverage["summary"]["avg_pairwise_coverage_pct"]
            except Exception as exc:  # noqa: BLE001 - report validation detail
                self.errors.append(f"tests/whitebox/coverage_report.json: invalid coverage summary: {exc}")
            else:
                if float(avg) < 95.0:
                    self.errors.append(f"whitebox average pairwise coverage {avg}% is below 95%")

        self.require_json_status_pass("tests/whitebox/verification_report.json")
        self.require_json_status_pass("tests/whitebox/review_report.json")

        review_path = self.operator_dir / "tests/whitebox/review_report.json"
        if review_path.is_file():
            try:
                review = load_json(review_path)
                blocking = review.get("summary", {}).get("blocking_issues", 0)
            except Exception as exc:  # noqa: BLE001 - report validation detail
                self.errors.append(f"tests/whitebox/review_report.json: invalid json: {exc}")
            else:
                if int(blocking) != 0:
                    self.errors.append(f"whitebox review blocking_issues must be 0, got {blocking}")

    def check_cp3(self) -> None:
        if (
            (self.operator_dir / "tests/reports/basic-acceptance-report.md").exists()
            and not (self.operator_dir / "tests/reports/iter3-acceptance-report.md").exists()
        ):
            self.errors.append("old report basic-acceptance-report.md cannot replace iter3-acceptance-report.md")
        if (
            (self.operator_dir / "tests/reports/test-branch-merge-report.md").exists()
            and not (self.operator_dir / "tests/reports/test-branches-merge-exec-report.md").exists()
        ):
            self.errors.append(
                "old report test-branch-merge-report.md cannot replace test-branches-merge-exec-report.md"
            )

        self.check_cp2()
        self.require_report_pass("tests/reports/iter3-acceptance-report.md")
        self.check_whitebox()
        self.require_report_pass("tests/reports/test-branches-merge-exec-report.md")

    def run(self, stage: str) -> int:
        if not self.operator_dir.is_dir():
            self.errors.append(f"operator directory does not exist: {self.operator_dir}")
        elif stage == "cp2":
            self.check_cp2()
        elif stage == "cp3":
            self.check_cp3()
        else:
            self.errors.append(f"unsupported stage: {stage}")

        if self.errors:
            print("STATUS: FAILED")
            for error in self.errors:
                print(f"- {error}")
            return 1

        print("STATUS: PASSED")
        print(f"stage: {stage}")
        print(f"operator: {self.operator_dir}")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ops-registry-invoke workflow gate artifacts")
    parser.add_argument("operator_dir", help="Operator directory, for example operators/addrmsnorm")
    parser.add_argument("--stage", choices=["cp2", "cp3"], required=True, help="Workflow gate to validate")
    parser.add_argument(
        "--min-whitebox-cases",
        type=int,
        default=50,
        help="Minimum acceptable cases.json entries for medium whitebox coverage",
    )
    args = parser.parse_args()

    validator = Validator(Path(args.operator_dir), args.min_whitebox_cases)
    return validator.run(args.stage)


if __name__ == "__main__":
    sys.exit(main())
