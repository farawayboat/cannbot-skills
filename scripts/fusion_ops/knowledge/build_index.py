"""Build knowledge_index.json by scanning all notes in a notes directory.

Usage:
    python scripts/fusion_ops/knowledge/build_index.py \
        --notes-dir docs/knowledge/notes \
        --output docs/knowledge/knowledge_index.json \
        --generate-summaries
"""

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Allow running as script from project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from scripts.fusion_ops.knowledge.frontmatter import parse_note
from scripts.fusion_ops.knowledge.models import (
    KnowledgeIndex,
    NoteEntry,
    Relation,
    VALID_RELATION_TYPES,
    get_note_id,
)


def _generate_summary(body: str) -> str:
    """Extract a short summary from note body.

    Strategy:
    1. First `## ` heading text (without the `## ` prefix).
    2. Fallback: first non-empty line, truncated to 120 chars.
    """
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            return stripped[3:].strip()
    # Fallback: first non-empty line
    for line in body.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:120]
    return ""


def scan_notes(notes_dir: Path) -> list[dict]:
    """Walk notes_dir and parse every .md file.

    Skips files whose name starts with `_`.
    Notes inside a `_pending` subdirectory are marked with is_pending=True.

    Returns a list of dicts with keys:
        path, rel_path, frontmatter, body, is_pending
    """
    results = []
    notes_dir = Path(notes_dir)

    for md_path in sorted(notes_dir.rglob("*.md")):
        # Skip files starting with underscore
        if md_path.name.startswith("_"):
            continue

        rel_path = md_path.relative_to(notes_dir)

        # Check if any part of the path (excluding the file itself) is _pending
        is_pending = "_pending" in rel_path.parts[:-1]

        parsed = parse_note(md_path)
        if parsed is None:
            # No valid frontmatter — skip
            continue

        frontmatter, body = parsed
        results.append(
            {
                "path": md_path,
                "rel_path": rel_path,
                "frontmatter": frontmatter,
                "body": body,
                "is_pending": is_pending,
            }
        )

    return results


def build_index(
    notes_dir: Path,
    generate_summaries: bool = False,
) -> KnowledgeIndex:
    """Build a KnowledgeIndex from all notes in notes_dir.

    Args:
        notes_dir: Root directory containing note .md files.
        generate_summaries: If True, auto-extract summaries for notes that
            have an empty summary field in frontmatter.

    Returns:
        Populated KnowledgeIndex.
    """
    notes_dir = Path(notes_dir)
    index = KnowledgeIndex(
        version=1,
        updated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )

    seen_ids: dict[str, Path] = {}  # note_id → first path that claimed it

    scanned = scan_notes(notes_dir)

    for item in scanned:
        fm = item["frontmatter"]
        path: Path = item["path"]
        rel_path: Path = item["rel_path"]
        body: str = item["body"]

        # Determine note_id
        note_id = get_note_id(fm, path)

        # Handle duplicate IDs by appending parent directory name
        if note_id in seen_ids:
            parent_name = path.parent.name
            note_id = f"{note_id}_{parent_name}"
            # If still a duplicate after disambiguation, keep appending suffix
            if note_id in seen_ids:
                suffix = 2
                base_id = note_id
                while note_id in seen_ids:
                    note_id = f"{base_id}_{suffix}"
                    suffix += 1

        seen_ids[note_id] = path

        # Determine summary
        summary = fm.get("summary", "")
        auto_extracted = fm.get("auto_extracted", False)
        if generate_summaries and not summary:
            summary = _generate_summary(body)
            auto_extracted = bool(summary)

        entry = NoteEntry(
            path=f"notes/{rel_path}",
            type=fm.get("type", ""),
            platform=fm.get("platform", ""),
            tags=fm.get("tags", []),
            related_apis=fm.get("related_apis", []),
            patterns=fm.get("patterns", []),
            summary=summary,
            verified=fm.get("verified", False),
            auto_extracted=auto_extracted,
        )
        index.notes[note_id] = entry

        # Build relations from related_notes field
        for related_id in fm.get("related_notes", []):
            if related_id:
                relation = Relation(
                    from_id=note_id,
                    to_id=related_id,
                    type="relevant_to",
                    reason="frontmatter related_notes",
                )
                index.relations.append(relation)

    return index


def verify_index(index: KnowledgeIndex) -> list[str]:
    """Return a list of warning strings for notes with missing data.

    Checks:
    - Missing summary
    - Missing tags
    - Missing platform
    """
    warnings = []
    for note_id, entry in index.notes.items():
        if not entry.summary:
            warnings.append(f"[{note_id}] missing summary ({entry.path})")
        if not entry.tags:
            warnings.append(f"[{note_id}] missing tags ({entry.path})")
        if not entry.platform:
            warnings.append(f"[{note_id}] missing platform ({entry.path})")
    return warnings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build knowledge_index.json from notes directory."
    )
    parser.add_argument(
        "--notes-dir",
        default="docs/knowledge/notes",
        help="Root directory containing note .md files.",
    )
    parser.add_argument(
        "--output",
        default="docs/knowledge/knowledge_index.json",
        help="Output path for knowledge_index.json.",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="After building, print warnings for incomplete notes.",
    )
    parser.add_argument(
        "--generate-summaries",
        action="store_true",
        help="Auto-extract summaries from body for notes without one.",
    )
    args = parser.parse_args()

    notes_dir = Path(args.notes_dir)
    output_path = Path(args.output)

    if not notes_dir.exists():
        print(f"ERROR: notes directory not found: {notes_dir}", file=sys.stderr)
        sys.exit(1)

    print(f"Scanning notes in: {notes_dir}")
    index = build_index(notes_dir, generate_summaries=args.generate_summaries)

    note_count = len(index.notes)
    relation_count = len(index.relations)
    print(f"Built index: {note_count} notes, {relation_count} relations")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    index.save(output_path)
    print(f"Saved to: {output_path}")

    if args.verify:
        warnings = verify_index(index)
        if warnings:
            print(f"\n{len(warnings)} warnings:")
            for w in warnings:
                print(f"  {w}")
        else:
            print("\nAll notes look complete.")


if __name__ == "__main__":
    main()
