#!/usr/bin/env python3
"""
split_to_atomic.py — One-time migration script.

Splits docs/knowledge/verified/ files into atomic notes in docs/knowledge/notes/.

Sources handled:
  - api_whitelist_950_regbase.md  → notes/api/950-regbase/{ApiName}.md
  - api_whitelist_910b_membase.md → notes/api/910b-membase/{ApiName}.md
  - pitfalls.md                   → notes/pitfalls/{platform}/{PNNN-slug}.md
  - hardware_spec.md              → notes/hardware/{platform}/{slug}.md

After splitting, generates notes/MOC.md as a map-of-content index.
"""

import argparse
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

class NoteSpec(NamedTuple):
    rel_path: str       # relative path under notes_dir
    content: str        # full file content to write


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def slugify(text: str, max_len: int = 80) -> str:
    """Convert text to a filesystem-safe slug."""
    # Normalize: lowercase, replace non-alphanumeric/non-CJK with dash
    slug = text.lower().strip()
    # Replace whitespace and special chars with dash
    slug = re.sub(r'[\s/\\:*?"<>|]+', '-', slug)
    # Remove characters that are problematic on filesystems
    slug = re.sub(r'[^\w\-\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]', '', slug)
    # Collapse consecutive dashes
    slug = re.sub(r'-{2,}', '-', slug)
    slug = slug.strip('-')
    return slug[:max_len]


def map_platform_from_field(platform_field: str) -> str:
    """Map the **平台** field value to a platform slug."""
    p = platform_field
    if '通用' in p or ('950' in p and '910b' in p):
        return 'common'
    if '910b' in p or 'membase' in p:
        return '910b-membase'
    if '950' in p or 'regbase' in p:
        return '950-regbase'
    return 'common'


# ---------------------------------------------------------------------------
# Parser: API Whitelist
# ---------------------------------------------------------------------------

def parse_api_whitelist(source_path: Path, platform: str) -> list[NoteSpec]:
    """Parse an api_whitelist_*.md file and return NoteSpec list."""
    text = source_path.read_text(encoding='utf-8')
    notes: list[NoteSpec] = []

    # Split on '### ApiName' entries
    # Pattern: ### followed by the API name (no sub-headings under it)
    entries = re.split(r'^### ', text, flags=re.MULTILINE)

    for entry in entries[1:]:  # skip preamble
        lines = entry.split('\n')
        api_name = lines[0].strip()
        if not api_name:
            continue

        # Collect body lines (the bullet points)
        body_lines = lines[1:]
        # Strip trailing blank lines
        while body_lines and not body_lines[-1].strip():
            body_lines.pop()
        body = '\n'.join(body_lines).strip()

        # Extract SDK source and verified date from body
        sdk_source = ''
        verified_date = ''

        sdk_match = re.search(r'\*\*SDK 来源\*\*:\s*`([^`]+)`', body)
        if sdk_match:
            sdk_source = sdk_match.group(1)

        date_match = re.search(r'confirmed\s+\((\d{4}-\d{2}-\d{2})\)', body)
        if date_match:
            verified_date = date_match.group(1)

        frontmatter = (
            f"---\n"
            f"type: api\n"
            f"platform: {platform}\n"
            f"verified: true\n"
            f"sdk_source: \"{sdk_source}\"\n"
            f"verified_date: \"{verified_date}\"\n"
            f"tags: [api, verified]\n"
            f"---\n"
        )

        content = f"{frontmatter}\n# {api_name}\n\n{body}\n"
        rel_path = f"api/{platform}/{api_name}.md"
        notes.append(NoteSpec(rel_path=rel_path, content=content))

    return notes


# ---------------------------------------------------------------------------
# Parser: Pitfalls
# ---------------------------------------------------------------------------

def parse_pitfalls(source_path: Path) -> list[NoteSpec]:
    """Parse pitfalls.md and return NoteSpec list."""
    text = source_path.read_text(encoding='utf-8')
    notes: list[NoteSpec] = []

    # Split entries by the horizontal rule separator '---'
    # Each entry starts with '## PNNN: title'
    # We split on lines that are exactly '---'
    raw_sections = re.split(r'\n---\n', text)

    for section in raw_sections:
        section = section.strip()
        if not section:
            continue

        # Match header like '## P001: title'
        header_match = re.match(r'^## (P\d+):\s*(.+?)$', section, re.MULTILINE)
        if not header_match:
            continue

        pnum = header_match.group(1)      # e.g. P001
        title = header_match.group(2).strip()

        # Extract platform
        platform_match = re.search(r'\*\*平台\*\*:\s*(.+?)$', section, re.MULTILINE)
        platform_field = platform_match.group(1).strip() if platform_match else ''
        platform = map_platform_from_field(platform_field)

        # Build body: everything after the header line
        header_end = header_match.end()
        body = section[header_end:].strip()

        # Build slug: PNNN + first few words of title
        slug_title = slugify(title)
        slug = f"{pnum.lower()}-{slug_title}"[:80]

        frontmatter = (
            f"---\n"
            f"type: pitfall\n"
            f"platform: {platform}\n"
            f"verified: true\n"
            f"tags: [pitfall, verified]\n"
            f"---\n"
        )

        content = f"{frontmatter}\n# {pnum}: {title}\n\n{body}\n"
        rel_path = f"pitfalls/{platform}/{slug}.md"
        notes.append(NoteSpec(rel_path=rel_path, content=content))

    return notes


