#!/usr/bin/env python3
"""Validate a memory tree against the Phase 1 spec."""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

from _memory_common import (
    CONFIDENCE_VALUES,
    CORE_TYPES,
    EXPERIENCE_TYPES,
    MemoryError,
    MemoryEntry,
    STATUS_VALUES,
    ensure_memory_root,
    load_entries,
    make_issue,
    resolve_entry_path,
)


COMMON_REQUIRED_FIELDS = ("id", "layer", "type", "title", "created", "updated", "verified", "status")


def validate_entry(memory_root: Path, entry: MemoryEntry, known_ids: set[str]) -> list:
    issues = []
    missing = [field for field in COMMON_REQUIRED_FIELDS if field not in entry.frontmatter]
    for field in missing:
        issues.append(make_issue("error", entry.path, f"missing required field: {field}"))

    if entry.id != entry.path.relative_to(memory_root).with_suffix("").as_posix():
        issues.append(make_issue("error", entry.path, "id does not match file path"))

    if entry.layer not in {"core", "experience"}:
        issues.append(make_issue("error", entry.path, f"invalid layer: {entry.layer}"))
        return issues

    valid_types = set(CORE_TYPES if entry.layer == "core" else EXPERIENCE_TYPES)
    if entry.note_type not in valid_types:
        issues.append(make_issue("error", entry.path, f"invalid type for layer {entry.layer}: {entry.note_type}"))

    if entry.status not in STATUS_VALUES:
        issues.append(make_issue("error", entry.path, f"invalid status: {entry.status}"))

    if not isinstance(entry.verified, bool):
        issues.append(make_issue("error", entry.path, "verified must be a boolean"))

    if entry.status == "superseded" and not entry.superseded_by:
        issues.append(make_issue("error", entry.path, "superseded_by is required when status is superseded"))

    if entry.layer == "core":
        if not str(entry.frontmatter.get("source", "")).strip():
            issues.append(make_issue("error", entry.path, "core entries require source"))
        if entry.verified is False and not entry.frontmatter.get("provenance"):
            issues.append(make_issue("error", entry.path, "unverified core entries require provenance"))
    else:
        if not entry.refs:
            issues.append(make_issue("error", entry.path, "experience entries require at least one ref"))
        if not any(ref.startswith("core/") for ref in entry.refs):
            issues.append(make_issue("error", entry.path, "experience refs must include at least one core entry"))
        if not entry.frontmatter.get("provenance"):
            issues.append(make_issue("error", entry.path, "experience entries require provenance"))
        if entry.frontmatter.get("confidence") not in CONFIDENCE_VALUES:
            issues.append(make_issue("error", entry.path, "experience entries require confidence low|medium|high"))
        evidence = entry.frontmatter.get("evidence")
        if not isinstance(evidence, list) or not any(str(item).strip() for item in evidence):
            issues.append(make_issue("error", entry.path, "experience entries require evidence"))

    for target_id in entry.refs + entry.body_links:
        if target_id not in known_ids and not resolve_entry_path(memory_root, target_id).exists():
            issues.append(make_issue("error", entry.path, f"broken wikilink target: {target_id}"))

    if entry.superseded_by and entry.superseded_by not in known_ids:
        issues.append(make_issue("error", entry.path, f"broken superseded_by target: {entry.superseded_by}"))

    return issues


def collect_duplicate_issues(entries: list[MemoryEntry]) -> list:
    issues = []
    ids: dict[str, list[MemoryEntry]] = defaultdict(list)
    slugs: dict[tuple[str, str, str], list[MemoryEntry]] = defaultdict(list)

    for entry in entries:
        ids[entry.id].append(entry)
        slugs[(entry.layer, entry.note_type, entry.slug)].append(entry)

    for group in ids.values():
        if len(group) > 1:
            for entry in group:
                issues.append(make_issue("error", entry.path, f"duplicate id detected: {entry.id}"))

    for (_, _, slug), group in slugs.items():
        if len(group) > 1:
            for entry in group:
                issues.append(make_issue("warning", entry.path, f"possible duplicate topic slug: {slug}"))

    return issues


def collect_reference_warnings(entries: list[MemoryEntry]) -> list:
    issues = []
    referenced_core = {
        target
        for entry in entries
        if entry.layer == "experience"
        for target in (entry.refs + entry.body_links)
        if target.startswith("core/")
    }

    for entry in entries:
        if entry.layer == "core" and entry.id not in referenced_core:
            issues.append(make_issue("warning", entry.path, f"core entry not referenced by any experience entry: {entry.id}"))

    return issues


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lint a memory tree.")
    parser.add_argument("--memory-root", required=True, help="Path to <project>/memory")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    memory_root = ensure_memory_root(Path(args.memory_root).resolve())
    entries, issues = load_entries(memory_root)
    known_ids = {entry.id for entry in entries if entry.id}

    for entry in entries:
        issues.extend(validate_entry(memory_root, entry, known_ids))

    issues.extend(collect_duplicate_issues(entries))
    issues.extend(collect_reference_warnings(entries))

    issues.sort(key=lambda item: (0 if item.severity == "error" else 1, item.path, item.message))
    errors = [issue for issue in issues if issue.severity == "error"]
    warnings = [issue for issue in issues if issue.severity == "warning"]

    for issue in errors + warnings:
        print(f"{issue.severity.upper()}: {issue.path}: {issue.message}")

    print(f"Summary: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MemoryError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
