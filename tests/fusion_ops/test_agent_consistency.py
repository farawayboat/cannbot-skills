#!/usr/bin/env python3
"""Consistency checks for shared sections across agent prompt files.

Agent prompts in agents/ascendc-fusion-ops/ascendc-fusion-ops-*.md share identical sections
S2 (行为准则) and S3 (通用纪律). S4 has a shared base part (before
"### 本 Agent 补充"). This test ensures those shared sections stay in sync.
"""

import argparse
import re
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

AGENTS_DIR = PROJECT_ROOT / "agents" / "ascendc-fusion-ops"

# Sections that must be fully identical across all agent files.
FULL_SECTIONS = ["S2", "S3"]
# Sections where only the base part (before "### 本 Agent 补充") must match.
BASE_SECTIONS = ["S4"]
ALL_CHECKED_SECTIONS = FULL_SECTIONS + BASE_SECTIONS


def _get_agent_files() -> list[Path]:
    """Return sorted list of ascendc-fusion-ops-*.md agent prompt files."""
    if not AGENTS_DIR.is_dir():
        return []
    return sorted(AGENTS_DIR.glob("ascendc-fusion-ops-*.md"))


def _extract_section(text: str, section_id: str) -> str | None:
    """Extract a section from an agent prompt file.

    For FULL_SECTIONS, returns everything from ``## S<n>.`` up to the next
    ``## S`` header.  For BASE_SECTIONS, returns from ``## S<n>.`` up to
    ``### 本 Agent 补充`` or the next ``## S`` header, whichever comes first.
    """
    # Match the opening header: "## S2." or "## S2. 行为准则" etc.
    pattern = rf"^(## {re.escape(section_id)}\..*)$"
    match = re.search(pattern, text, re.MULTILINE)
    if match is None:
        return None

    start = match.start()

    # Find the end boundary.
    rest = text[match.end():]

    if section_id in BASE_SECTIONS:
        # Stop at "### 本 Agent 补充" or next "## S" header.
        end_match = re.search(
            r"^(### 本 Agent 补充|## S\d)", rest, re.MULTILINE
        )
    else:
        # Stop at next "## S" header.
        end_match = re.search(r"^## S\d", rest, re.MULTILINE)

    if end_match is not None:
        end = match.end() + end_match.start()
    else:
        end = len(text)

    return text[start:end].rstrip()


def _collect_sections(
    files: list[Path], section_id: str
) -> dict[str, str | None]:
    """Return {filename: section_content} for the given section."""
    result = {}
    for f in files:
        content = f.read_text(encoding="utf-8")
        result[f.name] = _extract_section(content, section_id)
    return result


# ---------------------------------------------------------------------------
# Pytest tests
# ---------------------------------------------------------------------------

_agent_files = _get_agent_files()


@pytest.mark.parametrize("section_id", ALL_CHECKED_SECTIONS)
def test_shared_section_consistent(section_id: str):
    """Shared section must be identical across all agent prompt files."""
    if len(_agent_files) < 2:
        pytest.skip(
            f"Need >= 2 ascendc-fusion-ops-*.md files, found {len(_agent_files)}"
        )

    sections = _collect_sections(_agent_files, section_id)

    # Check all files contain the section.
    missing = [name for name, body in sections.items() if body is None]
    assert not missing, (
        f"Section {section_id} missing from: {', '.join(missing)}"
    )

    # Check all contents are identical.
    reference_name = _agent_files[0].name
    reference_body = sections[reference_name]
    mismatched = [
        name
        for name, body in sections.items()
        if body != reference_body
    ]
    assert not mismatched, (
        f"Section {section_id} differs in {', '.join(mismatched)} "
        f"vs reference {reference_name}"
    )


# ---------------------------------------------------------------------------
# --fix mode: sync shared sections from first file (alphabetically)
# ---------------------------------------------------------------------------

def _fix_sections(dry_run: bool = False) -> int:
    """Sync shared sections from the first agent file to all others.

    Returns the number of files modified.
    """
    files = _get_agent_files()
    if len(files) < 2:
        print(f"Need >= 2 agent files, found {len(files)}. Nothing to fix.")
        return 0

    source = files[0]
    source_text = source.read_text(encoding="utf-8")
    modified_count = 0

    for section_id in ALL_CHECKED_SECTIONS:
        source_section = _extract_section(source_text, section_id)
        if source_section is None:
            print(f"WARNING: Section {section_id} not found in {source.name}")
            continue

        for target in files[1:]:
            target_text = target.read_text(encoding="utf-8")
            target_section = _extract_section(target_text, section_id)

            if target_section is None:
                print(
                    f"WARNING: Section {section_id} not found in "
                    f"{target.name}, skipping"
                )
                continue

            if target_section == source_section:
                continue

            if dry_run:
                print(
                    f"Would fix: {target.name} section {section_id} "
                    f"(from {source.name})"
                )
            else:
                new_text = target_text.replace(target_section, source_section)
                target.write_text(new_text, encoding="utf-8")
                print(
                    f"Fixed: {target.name} section {section_id} "
                    f"(synced from {source.name})"
                )
            modified_count += 1

    if modified_count == 0:
        print("All shared sections are already consistent.")
    return modified_count


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Check / fix shared sections in agent prompts."
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Sync shared sections from first file (alphabetically) to others.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what --fix would change without writing.",
    )
    args = parser.parse_args()

    if args.fix or args.dry_run:
        changed = _fix_sections(dry_run=args.dry_run)
        sys.exit(0 if changed == 0 else 1)
    else:
        sys.exit(pytest.main([__file__, "-v"]))