# ---------------------------------------------------------------------------
# Parser: Hardware Spec
# ---------------------------------------------------------------------------

def parse_hardware_spec(source_path: Path) -> list[NoteSpec]:
    """Parse hardware_spec.md and return NoteSpec list."""
    text = source_path.read_text(encoding='utf-8')
    notes: list[NoteSpec] = []

    # Split into ## sections
    # Each ## section may contain ### sub-sections
    h2_sections = re.split(r'\n(?=## )', text)

    for h2_block in h2_sections:
        h2_block = h2_block.strip()
        if not h2_block:
            continue

        h2_match = re.match(r'^## (.+?)$', h2_block, re.MULTILINE)
        if not h2_match:
            continue

        h2_title = h2_match.group(1).strip()

        # Determine platform from ## heading
        if '950' in h2_title:
            platform = '950'
            platform_dir = '950'
        elif '910b' in h2_title:
            platform = '910b'
            platform_dir = '910b'
        else:
            platform = 'common'
            platform_dir = 'common'

        # Everything after the ## heading line
        h2_body_start = h2_match.end()
        h2_body = h2_block[h2_body_start:]

        # Split into ### sub-sections
        h3_parts = re.split(r'\n(?=### )', h2_body)

        # Check if there's content before the first ### (direct content under ##)
        pre_h3 = h3_parts[0].strip() if h3_parts else ''
        has_h3 = len(h3_parts) > 1 or (h3_parts and h3_parts[0].strip().startswith('###'))

        if not has_h3 and pre_h3:
            # Content directly under ## with no ### subsections
            slug = slugify(h2_title)
            frontmatter = (
                f"---\n"
                f"type: hardware\n"
                f"platform: \"{platform}\"\n"
                f"verified: true\n"
                f"source: \"SDK / CANN docs\"\n"
                f"tags: [hardware, verified]\n"
                f"---\n"
            )
            content = f"{frontmatter}\n# {h2_title}\n\n{pre_h3}\n"
            rel_path = f"hardware/{platform_dir}/{slug}.md"
            notes.append(NoteSpec(rel_path=rel_path, content=content))
        else:
            for part in h3_parts:
                part = part.strip()
                if not part:
                    continue

                h3_match = re.match(r'^### (.+?)$', part, re.MULTILINE)
                if not h3_match:
                    # Pre-h3 content under the h2 — skip if empty
                    if part.strip():
                        # Create a note for pre-h3 content under ##
                        slug = slugify(h2_title + '-overview')
                        frontmatter = (
                            f"---\n"
                            f"type: hardware\n"
                            f"platform: \"{platform}\"\n"
                            f"verified: true\n"
                            f"source: \"SDK / CANN docs\"\n"
                            f"tags: [hardware, verified]\n"
                            f"---\n"
                        )
                        content = f"{frontmatter}\n# {h2_title} — Overview\n\n{part}\n"
                        rel_path = f"hardware/{platform_dir}/{slug}.md"
                        notes.append(NoteSpec(rel_path=rel_path, content=content))
                    continue

                h3_title = h3_match.group(1).strip()
                h3_body_start = h3_match.end()
                h3_body = part[h3_body_start:].strip()

                slug = slugify(h3_title)
                # Prefix with platform abbreviation to avoid collisions
                platform_prefix = h2_title.lower().replace(' ', '-')
                full_slug = slugify(f"{platform_prefix}-{h3_title}")

                frontmatter = (
                    f"---\n"
                    f"type: hardware\n"
                    f"platform: \"{platform}\"\n"
                    f"verified: true\n"
                    f"source: \"SDK / CANN docs\"\n"
                    f"tags: [hardware, verified]\n"
                    f"---\n"
                )
                content = f"{frontmatter}\n# {h3_title}\n\n{h3_body}\n"
                rel_path = f"hardware/{platform_dir}/{full_slug}.md"
                notes.append(NoteSpec(rel_path=rel_path, content=content))

    return notes


# ---------------------------------------------------------------------------
# MOC generation
# ---------------------------------------------------------------------------

