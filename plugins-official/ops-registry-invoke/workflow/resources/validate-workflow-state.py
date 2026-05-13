#!/usr/bin/env python3
"""Validate ops-registry-invoke workflow gate artifacts.

The validator is intentionally independent from any concrete operator. It checks
that reports are backed by machine-readable evidence: blackbox definitions must
map to runner results, whitebox case definitions must map to pytest collection
and execution evidence, and CP3 merge reports must reference the evidence set.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any


PASS_STATUS = "✅通过"
PASS_VALUES = {"pass", "passed", "success", "ok", "✅通过", PASS_STATUS}
BLACKBOX_PROVENANCE_STEPS = {
    "requirements_read",
    "case_generation",
    "coverage_review",
}
WHITEBOX_PROVENANCE_STEPS = {
    "path_analysis",
    "param_definition",
    "test_design",
    "case_generation",
    "pytest_generation",
    "pytest_execution",
}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_status(value: Any) -> str:
    return str(value).strip().lower()


def is_pass(value: Any) -> bool:
    return normalize_status(value) in PASS_VALUES


def report_status(path: Path) -> str | None:
    if not path.is_file():
        return None
    match = re.search(r"^\*\*状态\*\*:\s*(.+?)\s*$", read_text(path), re.MULTILINE)
    return match.group(1).strip() if match else None


def json_status(path: Path) -> str | None:
    data = load_json(path)
    status = data.get("status") if isinstance(data, dict) else None
    return str(status) if status is not None else None


def get_case_id(item: Any, rel_path: str) -> str:
    if isinstance(item, str | int):
        return str(item).strip()
    if not isinstance(item, dict):
        raise ValueError(f"{rel_path}: case item must be an object or scalar ID")
    for key in ("case_id", "id", "name"):
        value = item.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    raise ValueError(f"{rel_path}: case item missing case_id/id/name")


def get_case_items(data: Any, rel_path: str) -> list[Any]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("cases", "items", "results", "case_ids"):
            value = data.get(key)
            if isinstance(value, list):
                return value
    raise ValueError(f"{rel_path}: expected a list or an object with cases/items/results/case_ids")


def ensure_unique(case_ids: list[str], rel_path: str) -> set[str]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for case_id in case_ids:
        if case_id in seen:
            duplicates.add(case_id)
        seen.add(case_id)
    if duplicates:
        raise ValueError(f"{rel_path}: duplicate case IDs: {sorted(duplicates)}")
    return seen


def count_whitebox_cases(path: Path) -> int:
    data = load_json(path)
    return len(get_case_items(data, "tests/whitebox/cases.json"))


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
                if case_id in case_ids:
                    raise ValueError(f"{csv_path}: duplicate case_id {case_id}")
                case_ids.add(case_id)
                level = row.get("level", "").strip()
                if level:
                    levels.add(level)

    return [str(p) for p in csv_files], case_ids, levels


def load_observer_module() -> Any:
    observer_path = Path(__file__).with_name("observe-workflow.py")
    if not observer_path.is_file():
        raise FileNotFoundError(f"observer script not found: {observer_path}")
    spec = importlib.util.spec_from_file_location("ops_registry_workflow_observer", observer_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load observer script: {observer_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Validator:
    def __init__(
        self,
        operator_dir: Path,
        min_whitebox_cases: int,
        require_trace: bool,
        observer_audit_log: Path | None,
    ) -> None:
        self.operator_dir = operator_dir
        self.repo_root = Path(__file__).resolve().parents[4]
        self.min_whitebox_cases = min_whitebox_cases
        self.require_trace = require_trace
        self.observer_audit_log = observer_audit_log
        self.errors: list[str] = []
        self.blackbox_required_ids: set[str] = set()
        self.blackbox_dev_passed_ids: set[str] = set()
        self.blackbox_real_passed_ids: set[str] = set()
        self.whitebox_defined_ids: set[str] = set()
        self.whitebox_collected_ids: set[str] = set()
        self.whitebox_passed_ids: set[str] = set()

    def require_file(self, rel_path: str) -> Path | None:
        path = self.operator_dir / rel_path
        if not path.is_file():
            self.errors.append(f"missing required file: {rel_path}")
            return None
        return path

    def check_workflow_trace(self, stage: str) -> None:
        if not self.require_trace:
            return
        try:
            observer = load_observer_module()
            trace_errors = observer.validate_trace(self.operator_dir, stage)
            if self.observer_audit_log is None:
                trace_errors.append("observer audit log required when --require-trace is used")
            else:
                trace_errors.extend(
                    observer.validate_audit_log(self.operator_dir, stage, self.observer_audit_log)
                )
        except Exception as exc:  # noqa: BLE001 - report validation detail
            self.errors.append(f"workflow trace validation failed: {exc}")
            return
        self.errors.extend(trace_errors)

    def resolve_operator_file(self, rel_path: str, context: str) -> Path | None:
        if not rel_path or Path(rel_path).is_absolute():
            self.errors.append(f"{context}: path must be operator-relative: {rel_path or 'missing'}")
            return None
        path = (self.operator_dir / rel_path).resolve()
        try:
            path.relative_to(self.operator_dir.resolve())
        except ValueError:
            self.errors.append(f"{context}: path escapes operator directory: {rel_path}")
            return None
        if not path.is_file():
            self.errors.append(f"{context}: referenced file missing: {rel_path}")
            return None
        return path

    def resolve_skill_source(self, source: str, context: str) -> Path | None:
        if not source:
            self.errors.append(f"{context}: missing skill_source")
            return None

        candidates = [Path(source)] if Path(source).is_absolute() else [
            self.operator_dir / source,
            self.repo_root / source,
        ]
        for candidate in candidates:
            if candidate.is_file():
                return candidate

        self.errors.append(f"{context}: skill_source not found: {source}")
        return None

    def check_path_hash_entries(self, entries: Any, field: str, context: str) -> set[str]:
        if entries is None:
            return set()
        if not isinstance(entries, list):
            self.errors.append(f"{context}: {field} must be a list")
            return set()

        seen: set[str] = set()
        for index, item in enumerate(entries):
            item_context = f"{context}: {field}[{index}]"
            if not isinstance(item, dict):
                self.errors.append(f"{item_context} must be an object")
                continue
            rel_path = str(item.get("path", "")).strip()
            if not rel_path:
                self.errors.append(f"{item_context}: missing path")
                continue
            if rel_path in seen:
                self.errors.append(f"{context}: duplicate {field} path {rel_path}")
            seen.add(rel_path)

            path = self.resolve_operator_file(rel_path, item_context)
            expected_hash = str(item.get("sha256", "")).strip()
            if not expected_hash:
                self.errors.append(f"{item_context}: missing sha256")
                continue
            if path is not None:
                actual_hash = sha256_file(path)
                if actual_hash != expected_hash:
                    self.errors.append(
                        f"{item_context}: sha256 mismatch for {rel_path} ({actual_hash} != {expected_hash})"
                    )
        return seen

    def check_skill_provenance(
        self,
        rel_path: str,
        *,
        expected_skill_name: str,
        expected_invoked_by: str,
        expected_scene: str,
        required_steps: set[str],
        required_outputs: set[str],
    ) -> None:
        path = self.require_file(rel_path)
        if path is None:
            return
        try:
            data = load_json(path)
        except Exception as exc:  # noqa: BLE001 - report validation detail
            self.errors.append(f"{rel_path}: invalid json: {exc}")
            return
        if not isinstance(data, dict):
            self.errors.append(f"{rel_path}: expected object")
            return

        if not is_pass(data.get("status")):
            self.errors.append(f"{rel_path}: expected passed status, got {data.get('status') or 'missing'}")
        if data.get("skill_name") != expected_skill_name:
            self.errors.append(
                f"{rel_path}: expected skill_name {expected_skill_name}, got {data.get('skill_name') or 'missing'}"
            )
        if data.get("invoked_by") != expected_invoked_by:
            self.errors.append(
                f"{rel_path}: expected invoked_by {expected_invoked_by}, got {data.get('invoked_by') or 'missing'}"
            )
        if data.get("scene") != expected_scene:
            self.errors.append(f"{rel_path}: expected scene {expected_scene}, got {data.get('scene') or 'missing'}")

        skill_source = str(data.get("skill_source", "")).strip()
        source_path = self.resolve_skill_source(skill_source, rel_path)
        expected_skill_hash = str(data.get("skill_sha256", "")).strip()
        if not expected_skill_hash:
            self.errors.append(f"{rel_path}: missing skill_sha256")
        elif source_path is not None:
            actual_skill_hash = sha256_file(source_path)
            if actual_skill_hash != expected_skill_hash:
                self.errors.append(
                    f"{rel_path}: skill_sha256 mismatch ({actual_skill_hash} != {expected_skill_hash})"
                )

        steps = data.get("required_steps")
        if not isinstance(steps, list):
            self.errors.append(f"{rel_path}: required_steps must be a list")
            steps = []
        step_status: dict[str, Any] = {}
        for index, item in enumerate(steps):
            if not isinstance(item, dict):
                self.errors.append(f"{rel_path}: required_steps[{index}] must be an object")
                continue
            name = str(item.get("name", "")).strip()
            if not name:
                self.errors.append(f"{rel_path}: required_steps[{index}] missing name")
                continue
            if name in step_status:
                self.errors.append(f"{rel_path}: duplicate required provenance step {name}")
            step_status[name] = item.get("status")

        for step in sorted(required_steps):
            if step not in step_status:
                self.errors.append(f"{rel_path}: missing required provenance step {step}")
            elif not is_pass(step_status[step]):
                self.errors.append(f"{rel_path}: required provenance step {step} is not passed")

        self.check_path_hash_entries(data.get("input_paths"), "input_paths", rel_path)
        output_paths = self.check_path_hash_entries(data.get("output_paths"), "output_paths", rel_path)
        missing_outputs = sorted(required_outputs - output_paths)
        if missing_outputs:
            self.errors.append(f"{rel_path}: missing required output paths: {missing_outputs}")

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
        if not is_pass(status):
            self.errors.append(f"{rel_path}: expected passed status, got {status or 'missing'}")

    def load_blackbox_manifest(self, csv_case_ids: set[str]) -> dict[str, dict[str, Any]]:
        rel_path = "tests/st/case_manifest.json"
        path = self.require_file(rel_path)
        if path is None:
            return {}
        try:
            data = load_json(path)
            items = get_case_items(data, rel_path)
            manifest: dict[str, dict[str, Any]] = {}
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError("manifest cases must be objects")
                case_id = get_case_id(item, rel_path)
                if case_id in manifest:
                    raise ValueError(f"duplicate case_id {case_id}")
                manifest[case_id] = item
        except Exception as exc:  # noqa: BLE001 - report validation detail
            self.errors.append(f"{rel_path}: invalid manifest: {exc}")
            return {}

        manifest_ids = set(manifest)
        if manifest_ids != csv_case_ids:
            missing = sorted(csv_case_ids - manifest_ids)
            extra = sorted(manifest_ids - csv_case_ids)
            self.errors.append(f"{rel_path}: case IDs do not match CSV; missing={missing}, extra={extra}")

        self.blackbox_required_ids = {
            case_id for case_id, item in manifest.items() if str(item.get("required", True)).lower() != "false"
        }
        if not self.blackbox_required_ids:
            self.errors.append(f"{rel_path}: required case count is 0")
        return manifest

    def check_blackbox_result(
        self,
        rel_path: str,
        manifest: dict[str, dict[str, Any]],
        required_ids: set[str],
    ) -> set[str]:
        path = self.require_file(rel_path)
        if path is None:
            return set()
        try:
            data = load_json(path)
            if isinstance(data, dict) and "status" in data and not is_pass(data["status"]):
                self.errors.append(f"{rel_path}: expected passed status, got {data['status']}")
            items = get_case_items(data, rel_path)
        except Exception as exc:  # noqa: BLE001 - report validation detail
            self.errors.append(f"{rel_path}: invalid result: {exc}")
            return set()

        passed_ids: set[str] = set()
        seen_ids: set[str] = set()
        for item in items:
            try:
                case_id = get_case_id(item, rel_path)
            except ValueError as exc:
                self.errors.append(str(exc))
                continue
            if case_id in seen_ids:
                self.errors.append(f"{rel_path}: duplicate result for case_id {case_id}")
            seen_ids.add(case_id)
            if case_id not in manifest:
                self.errors.append(f"{rel_path}: result contains unknown case_id {case_id}")
                continue
            if not isinstance(item, dict):
                self.errors.append(f"{rel_path}: result for {case_id} must be an object")
                continue
            route = str(item.get("route", "")).strip()
            accepted_routes = manifest[case_id].get("accepted_routes") or manifest[case_id].get("routes")
            if isinstance(accepted_routes, list) and accepted_routes and route not in {str(r) for r in accepted_routes}:
                self.errors.append(
                    f"{rel_path}: case_id {case_id} route {route or 'missing'} not in accepted_routes"
                )
            if str(item.get("smoke_only", False)).lower() == "true":
                self.errors.append(f"{rel_path}: case_id {case_id} is smoke_only and cannot count as passed")
                continue
            if is_pass(item.get("status")):
                passed_ids.add(case_id)
            else:
                self.errors.append(f"{rel_path}: case_id {case_id} status is not passed")

        missing = sorted(required_ids - passed_ids)
        if missing:
            self.errors.append(f"{rel_path}: missing required case IDs: {missing}")
        return passed_ids

    def check_cp2(self, validate_trace: bool = True) -> None:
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
        if coverage_path is not None:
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

        manifest = self.load_blackbox_manifest(case_ids)
        if manifest:
            self.blackbox_dev_passed_ids = self.check_blackbox_result(
                "tests/st/results/st_dev_result.json",
                manifest,
                self.blackbox_required_ids,
            )
        self.check_skill_provenance(
            "tests/st/design/provenance.json",
            expected_skill_name="ascendc-st-design",
            expected_invoked_by="ascendc-ops-tester",
            expected_scene="blackbox-design",
            required_steps=BLACKBOX_PROVENANCE_STEPS,
            required_outputs={
                "tests/st/case_manifest.json",
                "tests/st/results/st_dev_result.json",
            },
        )
        if validate_trace:
            self.check_workflow_trace("cp2")

    def load_whitebox_case_ids(self) -> set[str]:
        rel_path = "tests/whitebox/cases.json"
        path = self.require_file(rel_path)
        if path is None:
            return set()
        try:
            items = get_case_items(load_json(path), rel_path)
            case_ids = [get_case_id(item, rel_path) for item in items]
            defined_ids = ensure_unique(case_ids, rel_path)
        except Exception as exc:  # noqa: BLE001 - report validation detail
            self.errors.append(f"{rel_path}: {exc}")
            return set()
        if len(defined_ids) < self.min_whitebox_cases:
            self.errors.append(
                f"whitebox cases count {len(defined_ids)} is below required minimum {self.min_whitebox_cases}"
            )
        return defined_ids

    def load_whitebox_evidence_ids(self, rel_path: str) -> set[str]:
        path = self.require_file(rel_path)
        if path is None:
            return set()
        try:
            data = load_json(path)
            if isinstance(data, dict) and "status" in data and not is_pass(data["status"]):
                self.errors.append(f"{rel_path}: expected passed status, got {data['status']}")
            items = get_case_items(data, rel_path)
            case_ids = [get_case_id(item, rel_path) for item in items]
            evidence_ids = ensure_unique(case_ids, rel_path)
        except Exception as exc:  # noqa: BLE001 - report validation detail
            self.errors.append(f"{rel_path}: invalid evidence: {exc}")
            return set()

        for item in items:
            if isinstance(item, dict) and "status" in item and not is_pass(item["status"]):
                self.errors.append(f"{rel_path}: case_id {get_case_id(item, rel_path)} status is not passed")
        return evidence_ids

    def check_whitebox(self) -> None:
        required = [
            "tests/whitebox/path_list.json",
            "tests/whitebox/param_def.json",
            "tests/whitebox/test_design.md",
            "tests/whitebox/coverage_report.json",
        ]
        for rel_path in required:
            self.require_file(rel_path)

        if not list((self.operator_dir / "tests/whitebox").glob("test_*.py")):
            self.errors.append("missing required whitebox pytest: tests/whitebox/test_*.py")

        self.whitebox_defined_ids = self.load_whitebox_case_ids()

        coverage_path = self.operator_dir / "tests/whitebox/coverage_report.json"
        if coverage_path.is_file():
            try:
                coverage = load_json(coverage_path)
                summary = coverage["summary"]
                avg = summary["avg_pairwise_coverage_pct"]
                case_count = summary.get("case_count")
            except Exception as exc:  # noqa: BLE001 - report validation detail
                self.errors.append(f"tests/whitebox/coverage_report.json: invalid coverage summary: {exc}")
            else:
                if float(avg) < 95.0:
                    self.errors.append(f"whitebox average pairwise coverage {avg}% is below 95%")
                if case_count is not None and int(case_count) != len(self.whitebox_defined_ids):
                    self.errors.append(
                        "tests/whitebox/coverage_report.json: case_count does not match cases.json "
                        f"({case_count} != {len(self.whitebox_defined_ids)})"
                    )

        self.require_json_status_pass("tests/whitebox/verification_report.json")
        self.require_json_status_pass("tests/whitebox/review_report.json")

        review_path = self.operator_dir / "tests/whitebox/review_report.json"
        if review_path.is_file():
            try:
                review = load_json(review_path)
                summary = review.get("summary", {})
                blocking = summary.get("blocking_issues", 0)
                case_count = summary.get("case_count")
            except Exception as exc:  # noqa: BLE001 - report validation detail
                self.errors.append(f"tests/whitebox/review_report.json: invalid json: {exc}")
            else:
                if int(blocking) != 0:
                    self.errors.append(f"whitebox review blocking_issues must be 0, got {blocking}")
                if case_count is not None and int(case_count) != len(self.whitebox_defined_ids):
                    self.errors.append(
                        "tests/whitebox/review_report.json: case_count does not match cases.json "
                        f"({case_count} != {len(self.whitebox_defined_ids)})"
                    )

        if self.whitebox_defined_ids:
            self.whitebox_collected_ids = self.load_whitebox_evidence_ids(
                "tests/whitebox/results/pytest_collect.json"
            )
            if len(self.whitebox_collected_ids) != len(self.whitebox_defined_ids):
                self.errors.append(
                    "whitebox collect count mismatch: "
                    f"defined={len(self.whitebox_defined_ids)} collected={len(self.whitebox_collected_ids)}"
                )
            missing_collect = sorted(self.whitebox_defined_ids - self.whitebox_collected_ids)
            if missing_collect:
                self.errors.append(f"whitebox collect missing case IDs: {missing_collect}")

            self.whitebox_passed_ids = self.load_whitebox_evidence_ids(
                "tests/whitebox/results/pytest_result.json"
            )
            missing_result = sorted(self.whitebox_defined_ids - self.whitebox_passed_ids)
            if missing_result:
                self.errors.append(f"whitebox pytest result missing case IDs: {missing_result}")

    def check_evidence_index(self) -> None:
        rel_path = "tests/reports/evidence_index.json"
        path = self.require_file(rel_path)
        if path is None:
            return
        try:
            data = load_json(path)
        except Exception as exc:  # noqa: BLE001 - report validation detail
            self.errors.append(f"{rel_path}: invalid json: {exc}")
            return
        if not isinstance(data, dict):
            self.errors.append(f"{rel_path}: expected object")
            return
        if "status" in data and not is_pass(data["status"]):
            self.errors.append(f"{rel_path}: expected passed status, got {data['status']}")
        evidence = data.get("evidence")
        if not isinstance(evidence, list):
            self.errors.append(f"{rel_path}: evidence must be a list")
            return
        evidence_paths = {
            str(item.get("path", "")).strip() for item in evidence if isinstance(item, dict)
        }
        required_paths = {
            "tests/st/case_manifest.json",
            "tests/st/results/st_real_result.json",
            "tests/whitebox/results/pytest_collect.json",
            "tests/whitebox/results/pytest_result.json",
            "tests/reports/process_provenance.json",
        }
        missing_paths = sorted(required_paths - evidence_paths)
        if missing_paths:
            self.errors.append(f"{rel_path}: missing evidence paths: {missing_paths}")

        summary = data.get("summary", {})
        if isinstance(summary, dict):
            blackbox = summary.get("blackbox", {})
            if isinstance(blackbox, dict):
                expected = {
                    "required_count": len(self.blackbox_required_ids),
                    "executed_count": len(self.blackbox_real_passed_ids),
                    "passed_count": len(self.blackbox_real_passed_ids),
                }
                for key, value in expected.items():
                    if key in blackbox and int(blackbox[key]) != value:
                        self.errors.append(f"{rel_path}: blackbox.{key} mismatch ({blackbox[key]} != {value})")
            whitebox = summary.get("whitebox", {})
            if isinstance(whitebox, dict):
                expected = {
                    "defined_count": len(self.whitebox_defined_ids),
                    "collected_count": len(self.whitebox_collected_ids),
                    "passed_count": len(self.whitebox_passed_ids),
                }
                for key, value in expected.items():
                    if key in whitebox and int(whitebox[key]) != value:
                        self.errors.append(f"{rel_path}: whitebox.{key} mismatch ({whitebox[key]} != {value})")

    def check_process_provenance(self) -> None:
        rel_path = "tests/reports/process_provenance.json"
        path = self.require_file(rel_path)
        if path is None:
            return
        try:
            data = load_json(path)
        except Exception as exc:  # noqa: BLE001 - report validation detail
            self.errors.append(f"{rel_path}: invalid json: {exc}")
            return
        if not isinstance(data, dict):
            self.errors.append(f"{rel_path}: expected object")
            return
        if not is_pass(data.get("status")):
            self.errors.append(f"{rel_path}: expected passed status, got {data.get('status') or 'missing'}")

        entries = data.get("provenance")
        if not isinstance(entries, list):
            self.errors.append(f"{rel_path}: provenance must be a list")
            return

        expected = {
            "tests/st/design/provenance.json": ("blackbox_design", "ascendc-st-design"),
            "tests/whitebox/provenance.json": ("whitebox_design", "ascendc-whitebox-design"),
        }
        seen: set[str] = set()
        for index, item in enumerate(entries):
            item_context = f"{rel_path}: provenance[{index}]"
            if not isinstance(item, dict):
                self.errors.append(f"{item_context} must be an object")
                continue
            item_path = str(item.get("path", "")).strip()
            if not item_path:
                self.errors.append(f"{item_context}: missing path")
                continue
            if item_path in seen:
                self.errors.append(f"{rel_path}: duplicate provenance path {item_path}")
            seen.add(item_path)

            if item_path in expected:
                expected_kind, expected_skill = expected[item_path]
                if item.get("kind") != expected_kind:
                    self.errors.append(
                        f"{item_context}: expected kind {expected_kind}, got {item.get('kind') or 'missing'}"
                    )
                if item.get("skill_name") != expected_skill:
                    self.errors.append(
                        f"{item_context}: expected skill_name {expected_skill}, "
                        f"got {item.get('skill_name') or 'missing'}"
                    )

            referenced = self.resolve_operator_file(item_path, item_context)
            expected_hash = str(item.get("sha256", "")).strip()
            if not expected_hash:
                self.errors.append(f"{item_context}: missing sha256")
            elif referenced is not None:
                actual_hash = sha256_file(referenced)
                if actual_hash != expected_hash:
                    self.errors.append(
                        f"{item_context}: sha256 mismatch for {item_path} ({actual_hash} != {expected_hash})"
                    )

        missing = sorted(set(expected) - seen)
        if missing:
            self.errors.append(f"{rel_path}: missing provenance paths: {missing}")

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

        self.check_cp2(validate_trace=False)
        self.require_report_pass("tests/reports/iter3-acceptance-report.md")
        if self.blackbox_required_ids:
            manifest_path = self.operator_dir / "tests/st/case_manifest.json"
            try:
                manifest_items = get_case_items(load_json(manifest_path), "tests/st/case_manifest.json")
                manifest = {get_case_id(item, "tests/st/case_manifest.json"): item for item in manifest_items}
            except Exception as exc:  # noqa: BLE001 - report validation detail
                self.errors.append(f"tests/st/case_manifest.json: invalid manifest: {exc}")
                manifest = {}
            if manifest:
                self.blackbox_real_passed_ids = self.check_blackbox_result(
                    "tests/st/results/st_real_result.json",
                    manifest,
                    self.blackbox_required_ids,
                )
        self.check_whitebox()
        self.check_skill_provenance(
            "tests/whitebox/provenance.json",
            expected_skill_name="ascendc-whitebox-design",
            expected_invoked_by="main_agent",
            expected_scene="whitebox-design",
            required_steps=WHITEBOX_PROVENANCE_STEPS,
            required_outputs={
                "tests/whitebox/cases.json",
                "tests/whitebox/results/pytest_collect.json",
                "tests/whitebox/results/pytest_result.json",
            },
        )
        self.require_report_pass("tests/reports/test-branches-merge-exec-report.md")
        self.check_process_provenance()
        self.check_evidence_index()
        self.check_workflow_trace("cp3")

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
    parser.add_argument("operator_dir", help="Operator directory, for example operators/{operator_name}")
    parser.add_argument("--stage", choices=["cp2", "cp3"], required=True, help="Workflow gate to validate")
    parser.add_argument(
        "--min-whitebox-cases",
        type=int,
        default=50,
        help="Minimum acceptable cases.json entries for the selected whitebox coverage profile",
    )
    parser.add_argument(
        "--require-trace",
        action="store_true",
        help="Require tests/reports/workflow_trace.jsonl and validate workflow event order",
    )
    parser.add_argument(
        "--observer-audit-log",
        help=(
            "External audit JSONL produced by observe-workflow.py watch --audit-log. "
            "Required when --require-trace is used."
        ),
    )
    args = parser.parse_args()

    validator = Validator(
        Path(args.operator_dir),
        args.min_whitebox_cases,
        args.require_trace,
        Path(args.observer_audit_log) if args.observer_audit_log else None,
    )
    return validator.run(args.stage)


if __name__ == "__main__":
    sys.exit(main())
