"""Make all knowledge notes Obsidian-compatible.

Two transformations:
1. Add `aliases: [note_id]` to frontmatter (right after note_id line) so that
   [[note_id]] wikilinks resolve even when the filename differs.
2. Replace or append a `## Related` section at the end of each note with
   wikilinks built from knowledge_index.json relations.

Usage:
    python scripts/fusion_ops/knowledge/obsidian_compat.py \\
      --notes-dir docs/knowledge/notes \\
      --index-path docs/knowledge/knowledge_index.json \\
      [--dry-run | --apply]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Frontmatter helpers
# ---------------------------------------------------------------------------

_FM_DELIMITER = "---"


def _split_frontmatter(text: str) -> tuple[Optional[str], str]:
    """Return (raw_frontmatter, body) or (None, full_text) if no frontmatter."""
    if not text.startswith(_FM_DELIMITER):
        return None, text
    parts = text.split(_FM_DELIMITER, 2)
    if len(parts) < 3:
        return None, text
    return parts[1], parts[2]


def _add_aliases_to_frontmatter(fm_raw: str, note_id: str) -> tuple[str, bool]:
    """Insert `aliases: [note_id]` after the note_id line.

    Returns (new_fm_raw, changed).
    """
    # Already has aliases — skip
    if re.search(r"^aliases\s*:", fm_raw, re.MULTILINE):
        return fm_raw, False

    if not note_id:
        return fm_raw, False

    alias_line = f"aliases: [{note_id}]"
    lines = fm_raw.split("\n")
    new_lines: list[str] = []
    inserted = False
    for line in lines:
        new_lines.append(line)
        if not inserted and re.match(r"^note_id\s*:", line.strip()):
            new_lines.append(alias_line)
            inserted = True

    if not inserted:
        # note_id not found in frontmatter — append before last empty line
        new_lines.append(alias_line)

    return "\n".join(new_lines), True


# ---------------------------------------------------------------------------
# Related section helpers
# ---------------------------------------------------------------------------

_RELATED_HEADING_RE = re.compile(
    r"^##\s+(Related|相关)\s*$", re.MULTILINE | re.IGNORECASE
)


def _strip_related_section(body: str) -> str:
    """Remove any existing ## Related / ## 相关 section (and everything after)."""
    match = _RELATED_HEADING_RE.search(body)
    if not match:
        return body
    # Remove from the heading to end-of-file
    return body[: match.start()].rstrip()


def _build_related_section(
    note_id: str,
    relations: list[dict],
    fm_related_notes: list[str],
) -> Optional[str]:
    """Build the `## Related` markdown section or return None if no relations."""
    lines: list[str] = []
    seen: set[str] = set()

    # 1. From knowledge_index.json relations
    for rel in relations:
        other_id: Optional[str] = None
        reason: str = rel.get("reason", "")
        if rel.get("from") == note_id:
            other_id = rel.get("to")
        elif rel.get("to") == note_id:
            other_id = rel.get("from")

        if other_id and other_id not in seen:
            seen.add(other_id)
            if reason:
                lines.append(f"- [[{other_id}]] — {reason}")
            else:
                lines.append(f"- [[{other_id}]]")

    # 2. From frontmatter related_notes (if any — currently unused, but future-proof)
    for other_id in fm_related_notes:
        if other_id and other_id not in seen:
            seen.add(other_id)
            lines.append(f"- [[{other_id}]]")

    if not lines:
        return None

    return "## Related\n\n" + "\n".join(lines)


# ---------------------------------------------------------------------------
# Atomic file write
# ---------------------------------------------------------------------------

def _atomic_write(path: Path, content: str) -> None:
    """Write content to path using a temp file + rename for atomicity."""
    dir_ = path.parent
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=dir_, delete=False, suffix=".tmp"
    ) as tmp:
        tmp.write(content)
        tmp_name = tmp.name
    os.replace(tmp_name, path)


# ---------------------------------------------------------------------------
# Per-note processing
# ---------------------------------------------------------------------------

