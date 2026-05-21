#!/usr/bin/env python3
# Copyright (C) 2026 CANN. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Shared utilities for skill evaluation scripts."""

from pathlib import Path


def _parse_frontmatter_continuation(lines: list[str], start_idx: int) -> tuple[str, int]:
    """Parse a multi-line frontmatter value (YAML >, |, >-, |-).

    Returns (joined_value, next_index_after_continuation).
    """
    continuation: list[str] = []
    i = start_idx
    while i < len(lines) and (
        lines[i].startswith("  ") or lines[i].startswith("\t")
    ):
        continuation.append(lines[i].strip())
        i += 1
    return " ".join(continuation), i


def parse_skill_md(skill_path: Path) -> tuple[str, str, str]:
    """Parse a SKILL.md file, returning (name, description, full_content)."""
    content = (skill_path / "SKILL.md").read_text()
    lines = content.split("\n")

    if lines[0].strip() != "---":
        raise ValueError("SKILL.md missing frontmatter (no opening ---)")

    end_idx = None
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_idx = i
            break

    if end_idx is None:
        raise ValueError("SKILL.md missing frontmatter (no closing ---)")

    name = ""
    description = ""
    frontmatter_lines = lines[1:end_idx]
    i = 0
    while i < len(frontmatter_lines):
        line = frontmatter_lines[i]
        if line.startswith("name:"):
            name = line[len("name:"):].strip().strip('"').strip("'")
        elif line.startswith("description:"):
            value = line[len("description:"):].strip()
            if value in (">", "|", ">-", "|-"):
                description, i = _parse_frontmatter_continuation(
                    frontmatter_lines, i + 1
                )
                continue
            else:
                description = value.strip('"').strip("'")
        i += 1

    return name, description, content