def generate_moc(all_notes: list[NoteSpec]) -> str:
    """Generate MOC.md content with wikilinks grouped by type and platform."""
    # Group by type then platform
    groups: dict[str, dict[str, list[str]]] = {}

    for note in all_notes:
        parts = note.rel_path.split('/')
        note_type = parts[0] if parts else 'misc'
        platform = parts[1] if len(parts) > 1 else 'unknown'
        # Wikilink: [[rel_path_without_extension]]
        link_target = note.rel_path.removesuffix('.md')
        groups.setdefault(note_type, {}).setdefault(platform, []).append(link_target)

    lines = [
        "# Map of Content (MOC)",
        "",
        "> Auto-generated by split_to_atomic.py — do not edit manually.",
        "",
    ]

    type_order = ['api', 'pitfalls', 'hardware']
    all_types = type_order + sorted(t for t in groups if t not in type_order)

    for note_type in all_types:
        if note_type not in groups:
            continue
        lines.append(f"## {note_type.capitalize()}")
        lines.append("")
        for platform in sorted(groups[note_type].keys()):
            lines.append(f"### {platform}")
            lines.append("")
            for link_target in sorted(groups[note_type][platform]):
                lines.append(f"- [[{link_target}]]")
            lines.append("")

    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(verified_dir: Path, notes_dir: Path, dry_run: bool) -> int:
    """Run the migration. Returns 0 on success, 1 on error."""
    if not verified_dir.is_dir():
        print(f"ERROR: verified_dir not found: {verified_dir}", file=sys.stderr)
        return 1

    all_notes: list[NoteSpec] = []
    errors: list[str] = []

    # --- API whitelists ---
    api_sources = [
        ('api_whitelist_950_regbase.md', '950-regbase'),
        ('api_whitelist_910b_membase.md', '910b-membase'),
    ]
    for filename, platform in api_sources:
        src = verified_dir / filename
        if not src.exists():
            print(f"WARNING: {src} not found, skipping.", file=sys.stderr)
            continue
        try:
            notes = parse_api_whitelist(src, platform)
            all_notes.extend(notes)
            print(f"  [api/{platform}] parsed {len(notes)} entries from {filename}")
        except Exception as exc:
            errors.append(f"api/{platform}: {exc}")

    # --- Pitfalls ---
    pitfalls_src = verified_dir / 'pitfalls.md'
    if pitfalls_src.exists():
        try:
            notes = parse_pitfalls(pitfalls_src)
            all_notes.extend(notes)
            print(f"  [pitfalls] parsed {len(notes)} entries")
        except Exception as exc:
            errors.append(f"pitfalls: {exc}")
    else:
        print(f"WARNING: {pitfalls_src} not found, skipping.", file=sys.stderr)

    # --- Hardware spec ---
    hw_src = verified_dir / 'hardware_spec.md'
    if hw_src.exists():
        try:
            notes = parse_hardware_spec(hw_src)
            all_notes.extend(notes)
            print(f"  [hardware] parsed {len(notes)} entries")
        except Exception as exc:
            errors.append(f"hardware: {exc}")
    else:
        print(f"WARNING: {hw_src} not found, skipping.", file=sys.stderr)

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    # Summary
    print(f"\nTotal notes to create: {len(all_notes)}")

    if dry_run:
        print("\n[dry-run] No files written.")
        # Print breakdown by type
        by_type: dict[str, int] = {}
        for note in all_notes:
            t = note.rel_path.split('/')[0]
            by_type[t] = by_type.get(t, 0) + 1
        for t, count in sorted(by_type.items()):
            print(f"  {t}: {count}")
        return 0

    # Write notes
    written = 0
    skipped = 0
    for note in all_notes:
        dest = notes_dir / note.rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(note.content, encoding='utf-8')
        written += 1

    print(f"Written: {written}, Skipped (overwrite): {skipped}")

    # Write MOC
    moc_content = generate_moc(all_notes)
    moc_path = notes_dir / 'MOC.md'
    moc_path.parent.mkdir(parents=True, exist_ok=True)
    moc_path.write_text(moc_content, encoding='utf-8')
    print(f"Written: {moc_path}")

    return 0


def main() -> None:
    # Detect project root (2 levels up from this script: scripts/fusion_ops/ → scripts/ → root)
    script_dir = Path(__file__).resolve().parent
    project_root = script_dir.parent.parent

    default_verified = project_root / 'docs' / 'knowledge' / 'verified'
    default_notes = project_root / 'docs' / 'knowledge' / 'notes'

    parser = argparse.ArgumentParser(
        description='Split docs/knowledge/verified/ files into atomic notes.',
    )
    parser.add_argument(
        '--verified-dir',
        type=Path,
        default=default_verified,
        help=f'Source verified/ directory (default: {default_verified})',
    )
    parser.add_argument(
        '--notes-dir',
        type=Path,
        default=default_notes,
        help=f'Destination notes/ directory (default: {default_notes})',
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Show counts without writing any files',
    )
    args = parser.parse_args()

    sys.exit(run(
        verified_dir=args.verified_dir,
        notes_dir=args.notes_dir,
        dry_run=args.dry_run,
    ))


if __name__ == '__main__':
    main()
