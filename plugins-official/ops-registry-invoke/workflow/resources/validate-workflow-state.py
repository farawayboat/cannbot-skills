#!/usr/bin/env python3
"""Validate ops-registry-invoke CP2/CP3 workflow evidence.

The validator treats Markdown reports as presentation material only. The gate is
driven by CSV case ids, JSON result evidence, pytest collect/run evidence, and
provenance hash checks.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml


PASS_STATUS = "✅通过"
PASSED_VALUES = {"passed", "pass", "success", "ok", "通过", "✅通过"}
SOURCE_SUFFIXES = {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".py"}
EXECUTION_EVIDENCE_SUFFIXES = {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".py", ".sh", ".log", ".txt"}
COMMON_OUTPUT_NAMES = {"y", "out", "output"}
BLACKBOX_MIN_LEVEL_COUNTS = {"L0": 5, "L1": 20, "L2": 4}
WHITEBOX_MIN_ENABLED_CASES = 50
WHITEBOX_MIN_PAIRWISE_COVERAGE_PCT = 95.0
DEFAULT_MAX_SUPPORTED_RANK = 8
ST_IMPLEMENTATION_EVIDENCE_PATTERNS = (
    re.compile(r"\baclnn[A-Za-z0-9_]*GetWorkspaceSize\b"),
    re.compile(r"\baclnn[A-Za-z0-9_]*\s*\("),
    re.compile(r"\baclrt[A-Za-z0-9_]*\b"),
    re.compile(r"\bcustom_opp\b"),
    re.compile(r"\blibcust[A-Za-z0-9_]*\.so\b"),
    re.compile(r"\bop_host\b"),
    re.compile(r"\bop_kernel\b"),
    re.compile(r"\bIMPLEMENTATION_UNDER_TEST\b"),
)
SPEC_REL_PATHS = (
    "REQUIREMENTS.md",
    "DESIGN.md",
    "TEST.md",
    "docs/REQUIREMENTS.md",
    "docs/DESIGN.md",
    "docs/TEST.md",
)
SCOPE_VIOLATION_PATTERNS = (
    re.compile(r"scope[-_ ]violation", re.I),
    re.compile(r"external same-name", re.I),
    re.compile(r"外部同名"),
    re.compile(r"external[^\n\r]*(custom\s+OPP|same-name)", re.I),
)


class WorkflowValidator:
    def __init__(self, operator_dir: Path) -> None:
        self.operator_dir = operator_dir
        self.errors: list[str] = []
        self.blackbox_summary: dict[str, int] = {}
        self.whitebox_summary: dict[str, int] = {}

    def rel(self, rel_path: str) -> Path:
        return self.operator_dir / rel_path

    def add_error(self, message: str) -> None:
        self.errors.append(message)

    def require_file(self, rel_path: str) -> Path | None:
        path = self.rel(rel_path)
        if not path.is_file():
            self.add_error(f"missing required file: {rel_path}")
            return None
        return path

    def load_json(self, rel_path: str) -> Any | None:
        path = self.require_file(rel_path)
        if path is None:
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            self.add_error(f"invalid JSON in {rel_path}: {exc}")
            return None

    def sha256_file(self, rel_path: str) -> str | None:
        path = self.require_file(rel_path)
        if path is None:
            return None
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def validate_report_status(self, rel_path: str) -> None:
        path = self.require_file(rel_path)
        if path is None:
            return
        text = path.read_text(encoding="utf-8", errors="replace")
        match = re.search(r"\*\*状态\*\*:\s*([^\n\r]+)", text)
        if not match:
            self.add_error(f"report lacks parsable status field: {rel_path}")
            return
        status = match.group(1).strip()
        if status != PASS_STATUS:
            self.add_error(f"report status is not {PASS_STATUS}: {rel_path} -> {status}")

    def validate_scope_safety(self) -> None:
        issue_dir = self.rel("issues")
        if not issue_dir.is_dir():
            return

        for path in sorted(issue_dir.rglob("*.md")):
            rel_path = path.relative_to(self.operator_dir).as_posix()
            text = path.read_text(encoding="utf-8", errors="replace")
            haystack = f"{path.name}\n{text}"
            if any(pattern.search(haystack) for pattern in SCOPE_VIOLATION_PATTERNS):
                self.add_error(
                    "scope safety violation blocks CP gate: "
                    f"{rel_path} records external same-name/custom OPP search evidence"
                )

    def csv_case_rows(self) -> list[dict[str, Any]]:
        base = self.rel("tests/st/testcases")
        if not base.is_dir():
            self.add_error("missing required directory: tests/st/testcases")
            return []

        rows: list[dict[str, Any]] = []
        csv_files = sorted(base.rglob("*.csv"))
        if not csv_files:
            self.add_error("no blackbox CSV files found under tests/st/testcases")
            return rows

        for path in csv_files:
            rel_path = path.relative_to(self.operator_dir).as_posix()
            inferred_level = self.infer_level_from_path(path)
            try:
                with path.open(newline="", encoding="utf-8") as handle:
                    reader = csv.DictReader(handle)
                    if not reader.fieldnames:
                        self.add_error(f"CSV lacks header: {rel_path}")
                        continue
                    if "case_id" not in reader.fieldnames and "testcase_name" not in reader.fieldnames:
                        self.add_error(f"CSV lacks case_id/testcase_name column: {rel_path}")
                        continue
                    for row in reader:
                        case_id = str(row.get("case_id") or row.get("testcase_name") or "").strip()
                        if case_id:
                            normalized = dict(row)
                            normalized["_case_id"] = case_id
                            normalized["_level"] = str(row.get("level") or inferred_level or "").upper()
                            normalized["_rel_path"] = rel_path
                            rows.append(normalized)
            except csv.Error as exc:
                self.add_error(f"invalid CSV in {rel_path}: {exc}")
        return rows

    def csv_case_ids(self) -> set[str]:
        return {row["_case_id"] for row in self.csv_case_rows()}

    def infer_level_from_path(self, path: Path) -> str:
        match = re.search(r"(?:^|[_/-])(L[0-2])(?:[_./-]|$)", path.as_posix(), re.I)
        return match.group(1).upper() if match else ""

    def row_text(self, row: dict[str, Any]) -> str:
        return " ".join(str(value) for key, value in row.items() if not key.startswith("_")).lower()

    def row_ranks(self, row: dict[str, Any]) -> set[int]:
        ranks: set[int] = set()
        for key in ("shape", "tensor_view_shapes", "input", "scenario", "expected"):
            raw = str(row.get(key, "")).strip()
            if not raw:
                continue
            ranks.update(self.ranks_from_literal(raw))
            ranks.update(self.ranks_from_square_brackets(raw))
        return ranks

    def spec_text(self) -> str:
        chunks: list[str] = []
        for rel_path in SPEC_REL_PATHS:
            path = self.rel(rel_path)
            if path.is_file():
                chunks.append(path.read_text(encoding="utf-8", errors="replace"))
        return "\n".join(chunks).lower()

    def tensor_parameter_names(self) -> list[str]:
        chunks: list[str] = []
        for base in ("op_api", "docs"):
            path = self.rel(base)
            if path.is_dir():
                for source in sorted(path.rglob("*")):
                    if source.is_file() and source.suffix.lower() in {".h", ".hpp", ".md"}:
                        chunks.append(source.read_text(encoding="utf-8", errors="replace"))
        chunks.append(self.spec_text())
        text = "\n".join(chunks)
        names: list[str] = []
        seen: set[str] = set()
        for match in re.finditer(
            r"(?:const\s+)?aclTensor\s*\*+\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?=[,)])",
            text,
            re.I,
        ):
            name = match.group(1).lower()
            if name not in seen:
                seen.add(name)
                names.append(name)
        return names

    def min_supported_rank_from_specs(self) -> int | None:
        text = self.spec_text()
        if not text:
            return None
        patterns = [
            r"rank\s+supports?\s+(\d+)\s*[-~至到]\s*\d+",
            r"rank\s+(?:range|范围)[^0-9]{0,30}(\d+)\s*[-~至到]\s*\d+",
            r"rank[^\n。；;]*(?:1\s*[-~至到]\s*\d+|为\s*1\s*到\s*\d+)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match and match.groups():
                return int(match.group(1))
            if match:
                return 1
        return None

    def max_supported_rank_from_specs(self) -> int | None:
        text = self.spec_text()
        if not text:
            return None

        candidates: list[int] = []
        patterns = [
            r"rank\s+supports?\s+1\s*[-~至到]\s*(\d+)",
            r"rank\s+(?:range|范围)[^0-9]{0,30}1\s*[-~至到]\s*(\d+)",
            r"rank\s*(?:<=|≤)\s*(\d+)",
            r"rank\s+greater\s+than\s+(\d+)[^\n。；;]*(?:not\s+supported|unsupported|not\s+support)",
            r"rank\s*>\s*(\d+)[^\n。；;]*(?:not\s+supported|unsupported|not\s+support|不支持)",
            r"rank[^\n。；;]*大于\s*(\d+)[^\n。；;]*不支持",
        ]
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                candidates.append(int(match.group(1)))
        return min(candidates) if candidates else DEFAULT_MAX_SUPPORTED_RANK

    def ranks_from_literal(self, raw: str) -> set[int]:
        try:
            value = ast.literal_eval(raw)
        except (SyntaxError, ValueError):
            return set()
        return self.ranks_from_value(value)

    def ranks_from_value(self, value: Any) -> set[int]:
        if isinstance(value, tuple):
            if all(isinstance(item, int) for item in value):
                return {len(value)}
            ranks: set[int] = set()
            for item in value:
                ranks.update(self.ranks_from_value(item))
            return ranks
        if isinstance(value, list):
            if all(isinstance(item, int) for item in value):
                return {len(value)}
            ranks: set[int] = set()
            for item in value:
                ranks.update(self.ranks_from_value(item))
            return ranks
        return set()

    def ranks_from_square_brackets(self, raw: str) -> set[int]:
        ranks: set[int] = set()
        for match in re.finditer(r"\[([0-9,\s]+)\]", raw):
            values = [part.strip() for part in match.group(1).split(",") if part.strip()]
            if values and all(part.isdigit() for part in values):
                ranks.add(len(values))
        return ranks

    def sequence_from_row(self, row: dict[str, Any], keys: tuple[str, ...]) -> list[Any]:
        for key in keys:
            raw = str(row.get(key, "")).strip()
            if not raw:
                continue
            try:
                value = ast.literal_eval(raw)
            except (SyntaxError, ValueError):
                continue
            if isinstance(value, tuple):
                return list(value)
            if isinstance(value, list):
                return value
        return []

    def l2_param_negative_axes(self, rows: list[dict[str, Any]]) -> dict[str, set[str]]:
        params = self.tensor_parameter_names()
        axes = {"dtype": set(), "format": set(), "nullptr": set()}
        for row in rows:
            text = self.row_text(row)
            dtypes = self.sequence_from_row(row, ("tensor_dtypes", "dtypes"))
            for param, dtype in zip(params, dtypes):
                if str(dtype).lower() not in {"float", "float32"}:
                    axes["dtype"].add(param)

            formats = self.sequence_from_row(row, ("tensor_formats", "formats"))
            for param, fmt in zip(params, formats):
                if str(fmt).lower() != "nd":
                    axes["format"].add(param)

            for param in params:
                escaped = re.escape(param)
                if re.search(rf"\b{escaped}\b[^\n,;|]*\bdtype\b|\bdtype\b[^\n,;|]*\b{escaped}\b", text):
                    axes["dtype"].add(param)
                if re.search(
                    rf"\b{escaped}\b[^\n,;|]*\b(format|layout)\b|\b(format|layout)\b[^\n,;|]*\b{escaped}\b",
                    text,
                ):
                    axes["format"].add(param)
                if re.search(
                    rf"\b{escaped}\b[^\n,;|]*\b(null|nullptr)\b|\b(null|nullptr)\b[^\n,;|]*\b{escaped}\b",
                    text,
                ):
                    axes["nullptr"].add(param)
        return axes

    def validate_blackbox_semantic_coverage(
        self,
        rows: list[dict[str, Any]],
        manifest: dict[str, dict[str, Any]],
    ) -> None:
        if not rows or not manifest:
            return

        levels: dict[str, set[str]] = {"L0": set(), "L1": set(), "L2": set()}
        all_text_parts: list[str] = []
        l2_text_parts: list[str] = []
        ranks: set[int] = set()
        valid_ranks: set[int] = set()
        l2_ranks: set[int] = set()

        for row in rows:
            case_id = row["_case_id"]
            manifest_level = str(manifest.get(case_id, {}).get("level", "")).upper()
            level = manifest_level or row.get("_level", "")
            if level in levels:
                levels[level].add(case_id)
            text = self.row_text(row)
            all_text_parts.append(text)
            if level == "L2":
                l2_text_parts.append(text)
            row_ranks = self.row_ranks(row)
            ranks.update(row_ranks)
            if level == "L2":
                l2_ranks.update(row_ranks)
            else:
                valid_ranks.update(row_ranks)

        for level, minimum in BLACKBOX_MIN_LEVEL_COUNTS.items():
            actual = len(levels[level])
            if actual < minimum:
                self.add_error(
                    "blackbox semantic coverage too thin: "
                    f"{level} requires at least {minimum} cases, got {actual}"
                )

        all_text = "\n".join(all_text_parts)
        l2_text = "\n".join(l2_text_parts)
        if "float" in all_text and not ("nan" in all_text and "inf" in all_text):
            self.add_error(
                "blackbox semantic coverage missing float special values: "
                "expected both nan and inf/-inf coverage"
            )
        if ranks and max(ranks) < 4:
            self.add_error(
                "blackbox semantic coverage missing high-rank tensor shape: "
                f"max observed rank is {max(ranks)}"
            )

        max_supported_rank = self.max_supported_rank_from_specs()
        if max_supported_rank is not None:
            if max_supported_rank not in valid_ranks:
                self.add_error(
                    "blackbox semantic coverage missing max-rank valid tensor: "
                    f"max-rank {max_supported_rank} not covered; "
                    f"observed valid ranks={sorted(valid_ranks)}"
                )
            if not any(rank > max_supported_rank for rank in l2_ranks):
                self.add_error(
                    "blackbox semantic coverage missing max-rank rejection case: "
                    f"L2 must include rank > {max_supported_rank}; "
                    f"observed L2 ranks={sorted(l2_ranks)}"
                )

        l2_requirements = {
            "dtype": r"dtype",
            "format": r"format|layout",
            "rank/dim": r"rank|dim",
            "shape/broadcast": r"shape|broadcast",
        }
        for name, pattern in l2_requirements.items():
            if not re.search(pattern, l2_text):
                self.add_error(
                    "blackbox semantic coverage missing L2 exception class: "
                    f"{name}"
                )

        min_supported_rank = self.min_supported_rank_from_specs()
        if min_supported_rank == 1 and 0 not in l2_ranks:
            self.add_error(
                "blackbox semantic coverage missing rank lower-bound rejection case: "
                "L2 must include rank 0 when supported rank starts at 1"
            )

        tensor_params = self.tensor_parameter_names()
        if tensor_params:
            negative_axes = self.l2_param_negative_axes(rows)
            for axis in ("dtype", "format", "nullptr"):
                missing = sorted(set(tensor_params) - negative_axes[axis])
                if missing:
                    self.add_error(
                        "blackbox semantic coverage missing per-parameter "
                        f"{axis} negative cases: {missing}"
                    )

    def canonical_factor_value(self, value: str) -> Any:
        raw = str(value).strip()
        if raw == "":
            return raw
        try:
            return ast.literal_eval(raw)
        except (SyntaxError, ValueError):
            return raw

    def load_yaml_file(self, rel_path: str) -> Any | None:
        path = self.require_file(rel_path)
        if path is None:
            return None
        try:
            return yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            self.add_error(f"invalid YAML in {rel_path}: {exc}")
            return None

    def values_match_constraint(
        self,
        source_value: Any,
        target_value: Any,
        source_index: Any,
        target_index: Any,
    ) -> bool:
        if source_index is None and target_index is None:
            return source_value == target_value
        if not isinstance(source_index, int) or not isinstance(target_index, int):
            return False
        if not isinstance(source_value, list) or not isinstance(target_value, list):
            return False
        if source_index >= len(source_value) or target_index >= len(target_value):
            return False
        return source_value[source_index] == target_value[target_index]

    def validate_blackbox_design_constraints(self) -> None:
        constraints_path = self.rel("tests/st/design/05_约束定义.yaml")
        values_path = self.rel("tests/st/design/07_因子值.csv")
        if not constraints_path.exists() and not values_path.exists():
            return
        if not constraints_path.is_file() or not values_path.is_file():
            if not constraints_path.is_file():
                self.add_error("missing required file: tests/st/design/05_约束定义.yaml")
            if not values_path.is_file():
                self.add_error("missing required file: tests/st/design/07_因子值.csv")
            return

        constraints_data = self.load_yaml_file("tests/st/design/05_约束定义.yaml")
        if not isinstance(constraints_data, dict):
            self.add_error("tests/st/design/05_约束定义.yaml must be a mapping")
            return
        constraints = constraints_data.get("constraints")
        if not isinstance(constraints, list):
            self.add_error("tests/st/design/05_约束定义.yaml must contain a constraints list")
            return

        try:
            with values_path.open(newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                rows = list(reader)
                fieldnames = set(reader.fieldnames or [])
        except csv.Error as exc:
            self.add_error(f"invalid CSV in tests/st/design/07_因子值.csv: {exc}")
            return
        if not rows:
            self.add_error("tests/st/design/07_因子值.csv has no factor rows")
            return

        for constraint in constraints:
            if not isinstance(constraint, dict) or constraint.get("type") != "match":
                continue
            sources = constraint.get("sources", [])
            if not sources:
                continue
            source = sources[0]
            targets: list[str] = []
            if constraint.get("target"):
                targets.append(str(constraint["target"]))
            targets.extend(str(target) for target in constraint.get("targets", []))
            if not targets:
                continue
            constraint_id = str(constraint.get("id") or "unnamed-match")
            source_index = constraint.get("source_index")
            target_index = constraint.get("target_index")
            required_columns = [source, *targets]
            missing_columns = [name for name in required_columns if name not in fieldnames]
            if missing_columns:
                self.add_error(
                    "blackbox design factor values missing match constraint columns: "
                    f"{constraint_id} -> {missing_columns}"
                )
                continue
            for row_index, row in enumerate(rows, start=1):
                source_value = self.canonical_factor_value(row[source])
                for target in targets:
                    target_value = self.canonical_factor_value(row[target])
                    if not self.values_match_constraint(
                        source_value,
                        target_value,
                        source_index,
                        target_index,
                    ):
                        self.add_error(
                            "blackbox design factor values violate match constraint: "
                            f"{constraint_id} row={row_index} {source}={row[source]} "
                            f"{target}={row[target]}"
                        )
                        return

    def blackbox_execution_evidence_text(self, rel_base: str) -> tuple[str, list[str]]:
        base = self.rel(rel_base)
        if not base.is_dir():
            return "", []

        chunks: list[str] = []
        rel_paths: list[str] = []
        excluded_parts = {
            "tests/st/testcases/",
            "tests/st/results/",
            "tests/st/design/",
        }
        excluded_names = {
            "case_manifest.json",
            "case_coverage.md",
        }

        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel_path = path.relative_to(self.operator_dir).as_posix()
            if any(part in rel_path for part in excluded_parts):
                continue
            if path.name in excluded_names or path.name.startswith("generate_"):
                continue
            if path.suffix not in EXECUTION_EVIDENCE_SUFFIXES and path.name != "CMakeLists.txt":
                continue
            rel_paths.append(rel_path)
            chunks.append(path.read_text(encoding="utf-8", errors="replace"))
        return "\n".join(chunks), rel_paths

    def validate_blackbox_execution_evidence(
        self,
        required_ids: set[str],
        manifest: dict[str, dict[str, Any]],
        results: dict[str, dict[str, Any]],
    ) -> None:
        if not required_ids or not results:
            return

        st_text, st_paths = self.blackbox_execution_evidence_text("tests/st")
        ut_text, ut_paths = self.blackbox_execution_evidence_text("tests/ut")
        combined_text = f"{st_text}\n{ut_text}"

        missing_st: list[str] = []
        missing_ut: list[str] = []
        missing_unknown: list[str] = []
        requires_st_implementation = False

        for case_id in sorted(required_ids):
            entry = results.get(case_id)
            if not entry or entry.get("smoke_only") is True:
                continue
            route = str(entry.get("route") or "").strip()
            accepted_routes = manifest[case_id].get("accepted_routes", [])
            if route in {"st_cpp", "st_real"} or (
                not route and isinstance(accepted_routes, list) and any(str(item).startswith("st_") for item in accepted_routes)
            ):
                requires_st_implementation = True
                if case_id not in st_text:
                    missing_st.append(case_id)
            elif route == "ut_host":
                if case_id not in ut_text:
                    missing_ut.append(case_id)
            elif case_id not in combined_text:
                missing_unknown.append(case_id)

        if missing_st:
            self.add_error(
                "blackbox execution evidence lacks ST case_id mappings: "
                f"{missing_st}; checked files={st_paths}"
            )
        if missing_ut:
            self.add_error(
                "blackbox execution evidence lacks UT/Host case_id mappings: "
                f"{missing_ut}; checked files={ut_paths}"
            )
        if missing_unknown:
            self.add_error(
                "blackbox execution evidence lacks case_id mappings for unknown routes: "
                f"{missing_unknown}; checked files={sorted(set(st_paths + ut_paths))}"
            )
        if requires_st_implementation and not any(pattern.search(st_text) for pattern in ST_IMPLEMENTATION_EVIDENCE_PATTERNS):
            self.add_error(
                "blackbox ST execution evidence lacks implementation invocation marker; "
                "non-smoke ST routes must show ACLNN/custom_opp/libcust/op_host/op_kernel "
                f"or IMPLEMENTATION_UNDER_TEST evidence; checked files={st_paths}"
            )

    def manifest_cases(self) -> dict[str, dict[str, Any]]:
        data = self.load_json("tests/st/case_manifest.json")
        cases = data.get("cases") if isinstance(data, dict) else None
        if not isinstance(cases, list):
            self.add_error("tests/st/case_manifest.json must contain a cases list")
            return {}

        result: dict[str, dict[str, Any]] = {}
        for index, item in enumerate(cases):
            if not isinstance(item, dict):
                self.add_error(f"manifest case at index {index} is not an object")
                continue
            case_id = str(item.get("case_id") or item.get("id") or "").strip()
            if not case_id:
                self.add_error(f"manifest case at index {index} lacks case_id")
                continue
            result[case_id] = item
        if not result:
            self.add_error("case_manifest.json has no usable case ids")
        return result

    def result_entries(self, rel_path: str) -> dict[str, dict[str, Any]]:
        data = self.load_json(rel_path)
        entries: Any
        if isinstance(data, dict):
            entries = data.get("results", data.get("cases", []))
        elif isinstance(data, list):
            entries = data
        else:
            entries = []

        if not isinstance(entries, list):
            self.add_error(f"{rel_path} must contain a results list")
            return {}

        result: dict[str, dict[str, Any]] = {}
        for index, item in enumerate(entries):
            if not isinstance(item, dict):
                self.add_error(f"{rel_path} result at index {index} is not an object")
                continue
            case_id = str(item.get("case_id") or item.get("id") or "").strip()
            if not case_id:
                self.add_error(f"{rel_path} result at index {index} lacks case_id")
                continue
            result[case_id] = item
        return result

    def is_passed_entry(self, entry: dict[str, Any]) -> bool:
        raw = entry.get("status", entry.get("result", ""))
        return str(raw).strip().lower() in PASSED_VALUES or str(raw).strip() in PASSED_VALUES

    def is_passed_status(self, raw: Any) -> bool:
        return str(raw).strip().lower() in PASSED_VALUES or str(raw).strip() in PASSED_VALUES

    def numeric_values_for_keys(self, value: Any, keys: set[str]) -> list[float]:
        values: list[float] = []
        if isinstance(value, dict):
            for key, item in value.items():
                if key in keys and isinstance(item, (int, float)) and not isinstance(item, bool):
                    values.append(float(item))
                values.extend(self.numeric_values_for_keys(item, keys))
        elif isinstance(value, list):
            for item in value:
                values.extend(self.numeric_values_for_keys(item, keys))
        return values

    def first_numeric_for_keys(self, value: Any, keys: set[str]) -> float | None:
        values = self.numeric_values_for_keys(value, keys)
        return values[0] if values else None

    def validate_result_summary(self, rel_path: str, *, label: str) -> None:
        data = self.load_json(rel_path)
        if data is None:
            return
        if not isinstance(data, dict):
            self.add_error(f"{rel_path} must be a JSON object")
            return

        status = data.get("status")
        if str(status).strip().lower() not in PASSED_VALUES and str(status).strip() not in PASSED_VALUES:
            self.add_error(f"{rel_path} status is not passed: {status!r}")

        entries = data.get("results", [])
        if not isinstance(entries, list) or not entries:
            self.add_error(f"{rel_path} must contain a non-empty results list")
            entries = []

        passed_entries = 0
        failed_entries = 0
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                self.add_error(f"{rel_path} {label} result at index {index} is not an object")
                continue
            if self.is_passed_entry(entry):
                passed_entries += 1
            else:
                failed_entries += 1

        summary = data.get("summary", {})
        if not isinstance(summary, dict):
            self.add_error(f"{rel_path} summary must be an object")
            return

        total = summary.get("total")
        passed = summary.get("passed")
        failed = summary.get("failed")
        if not isinstance(total, int) or total <= 0:
            self.add_error(f"{rel_path} summary.total must be a positive integer")
        if failed != 0:
            self.add_error(f"{rel_path} summary.failed expected 0, got {failed!r}")
        if isinstance(total, int) and passed != total:
            self.add_error(f"{rel_path} summary.passed expected {total}, got {passed!r}")
        if failed_entries:
            self.add_error(f"{rel_path} contains failed {label} results: {failed_entries}")
        if isinstance(total, int) and total != len(entries):
            self.add_error(f"{rel_path} summary.total does not match results length: {total} vs {len(entries)}")
        if isinstance(passed, int) and passed != passed_entries:
            self.add_error(f"{rel_path} summary.passed does not match passed results: {passed} vs {passed_entries}")

    def aclnn_workspace_tensor_names(self) -> tuple[list[str], list[str]]:
        op_api_dir = self.operator_dir / "op_api"
        if not op_api_dir.is_dir():
            return [], []

        for header in sorted(op_api_dir.glob("aclnn_*.h")):
            text = header.read_text(encoding="utf-8", errors="replace")
            match = re.search(r"\b\w+GetWorkspaceSize\s*\((.*?)\)\s*;", text, re.S)
            if not match:
                continue
            tensor_names = re.findall(r"\bconst\s+aclTensor\s*\*\s*([A-Za-z_]\w*)", match.group(1))
            if not tensor_names:
                continue
            if len(tensor_names) == 1:
                return tensor_names, []
            return tensor_names[:-1], [tensor_names[-1]]
        return [], []

    def ut_source_text(self) -> tuple[str, list[str]]:
        ut_dir = self.operator_dir / "tests/ut"
        if not ut_dir.is_dir():
            return "", []

        chunks: list[str] = []
        rel_paths: list[str] = []
        for path in sorted(ut_dir.rglob("*")):
            if not path.is_file() or path.suffix not in SOURCE_SUFFIXES:
                continue
            rel_path = path.relative_to(self.operator_dir).as_posix()
            rel_paths.append(rel_path)
            chunks.append(path.read_text(encoding="utf-8", errors="replace"))
        return "\n".join(chunks), rel_paths

    def validate_ut_source_alignment(self) -> None:
        input_names, output_names = self.aclnn_workspace_tensor_names()
        source_text, source_paths = self.ut_source_text()

        if not source_paths:
            self.add_error("missing UT source files under tests/ut")
            return
        if not input_names:
            return

        allowed_names = set(input_names) | set(output_names) | COMMON_OUTPUT_NAMES
        missing_input_names = [
            name for name in input_names if not re.search(rf"\b{re.escape(name)}\b", source_text)
        ]
        if missing_input_names:
            self.add_error(
                "tests/ut source does not reference ACLNN input names: "
                f"{missing_input_names}"
            )

        stale_aliases = {"x1", "x2", "input1", "input2"} - allowed_names
        for alias in sorted(stale_aliases):
            if re.search(rf"\b{re.escape(alias)}\b", source_text):
                self.add_error(
                    "tests/ut source uses stale or undeclared tensor identifier "
                    f"{alias!r}; expected ACLNN inputs {input_names}"
                )

    def validate_ut(self) -> None:
        self.validate_result_summary("tests/ut/test-report.json", label="UT")
        self.validate_ut_source_alignment()

    def validate_provenance(
        self,
        rel_path: str,
        *,
        skill_name: str,
        invoked_by: str,
        scene: str,
    ) -> None:
        data = self.load_json(rel_path)
        if not isinstance(data, dict):
            self.add_error(f"{rel_path} must be a JSON object")
            return

        checks = {
            "status": "passed",
            "skill_name": skill_name,
            "scene": scene,
        }
        for key, expected in checks.items():
            actual = data.get(key)
            if actual != expected:
                self.add_error(f"{rel_path} {key} expected {expected!r}, got {actual!r}")

        actual_invoked_by = data.get("invoked_by")
        if actual_invoked_by != invoked_by:
            self.add_error(f"{rel_path} invoked_by expected {invoked_by!r}, got {actual_invoked_by!r}")

        steps = data.get("required_steps")
        if not isinstance(steps, list) or not steps:
            self.add_error(f"{rel_path} required_steps must be a non-empty list")
        else:
            for step in steps:
                if not isinstance(step, dict) or step.get("status") != "passed":
                    self.add_error(f"{rel_path} has non-passed required step: {step!r}")

        outputs = data.get("output_paths")
        if not isinstance(outputs, list) or not outputs:
            self.add_error(f"{rel_path} output_paths must be a non-empty list")
            return

        for output in outputs:
            if not isinstance(output, dict):
                self.add_error(f"{rel_path} output entry is not an object: {output!r}")
                continue
            output_path = str(output.get("path", "")).strip()
            expected_sha = str(output.get("sha256", "")).strip()
            if not output_path or not expected_sha:
                self.add_error(f"{rel_path} output entry lacks path or sha256: {output!r}")
                continue
            actual_sha = self.sha256_file(output_path)
            if actual_sha and actual_sha != expected_sha:
                self.add_error(
                    f"{rel_path} sha256 mismatch for {output_path}: "
                    f"expected {expected_sha}, got {actual_sha}"
                )

    def validate_blackbox(self, result_rel_path: str) -> None:
        self.require_file("TEST.md")
        self.require_file("tests/st/case_coverage.md")
        csv_rows = self.csv_case_rows()
        csv_ids = {row["_case_id"] for row in csv_rows}
        manifest = self.manifest_cases()
        manifest_ids = set(manifest)

        if csv_ids and manifest_ids and csv_ids != manifest_ids:
            self.add_error(
                "case_manifest.json case ids do not match CSV case ids: "
                f"missing_in_manifest={sorted(csv_ids - manifest_ids)}, "
                f"extra_in_manifest={sorted(manifest_ids - csv_ids)}"
            )

        results = self.result_entries(result_rel_path)
        required_ids = {
            case_id
            for case_id, item in manifest.items()
            if bool(item.get("required", True))
        }
        passed_ids: set[str] = set()
        failed_ids: set[str] = set()
        smoke_only_ids: set[str] = set()
        route_errors: list[str] = []

        for case_id in sorted(required_ids):
            entry = results.get(case_id)
            if not entry:
                continue
            if entry.get("smoke_only") is True:
                smoke_only_ids.add(case_id)
                continue
            accepted_routes = manifest[case_id].get("accepted_routes", [])
            route = entry.get("route")
            if route and isinstance(accepted_routes, list) and accepted_routes and route not in accepted_routes:
                route_errors.append(f"{case_id}:{route}")
            if self.is_passed_entry(entry):
                passed_ids.add(case_id)
            else:
                failed_ids.add(case_id)

        missing_ids = required_ids - set(results)
        if missing_ids:
            self.add_error(f"{result_rel_path} missing required case ids: {sorted(missing_ids)}")
        if failed_ids:
            self.add_error(f"{result_rel_path} failed required case ids: {sorted(failed_ids)}")
        if smoke_only_ids:
            self.add_error(f"{result_rel_path} smoke_only results cannot count as passed: {sorted(smoke_only_ids)}")
        if route_errors:
            self.add_error(f"{result_rel_path} uses routes outside accepted_routes: {route_errors}")

        self.blackbox_summary = {
            "required": len(required_ids),
            "passed": len(passed_ids),
            "failed": len(failed_ids) + len(smoke_only_ids),
            "missing": len(missing_ids),
        }

        self.validate_blackbox_execution_evidence(required_ids, manifest, results)
        self.validate_blackbox_semantic_coverage(csv_rows, manifest)
        self.validate_blackbox_design_constraints()
        self.validate_provenance(
            "tests/st/design/provenance.json",
            skill_name="ascendc-st-design",
            invoked_by="ascendc-ops-tester",
            scene="blackbox-design",
        )

    def enabled_whitebox_ids(self) -> set[str]:
        data = self.load_json("tests/whitebox/cases.json")
        cases = data.get("cases") if isinstance(data, dict) else None
        if not isinstance(cases, list):
            self.add_error("tests/whitebox/cases.json must contain a cases list")
            return set()
        enabled: set[str] = set()
        for index, item in enumerate(cases):
            if not isinstance(item, dict):
                self.add_error(f"whitebox case at index {index} is not an object")
                continue
            if item.get("enabled", True) is False:
                continue
            case_id = str(item.get("case_id") or item.get("id") or "").strip()
            if not case_id:
                self.add_error(f"whitebox case at index {index} lacks case_id")
                continue
            enabled.add(case_id)
        if not enabled:
            self.add_error("tests/whitebox/cases.json has no enabled case ids")
        return enabled

    def collected_whitebox_ids(self) -> set[str]:
        data = self.load_json("tests/whitebox/results/pytest_collect.json")
        if isinstance(data, dict):
            raw = data.get("collected_case_ids", data.get("case_ids", data.get("collected", [])))
        elif isinstance(data, list):
            raw = data
        else:
            raw = []

        collected: set[str] = set()
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, dict):
                    case_id = str(item.get("case_id") or item.get("id") or "").strip()
                else:
                    case_id = str(item).strip()
                if case_id:
                    collected.add(case_id)
        else:
            self.add_error("pytest_collect.json collected case ids must be a list")
        return collected

    def validate_whitebox(self) -> None:
        for rel_path in [
            "tests/whitebox/path_list.json",
            "tests/whitebox/param_def.json",
            "tests/whitebox/test_design.md",
            "tests/whitebox/verification_report.json",
            "tests/whitebox/coverage_report.json",
            "tests/whitebox/review_report.json",
        ]:
            self.require_file(rel_path)
        whitebox_tests = list((self.operator_dir / "tests/whitebox").glob("test_*.py"))
        if not whitebox_tests:
            self.add_error("missing whitebox pytest file: tests/whitebox/test_{op_name}.py")

        enabled_ids = self.enabled_whitebox_ids()
        collected_ids = self.collected_whitebox_ids()
        pytest_results = self.result_entries("tests/whitebox/results/pytest_result.json")

        if enabled_ids != collected_ids:
            self.add_error(
                "pytest_collect.json case ids do not match enabled whitebox cases: "
                f"missing_in_collect={sorted(enabled_ids - collected_ids)}, "
                f"extra_in_collect={sorted(collected_ids - enabled_ids)}"
            )

        passed_ids: set[str] = set()
        failed_ids: set[str] = set()
        for case_id in sorted(enabled_ids):
            entry = pytest_results.get(case_id)
            if not entry:
                continue
            if self.is_passed_entry(entry):
                passed_ids.add(case_id)
            else:
                failed_ids.add(case_id)
        missing_result_ids = enabled_ids - set(pytest_results)
        if missing_result_ids:
            self.add_error(f"pytest_result.json missing enabled case ids: {sorted(missing_result_ids)}")
        if failed_ids:
            self.add_error(f"pytest_result.json failed enabled case ids: {sorted(failed_ids)}")

        self.validate_whitebox_semantic_coverage(enabled_ids)

        self.whitebox_summary = {
            "enabled": len(enabled_ids),
            "collected": len(collected_ids),
            "passed": len(passed_ids),
            "failed": len(failed_ids),
            "missing": len(missing_result_ids),
        }

        self.validate_provenance(
            "tests/whitebox/provenance.json",
            skill_name="ascendc-whitebox-design",
            invoked_by="main_agent",
            scene="whitebox-design",
        )

    def validate_whitebox_semantic_coverage(self, enabled_ids: set[str]) -> None:
        enabled_count = len(enabled_ids)
        if enabled_count < WHITEBOX_MIN_ENABLED_CASES:
            self.add_error(
                "whitebox semantic coverage too thin: "
                f"medium coverage requires at least {WHITEBOX_MIN_ENABLED_CASES} enabled cases, "
                f"got {enabled_count}"
            )

        coverage = self.load_json("tests/whitebox/coverage_report.json")
        if isinstance(coverage, dict):
            status = coverage.get("status")
            if status is not None and not self.is_passed_status(status):
                self.add_error(f"tests/whitebox/coverage_report.json status is not passed: {status!r}")
            pairwise_values = self.numeric_values_for_keys(
                coverage,
                {"avg_pairwise_coverage_pct", "pairwise_coverage_pct", "coverage_pct"},
            )
            if not pairwise_values:
                self.add_error("whitebox semantic coverage missing pairwise coverage metric")
            elif min(pairwise_values) < WHITEBOX_MIN_PAIRWISE_COVERAGE_PCT:
                self.add_error(
                    "whitebox semantic coverage too low: "
                    f"pairwise coverage requires >= {WHITEBOX_MIN_PAIRWISE_COVERAGE_PCT:g}%, "
                    f"got {min(pairwise_values):g}%"
                )
        elif coverage is not None:
            self.add_error("tests/whitebox/coverage_report.json must be a JSON object")

        verification = self.load_json("tests/whitebox/verification_report.json")
        if isinstance(verification, dict):
            status = verification.get("status")
            if status is not None and not self.is_passed_status(status):
                self.add_error(f"tests/whitebox/verification_report.json status is not passed: {status!r}")
        elif verification is not None:
            self.add_error("tests/whitebox/verification_report.json must be a JSON object")

        review = self.load_json("tests/whitebox/review_report.json")
        if isinstance(review, dict):
            status = review.get("status")
            if status is not None and not self.is_passed_status(status):
                self.add_error(f"tests/whitebox/review_report.json status is not passed: {status!r}")
            blocking = self.first_numeric_for_keys(review, {"blocking_issues", "failed_checks"})
            if blocking is not None and blocking != 0:
                self.add_error(f"tests/whitebox/review_report.json blocking/failed checks expected 0, got {blocking:g}")
            findings = review.get("findings")
            if isinstance(findings, list) and findings:
                self.add_error("tests/whitebox/review_report.json contains findings")
        elif review is not None:
            self.add_error("tests/whitebox/review_report.json must be a JSON object")

    def validate_process_provenance(self) -> None:
        data = self.load_json("tests/reports/process_provenance.json")
        entries = data.get("provenance") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            self.add_error("process_provenance.json must contain a provenance list")
            return
        by_path = {
            str(item.get("path", "")).strip(): item
            for item in entries
            if isinstance(item, dict)
        }
        for rel_path in ["tests/st/design/provenance.json", "tests/whitebox/provenance.json"]:
            entry = by_path.get(rel_path)
            if not entry:
                self.add_error(f"process_provenance.json missing provenance path: {rel_path}")
                continue
            expected_sha = str(entry.get("sha256", "")).strip()
            actual_sha = self.sha256_file(rel_path)
            if actual_sha and actual_sha != expected_sha:
                self.add_error(
                    f"process_provenance.json sha256 mismatch for {rel_path}: "
                    f"expected {expected_sha}, got {actual_sha}"
                )

    def validate_evidence_index(self) -> None:
        data = self.load_json("tests/reports/evidence_index.json")
        if not isinstance(data, dict):
            self.add_error("evidence_index.json must be a JSON object")
            return

        if data.get("status") != "passed":
            self.add_error(f"evidence_index.json status expected 'passed', got {data.get('status')!r}")

        entries = data.get("evidence_paths", [])
        paths: dict[str, dict[str, Any]] = {}
        if isinstance(entries, list):
            for item in entries:
                if isinstance(item, dict):
                    path = str(item.get("path", "")).strip()
                    if path:
                        paths[path] = item
                elif isinstance(item, str):
                    paths[item] = {"path": item}
        else:
            self.add_error("evidence_index.json evidence_paths must be a list")

        for rel_path in [
            "tests/st/case_manifest.json",
            "tests/st/results/st_real_result.json",
            "tests/whitebox/results/pytest_collect.json",
            "tests/whitebox/results/pytest_result.json",
            "tests/reports/process_provenance.json",
        ]:
            if rel_path not in paths:
                self.add_error(f"evidence_index.json missing evidence path: {rel_path}")

        process_entry = paths.get("tests/reports/process_provenance.json")
        if process_entry and process_entry.get("sha256"):
            actual_sha = self.sha256_file("tests/reports/process_provenance.json")
            if actual_sha and actual_sha != process_entry["sha256"]:
                self.add_error("evidence_index.json process_provenance.json sha256 mismatch")

        summary = data.get("summary", {})
        if isinstance(summary, dict):
            self.compare_summary("blackbox", self.blackbox_summary, summary.get("blackbox"))
            self.compare_summary("whitebox", self.whitebox_summary, summary.get("whitebox"))
        else:
            self.add_error("evidence_index.json summary must be an object")

    def compare_summary(self, name: str, computed: dict[str, int], actual: Any) -> None:
        if not isinstance(actual, dict):
            self.add_error(f"evidence_index.json summary.{name} must be an object")
            return
        for key, expected_value in computed.items():
            if key in actual and actual[key] != expected_value:
                self.add_error(
                    f"evidence_index.json summary.{name}.{key} expected "
                    f"{expected_value}, got {actual[key]}"
                )

    def validate_cp2(self) -> None:
        self.validate_scope_safety()
        self.validate_report_status("tests/reports/iter3-integration-report.md")
        self.validate_ut()
        self.validate_blackbox("tests/st/results/st_dev_result.json")

    def validate_cp3(self) -> None:
        self.validate_scope_safety()
        self.validate_report_status("tests/reports/iter3-acceptance-report.md")
        self.validate_report_status("tests/reports/test-branches-merge-exec-report.md")
        self.validate_ut()
        self.validate_blackbox("tests/st/results/st_real_result.json")
        self.validate_whitebox()
        self.validate_process_provenance()
        self.validate_evidence_index()

    def print_result(self, stage: str) -> int:
        print(f"stage: {stage}")
        if self.blackbox_summary:
            print(f"blackbox: {json.dumps(self.blackbox_summary, sort_keys=True)}")
        if self.whitebox_summary:
            print(f"whitebox: {json.dumps(self.whitebox_summary, sort_keys=True)}")
        if self.errors:
            print("errors:")
            for error in self.errors:
                print(f"- {error}")
            print("STATUS: FAILED")
            return 1
        print("STATUS: PASSED")
        return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=["cp2", "cp3"], required=True)
    parser.add_argument("--operator-dir", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    operator_dir = args.operator_dir.resolve()
    validator = WorkflowValidator(operator_dir)
    if not operator_dir.is_dir():
        validator.add_error(f"operator directory does not exist: {operator_dir}")
    elif args.stage == "cp2":
        validator.validate_cp2()
    else:
        validator.validate_cp3()
    return validator.print_result(args.stage)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
