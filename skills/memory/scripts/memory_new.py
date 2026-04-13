#!/usr/bin/env python3
"""Create a new memory entry from the fixed Phase 1 templates."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from _memory_common import (
    CONFIDENCE_VALUES,
    MemoryError,
    ensure_memory_root,
    get_type_dir,
    load_template,
    normalize_csv,
    normalize_wikilink_target,
    now_timestamp,
    render_frontmatter,
    render_template,
    resolve_entry_path,
    slugify,
    today_iso,
    validate_existing_tree,
    wikilink,
    write_catalog,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a new memory entry.")
    parser.add_argument("--memory-root", required=True, help="Path to <project>/memory")
    parser.add_argument("--layer", required=True, choices=("core", "experience"))
    parser.add_argument("--type", required=True, help="Entry type for the selected layer")
    parser.add_argument("--title", required=True, help="Human-readable entry title")
    parser.add_argument("--tags", default="", help="Comma-separated tags")
    parser.add_argument("--source", default="", help="Required for core entries")
    parser.add_argument("--refs", default="", help="Comma-separated refs for experience entries")
    parser.add_argument("--provenance-by", default="", help="Who created the note: agent or human")
    parser.add_argument("--agent-name", default="", help="Agent name when provenance-by=agent")
    parser.add_argument("--session", default="", help="Session identifier for provenance")
    parser.add_argument("--confidence", default="", help="Experience confidence: low|medium|high")
    parser.add_argument("--evidence", default="", help="Comma-separated evidence paths")
    return parser.parse_args()


def build_provenance(args: argparse.Namespace) -> dict[str, str] | None:
    if not args.provenance_by:
        return None
    provenance = {"by": args.provenance_by}
    if args.agent_name:
        provenance["agent_name"] = args.agent_name
    if args.session:
        provenance["session"] = args.session
    return provenance


def validate_experience_refs(memory_root: Path, raw_refs: list[str]) -> list[str]:
    refs = [normalize_wikilink_target(value) for value in raw_refs]
    refs = [value for value in refs if value]
    if not refs:
        raise MemoryError("experience entries require at least one ref")
    if not any(value.startswith("core/") for value in refs):
        raise MemoryError("experience entries require at least one core ref")
    for value in refs:
        if value.startswith("core/") and not resolve_entry_path(memory_root, value).exists():
            raise MemoryError(f"core ref does not exist: {value}")
    return refs


def build_frontmatter(args: argparse.Namespace, target_id: str, refs: list[str]) -> dict[str, object]:
    timestamp = now_timestamp()
    tags = normalize_csv(args.tags)
    provenance = build_provenance(args)
    frontmatter: dict[str, object] = {
        "id": target_id,
        "layer": args.layer,
        "type": args.type,
        "title": args.title,
    }
    if tags:
        frontmatter["tags"] = tags

    if args.layer == "core":
        if not args.source.strip():
            raise MemoryError("core entries require --source")
        if provenance and provenance.get("by") == "agent":
            if "agent_name" not in provenance or "session" not in provenance:
                raise MemoryError("agent-created core entries require --agent-name and --session")
            frontmatter["source"] = args.source.strip()
            frontmatter["created"] = timestamp
            frontmatter["updated"] = timestamp
            frontmatter["verified"] = False
            frontmatter["status"] = "draft"
            frontmatter["provenance"] = provenance
        else:
            frontmatter["source"] = args.source.strip()
            frontmatter["created"] = timestamp
            frontmatter["updated"] = timestamp
            frontmatter["verified"] = True
            frontmatter["status"] = "active"
    else:
        if not provenance or "session" not in provenance:
            raise MemoryError("experience entries require --provenance-by and --session")
        if provenance.get("by") == "agent" and "agent_name" not in provenance:
            raise MemoryError("agent-created experience entries require --agent-name")
        if args.confidence not in CONFIDENCE_VALUES:
            raise MemoryError("experience entries require --confidence low|medium|high")
        evidence = normalize_csv(args.evidence)
        if not evidence:
            raise MemoryError("experience entries require --evidence")
        frontmatter["created"] = timestamp
        frontmatter["updated"] = timestamp
        frontmatter["verified"] = False
        frontmatter["status"] = "active"
        frontmatter["refs"] = [wikilink(value) for value in refs]
        frontmatter["provenance"] = provenance
        frontmatter["confidence"] = args.confidence
        frontmatter["evidence"] = evidence

    return frontmatter


def compute_target_path(memory_root: Path, layer: str, note_type: str, title: str) -> Path:
    base_dir = memory_root / get_type_dir(layer, note_type)
    base_dir.mkdir(parents=True, exist_ok=True)
    slug = slugify(title)
    filename = f"{slug}.md"
    if layer == "experience":
        filename = f"{today_iso()}-{slug}.md"
    target_path = base_dir / filename
    if target_path.exists():
        raise MemoryError(f"target entry already exists: {target_path}")
    return target_path


def main() -> int:
    args = parse_args()
    memory_root = ensure_memory_root(Path(args.memory_root).resolve())
    validate_existing_tree(memory_root)
    skill_root = Path(__file__).resolve().parents[1]

    refs: list[str] = []
    if args.layer == "experience":
        refs = validate_experience_refs(memory_root, normalize_csv(args.refs))

    target_path = compute_target_path(memory_root, args.layer, args.type, args.title)
    target_id = target_path.relative_to(memory_root).with_suffix("").as_posix()
    frontmatter = build_frontmatter(args, target_id, refs)
    body = render_template(
        load_template(skill_root, args.layer, args.type),
        {
            "title": args.title,
            "source": args.source.strip() or "Add the primary source here",
            "refs": ", ".join(wikilink(value) for value in refs) or "Add [[core/...]] links here",
            "evidence": args.evidence.strip() or "Add concrete logs or paths here",
        },
    )

    target_path.write_text(render_frontmatter(frontmatter) + body, encoding="utf-8")
    write_catalog(memory_root)
    print(target_path)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MemoryError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
