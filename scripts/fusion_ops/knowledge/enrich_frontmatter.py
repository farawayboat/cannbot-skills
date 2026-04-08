"""Enrich notes/ frontmatter with related_apis and note_id fields.

Batch script that:
1. Reads each note's body
2. Extracts API names using regex patterns
3. Generates a note_id for notes that don't have one
4. Writes related_apis and note_id into the frontmatter

Usage:
    python scripts/fusion_ops/knowledge/enrich_frontmatter.py \
        --notes-dir docs/knowledge/notes --dry-run

    python scripts/fusion_ops/knowledge/enrich_frontmatter.py \
        --notes-dir docs/knowledge/notes --apply
"""

import argparse
import re
import sys
from pathlib import Path

# Allow running as script from project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from scripts.fusion_ops.knowledge.frontmatter import parse_note
from scripts.fusion_ops.knowledge.models import get_note_id, generate_note_id

# ---------------------------------------------------------------------------
# API extraction patterns
# ---------------------------------------------------------------------------

API_PATTERNS = [
    re.compile(r"\b(Vec::\w+)"),
    re.compile(r"\b(Pipe::\w+)"),
    re.compile(r"\b(AscendC::\w+)"),
    re.compile(r"\b(DataCopy\w*)"),
    re.compile(r"\b(SetAtomicAdd|SetAtomicType|SetAtomicNone)"),
    re.compile(r"\b(Reduce(?:Sum|Max|Min|Prod)\w*)"),
    re.compile(r"\b(Cast|Muls|Adds|Abs|Exp|Ln|Sqrt|Rsqrt|Relu|Sigmoid|Tanh|Gelu)\b"),
    re.compile(r"\b(SoftMax|LayerNorm|BatchNorm|RmsNorm)\b"),
    re.compile(r"\b(EnQue|DeQue|AllocTensor|FreeTensor)\b"),
    re.compile(r"\b(SetFlag|WaitFlag|PipeBarrier|HardEvent)\b"),
    re.compile(r"\b(GetBlockIdx|GetBlockNum|GetBlockDim)\b"),
]


def extract_apis(text: str) -> list[str]:
    """Extract unique API names from text using API_PATTERNS."""
    found: set[str] = set()
    for pattern in API_PATTERNS:
        for match in pattern.finditer(text):
            found.add(match.group(1))
    return sorted(found)


# ---------------------------------------------------------------------------
# Frontmatter manipulation helpers
# ---------------------------------------------------------------------------


def _format_yaml_list(items: list[str]) -> str:
    """Format a list as a compact YAML inline list: [a, b, c]"""
    if not items:
        return "[]"
    inner = ", ".join(items)
    return f"[{inner}]"


def _frontmatter_has_field(fm_raw: str, field: str) -> bool:
    """Check if a field key appears in the raw frontmatter string."""
    for line in fm_raw.split("\n"):
        if re.match(rf"^{re.escape(field)}\s*:", line):
            return True
    return False


def enrich_note(
    path: Path, dry_run: bool = True
) -> dict:
    """Enrich a single note's frontmatter with related_apis and note_id.

    Returns a dict with keys:
        path, skipped (bool), reason, apis_added, note_id_added
    """
    result = {
        "path": path,
        "skipped": False,
        "reason": "",
        "apis_added": [],
        "note_id_added": "",
    }

    text = path.read_text(encoding="utf-8", errors="replace")

    # Only process files with YAML frontmatter
    if not text.startswith("---"):
        result["skipped"] = True
        result["reason"] = "no YAML frontmatter"
        return result

    parts = text.split("---", 2)
    if len(parts) < 3:
        result["skipped"] = True
        result["reason"] = "malformed frontmatter"
        return result

    fm_raw: str = parts[1]
    body: str = parts[2]

    # Parse frontmatter for get_note_id
    parsed = parse_note(path)
    if parsed is None:
        result["skipped"] = True
        result["reason"] = "parse_note returned None"
        return result

    fm, _ = parsed

    changes: list[str] = []  # lines to append before closing ---

    # --- 1. related_apis ---
    if not _frontmatter_has_field(fm_raw, "related_apis"):
        apis = extract_apis(body)
        result["apis_added"] = apis
        changes.append(f"related_apis: {_format_yaml_list(apis)}")

    # --- 2. note_id ---
    if not _frontmatter_has_field(fm_raw, "note_id"):
        note_id = get_note_id(fm, path)
        result["note_id_added"] = note_id
        changes.append(f"note_id: {note_id}")

    if not changes:
        result["skipped"] = True
        result["reason"] = "already enriched"
        return result

    if not dry_run:
        # Insert new fields at the END of the frontmatter block (before closing ---)
        # fm_raw ends with a newline; we append new fields, then reconstruct.
        new_fm = fm_raw.rstrip("\n")
        for line in changes:
            new_fm += f"\n{line}"
        new_fm += "\n"

        new_text = f"---{new_fm}---{body}"
        path.write_text(new_text, encoding="utf-8")

    return result


def enrich_all(notes_dir: Path, dry_run: bool = True) -> None:
    """Scan all .md files in notes_dir and enrich their frontmatter.

    Files starting with _ are skipped (matches scan_notes() behavior).
    """
    notes_dir = Path(notes_dir)
    if not notes_dir.exists():
        print(f"ERROR: notes directory not found: {notes_dir}", file=sys.stderr)
        sys.exit(1)

    all_files = sorted(notes_dir.rglob("*.md"))
    # Filter out _ prefixed files
    md_files = [f for f in all_files if not f.name.startswith("_")]

    total = len(md_files)
    enriched = 0
    skipped_no_yaml = 0
    skipped_already = 0
    skipped_other = 0
    notes_with_apis = 0
    notes_with_note_id = 0

    for path in md_files:
        r = enrich_note(path, dry_run=dry_run)

        if r["skipped"]:
            if r["reason"] == "no YAML frontmatter":
                skipped_no_yaml += 1
            elif r["reason"] == "already enriched":
                skipped_already += 1
            else:
                skipped_other += 1
                print(f"  WARN [{r['reason']}]: {path.relative_to(notes_dir)}")
        else:
            enriched += 1
            if r["apis_added"]:
                notes_with_apis += 1
            if r["note_id_added"]:
                notes_with_note_id += 1

    mode = "DRY RUN" if dry_run else "APPLIED"
    print(f"\n{'='*60}")
    print(f"Enrich frontmatter — {mode}")
    print(f"{'='*60}")
    print(f"Total .md files scanned:    {total}")
    print(f"  Skipped (no YAML fm):     {skipped_no_yaml}")
    print(f"  Skipped (already done):   {skipped_already}")
    print(f"  Skipped (other error):    {skipped_other}")
    print(f"  Enriched:                 {enriched}")
    print(f"    → related_apis added:   {notes_with_apis}")
    print(f"    → note_id added:        {notes_with_note_id}")
    if dry_run:
        print(f"\nRe-run with --apply to write changes.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Enrich notes/ frontmatter with related_apis and note_id."
    )
    parser.add_argument(
        "--notes-dir",
        default="docs/knowledge/notes",
        help="Root directory containing note .md files.",
    )

    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Preview changes without writing (default).",
    )
    mode_group.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Write changes to disk.",
    )

    args = parser.parse_args()

    dry_run = not args.apply
    enrich_all(Path(args.notes_dir), dry_run=dry_run)


if __name__ == "__main__":
    main()