def process_note(
    path: Path,
    relations_by_id: dict[str, list[dict]],
    *,
    dry_run: bool,
) -> dict:
    """Process a single note.

    Returns a status dict with keys: path, aliases_added, related_added,
    related_replaced, skipped.
    """
    text = path.read_text(encoding="utf-8", errors="replace")

    fm_raw, body = _split_frontmatter(text)
    if fm_raw is None:
        return {"path": path, "skipped": True, "reason": "no frontmatter"}

    # Extract note_id from frontmatter
    note_id = ""
    for line in fm_raw.split("\n"):
        m = re.match(r"^note_id\s*:\s*(.*)", line.strip())
        if m:
            note_id = m.group(1).strip()
            break

    if not note_id:
        return {"path": path, "skipped": True, "reason": "no note_id"}

    # Extract related_notes from frontmatter (inline array)
    fm_related_notes: list[str] = []
    for line in fm_raw.split("\n"):
        m = re.match(r"^related_notes\s*:\s*(.*)", line.strip())
        if m:
            raw = m.group(1).strip()
            if raw.startswith("[") and raw.endswith("]"):
                inner = raw[1:-1].strip()
                if inner:
                    fm_related_notes = [
                        item.strip().strip("'\"") for item in inner.split(",")
                    ]
            break

    # --- Step 1: aliases ---
    new_fm_raw, aliases_added = _add_aliases_to_frontmatter(fm_raw, note_id)

    # --- Step 2: Related section ---
    relations = relations_by_id.get(note_id, [])
    existing_related = bool(_RELATED_HEADING_RE.search(body))

    new_body = _strip_related_section(body)
    related_section = _build_related_section(note_id, relations, fm_related_notes)

    related_added = False
    related_replaced = False

    if related_section:
        if existing_related:
            related_replaced = True
        else:
            related_added = True
        new_body = new_body.rstrip() + "\n\n" + related_section + "\n"
    else:
        # No relations — keep body as-is (but still strip old section if it existed)
        if existing_related:
            related_replaced = True  # replaced with nothing
        new_body = new_body.rstrip() + "\n"

    # --- Assemble new content ---
    new_content = f"---{new_fm_raw}---{new_body}"

    changed = aliases_added or (new_content != text)

    if not dry_run and changed:
        _atomic_write(path, new_content)

    return {
        "path": path,
        "note_id": note_id,
        "skipped": False,
        "aliases_added": aliases_added,
        "related_added": related_added,
        "related_replaced": related_replaced,
        "changed": changed,
    }


# ---------------------------------------------------------------------------
# Index loading
# ---------------------------------------------------------------------------

def load_relations_by_id(index_path: Path) -> dict[str, list[dict]]:
    """Return a dict mapping each note_id to its list of relations (both directions)."""
    with index_path.open(encoding="utf-8") as f:
        idx = json.load(f)

    by_id: dict[str, list[dict]] = {}
    for rel in idx.get("relations", []):
        from_id = rel.get("from", "")
        to_id = rel.get("to", "")
        if from_id:
            by_id.setdefault(from_id, []).append(rel)
        if to_id and to_id != from_id:
            by_id.setdefault(to_id, []).append(rel)
    return by_id


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Add Obsidian compatibility (aliases + wikilink relations) to knowledge notes."
    )
    parser.add_argument(
        "--notes-dir",
        required=True,
        help="Path to the notes directory (e.g. docs/knowledge/notes)",
    )
    parser.add_argument(
        "--index-path",
        required=True,
        help="Path to knowledge_index.json",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Show what would be changed without writing files (default)",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Actually write changed files",
    )
    args = parser.parse_args()

    dry_run = not args.apply

    notes_dir = Path(args.notes_dir)
    index_path = Path(args.index_path)

    if not notes_dir.is_dir():
        print(f"ERROR: notes-dir does not exist: {notes_dir}", file=sys.stderr)
        return 1
    if not index_path.is_file():
        print(f"ERROR: index-path does not exist: {index_path}", file=sys.stderr)
        return 1

    print(f"Mode: {'DRY RUN (no files written)' if dry_run else 'APPLY'}")
    print(f"Notes dir: {notes_dir}")
    print(f"Index: {index_path}")
    print()

    relations_by_id = load_relations_by_id(index_path)
    print(
        f"Loaded {sum(len(v) for v in relations_by_id.values())} relation-edges "
        f"for {len(relations_by_id)} note_ids"
    )

    all_notes = sorted(notes_dir.rglob("*.md"))
    print(f"Found {len(all_notes)} .md files")
    print()

    stats = {
        "total": 0,
        "skipped": 0,
        "aliases_added": 0,
        "related_added": 0,
        "related_replaced": 0,
        "changed": 0,
        "unchanged": 0,
    }

    for path in all_notes:
        result = process_note(path, relations_by_id, dry_run=dry_run)
        stats["total"] += 1

        if result.get("skipped"):
            stats["skipped"] += 1
            continue

        if result.get("aliases_added"):
            stats["aliases_added"] += 1
        if result.get("related_added"):
            stats["related_added"] += 1
        if result.get("related_replaced"):
            stats["related_replaced"] += 1
        if result.get("changed"):
            stats["changed"] += 1
        else:
            stats["unchanged"] += 1

    print("=== Summary ===")
    print(f"  Total .md files scanned : {stats['total']}")
    print(f"  Skipped (no frontmatter / no note_id): {stats['skipped']}")
    print(f"  Aliases added           : {stats['aliases_added']}")
    print(f"  ## Related added (new)  : {stats['related_added']}")
    print(f"  ## Related replaced     : {stats['related_replaced']}")
    print(f"  Files changed           : {stats['changed']}")
    print(f"  Files unchanged         : {stats['unchanged']}")
    if dry_run:
        print()
        print("Run with --apply to write changes.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
