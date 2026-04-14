#!/usr/bin/env python3
"""Helpers for direct-invoke workflow gate checks."""

from __future__ import annotations

import re
from pathlib import Path


FRAGMENT_TABLE_COLUMNS = (
    "#",
    "fragment_name",
    "type",
    "input tensors",
    "output tensors",
    "core apis",
    "math definition",
)

DIRECT_PROJECT_FILES = (
    "CMakeLists.txt",
    "build.sh",
    "scripts/gen_data.py",
    "scripts/verify_result.py",
)

FRAGMENT_REPORT_TITLE = "# Fragment Validation Report"
FRAGMENT_REPORT_META = (
    "- fragment: {fragment_name}",
    "- build_exit_code: 0",
    "- run_exit_code: 0",
    "- verify_exit_code: 0",
)
FRAGMENT_REPORT_PASS_LINES = ("build PASS", "run PASS", "verify PASS")


def _normalize_heading(text: str) -> str:
    """Normalize whitespace inside a markdown heading for tolerant matching."""
    return " ".join(text.strip().split())


def _strip_heading_number(title: str) -> str:
    """Strip an optional numeric section prefix from a markdown heading title."""
    return re.sub(r"^\d+(?:\.\d+)*(?:[.)])?\s+", "", title)


def _heading_parts(text: str) -> tuple[int, str] | None:
    """Split a markdown heading into level and normalized title."""
    stripped = text.strip()
    if not stripped.startswith("#"):
        return None

    level = len(stripped) - len(stripped.lstrip("#"))
    title = stripped[level:].strip()
    if not title:
        return None

    return level, _normalize_heading(title)


def _heading_matches(line: str, heading: str) -> bool:
    """Return True when two markdown headings refer to the same logical section."""
    line_parts = _heading_parts(line)
    heading_parts = _heading_parts(heading)
    if line_parts is None or heading_parts is None:
        return False

    line_level, line_title = line_parts
    heading_level, heading_title = heading_parts
    if line_level != heading_level:
        return False

    return _strip_heading_number(line_title) == _strip_heading_number(heading_title)


def extract_markdown_section(text: str, heading: str) -> str | None:
    """Return the body of a markdown heading, or None when the heading is absent."""
    lines = text.splitlines()
    start_index = -1
    for index, line in enumerate(lines):
        if _heading_matches(line, heading):
            start_index = index
            break
    if start_index == -1:
        return None

    level = len(heading) - len(heading.lstrip("#"))
    body: list[str] = []

    for line in lines[start_index + 1 :]:
        if line.startswith("#"):
            next_level = len(line) - len(line.lstrip("#"))
            if next_level <= level:
                break
        body.append(line)

    return "\n".join(body)


def parse_fragment_table(design_text: str) -> list[str]:
    """Extract fragment names from the Kernel Decomposition fragment table."""
    lines = design_text.splitlines()
    header_index = -1
    for index, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        cells = [cell.strip().lower() for cell in line.strip().strip("|").split("|")]
        if tuple(cells) == FRAGMENT_TABLE_COLUMNS:
            header_index = index
            break
    if header_index == -1:
        return []

    fragment_names: list[str] = []
    row_pattern = re.compile(r"^\|\s*(\d+)\s*\|\s*([a-z][a-z0-9_]*)\s*\|")

    for line in lines[header_index + 1 :]:
        stripped = line.strip()
        if not stripped:
            if fragment_names:
                break
            continue
        if not stripped.startswith("|"):
            break
        if set(stripped.replace("|", "").replace("-", "").replace(" ", "")) == set():
            continue

        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) != 7:
            continue

        match = row_pattern.match(stripped)
        if match is None:
            continue
        fragment_names.append(match.group(2))

    return fragment_names


def parse_fragment_table_from_kernel_decomposition(design_text: str) -> list[str]:
    """Extract fragment names only from the Kernel Decomposition section."""
    decomposition_section = extract_markdown_section(design_text, "## Kernel Decomposition")
    if decomposition_section is None:
        return []
    return parse_fragment_table(decomposition_section)


def check_direct_scaffold(project_dir: Path, op_name: str) -> list[str]:
    """Verify that a direct-invoke project contains the required scaffold files."""
    errors = []

    if not project_dir.exists():
        return [f"Direct-invoke project directory not found: {project_dir}"]

    asc_path = project_dir / f"{op_name}.asc"
    if not asc_path.exists():
        errors.append(f"Missing direct-invoke kernel file: {asc_path.name}")

    for rel_path in DIRECT_PROJECT_FILES:
        target = project_dir / rel_path
        if not target.exists():
            errors.append(f"Missing direct-invoke scaffold file: {rel_path}")

    return errors


def check_fragment_batch(fragments_root: Path, fragment_names: list[str]) -> list[str]:
    """Verify that each fragment has a strict PASS validation report."""
    errors = []

    if not fragments_root.exists():
        return [f"Fragments root not found: {fragments_root}"]

    for fragment_name in fragment_names:
        fragment_dir = fragments_root / fragment_name
        report_path = fragment_dir / "validation_report.md"

        if not fragment_dir.exists():
            errors.append(f"Missing fragment directory: {fragment_dir}")
            continue
        if not report_path.exists():
            errors.append(f"Missing fragment validation report: {report_path}")
            continue

        content = report_path.read_text(encoding="utf-8", errors="replace")
        stripped_lines = [line.strip() for line in content.splitlines() if line.strip()]

        if not stripped_lines or stripped_lines[0] != FRAGMENT_REPORT_TITLE:
            errors.append(
                f"{fragment_name}: validation_report.md missing title '{FRAGMENT_REPORT_TITLE}'"
            )
            continue

        for required_line in FRAGMENT_REPORT_META:
            expected = required_line.format(fragment_name=fragment_name)
            if stripped_lines.count(expected) != 1:
                errors.append(
                    f"{fragment_name}: validation_report.md missing required line '{expected}'"
                )

        for pass_line in FRAGMENT_REPORT_PASS_LINES:
            if stripped_lines.count(pass_line) != 1:
                errors.append(
                    f"{fragment_name}: validation_report.md missing required status '{pass_line}'"
                )

        for phase in ("build", "run", "verify"):
            contradictory = [
                line for line in stripped_lines
                if line.startswith(f"{phase} ") and line != f"{phase} PASS"
            ]
            if contradictory:
                errors.append(
                    f"{fragment_name}: contradictory status for {phase}: {', '.join(contradictory)}"
                )

    return errors
