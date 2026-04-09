"""Assemble notes into human-readable aggregated files (replaces compiled/ for manual reading).

Usage:
  python scripts/fusion_ops/knowledge/assemble.py --type pitfall --platform 950-regbase
  python scripts/fusion_ops/knowledge/assemble.py --type knowledge_card --platform 910b-membase --pattern reduction

Output goes to .cache/assembled_{type}_{platform}.md (gitignored).
"""

import argparse
import sys
from pathlib import Path

from scripts.fusion_ops.knowledge.models import KnowledgeIndex


def assemble(index, notes_base, note_type, platform, pattern=None):
    parts = []
    for nid, entry in sorted(index.notes.items()):
        if entry.type != note_type:
            continue
        if entry.platform not in (platform, "common"):
            continue
        if pattern and pattern not in entry.patterns:
            continue
        if "/_pending/" in entry.path:
            continue
        note_path = notes_base / entry.path
        if not note_path.exists():
            continue
        body = note_path.read_text(encoding="utf-8", errors="replace")
        if body.startswith("---"):
            split = body.split("---", 2)
            if len(split) >= 3:
                body = split[2].strip()
        parts.append(f"<!-- {nid}: {entry.path} -->\n{body}")

    header = f"<!-- Assembled: type={note_type} platform={platform}"
    if pattern:
        header += f" pattern={pattern}"
    header += " -->\n"
    return header + "\n\n---\n\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description="Assemble notes for human reading")
    parser.add_argument("--type", required=True)
    parser.add_argument("--platform", required=True)
    parser.add_argument("--pattern", default=None)
    parser.add_argument("--index-path", default="docs/knowledge/knowledge_index.json")
    parser.add_argument("--notes-base", default="docs/knowledge")
    parser.add_argument("--output-dir", default=".cache")
    args = parser.parse_args()

    index_path = Path(args.index_path)
    if not index_path.exists():
        print(f"Error: index not found at {index_path}", file=sys.stderr)
        sys.exit(1)

    index = KnowledgeIndex.load(index_path)
    content = assemble(index, Path(args.notes_base), args.type, args.platform, args.pattern)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    suffix = f"_{args.pattern}" if args.pattern else ""
    filename = f"assembled_{args.type}_{args.platform.replace('-', '_')}{suffix}.md"
    output_path = output_dir / filename
    output_path.write_text(content)
    print(f"Assembled → {output_path}")


if __name__ == "__main__":
    main()
