#!/usr/bin/env python3
"""Scan and import legacy notes into the memory skill structure."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from _memory_common import (
    MemoryError,
    get_type_dir,
    now_timestamp,
    normalize_csv,
    normalize_wikilink_target,
    parse_frontmatter_text,
    render_frontmatter,
    resolve_memory_root,
    resolve_project_path,
    slugify,
    unique,
    wikilink,
)


DEFERRED_CATEGORIES = ("knowledge_cards", "operator_cards", "process", "guides")
CATEGORY_TARGETS: dict[str, tuple[str, str]] = {
    "api": ("core", "api"),
    "api_reference": ("core", "api"),
    "hardware": ("core", "hardware"),
    "conventions": ("core", "convention"),
    "pitfalls": ("experience", "pitfall"),
}
CORE_IMPORT_ORDER = ("api", "api_reference", "hardware", "conventions")
COMMENT_BLOCK_RE = re.compile(r"^\s*<!--(?P<block>.*?)-->\s*", re.DOTALL)
COMMENT_FIELD_RE = re.compile(r"@(?P<key>[A-Za-z0-9_]+)\s*:\s*(?P<value>.+)")
IDENTIFIER_RE = re.compile(r"`([^`]+)`|([A-Za-z_][A-Za-z0-9_:]+)")
WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
SOURCE_PATTERNS = (
    re.compile(r"\*\*SDK 来源\*\*\s*[:：]\s*`?([^`\n]+)`?"),
    re.compile(r"-\s*\*\*SDK 来源\*\*\s*[:：]\s*`?([^`\n]+)`?"),
    re.compile(r"\*\*来源\*\*\s*[:：]\s*`?([^`\n]+)`?"),
    re.compile(r"-\s*\*\*来源\*\*\s*[:：]\s*`?([^`\n]+)`?"),
)


@dataclass(frozen=True)
class LegacyNote:
    path: Path
    relative_path: str
    category: str
    platform: str
    title: str
    body: str
    metadata: dict[str, Any]
    tags: list[str]
    related_apis: list[str]
    note_id: str
    aliases: list[str]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scan or apply a legacy memory import.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser("scan", help="Scan legacy notes and emit import artifacts.")
    scan_parser.add_argument("--project-root", required=True)
    scan_parser.add_argument("--legacy-notes-root", required=True)
    scan_parser.add_argument("--import-output-root", required=True)
    scan_parser.add_argument("--include-categories", required=True)

    apply_parser = subparsers.add_parser("apply", help="Apply a previously generated import manifest.")
    apply_parser.add_argument("--project-root", required=True)
    apply_parser.add_argument("--import-output-root", required=True)

    return parser.parse_args()


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def iter_category_files(legacy_root: Path, category: str) -> list[Path]:
    category_root = legacy_root / category
    if not category_root.exists():
        return []
    return sorted(path for path in category_root.rglob("*.md") if path.is_file())


def parse_html_comment_metadata(text: str) -> tuple[dict[str, Any], str]:
    match = COMMENT_BLOCK_RE.match(text)
    if not match:
        return {}, text

    metadata: dict[str, Any] = {}
    for raw_line in match.group("block").splitlines():
        line = raw_line.strip().lstrip("*").strip()
        if not line:
            continue
        field_match = COMMENT_FIELD_RE.search(line)
        if not field_match:
            continue
        metadata[field_match.group("key")] = field_match.group("value").strip()

    return metadata, text[match.end() :].lstrip()


def parse_legacy_document(text: str) -> tuple[dict[str, Any], str]:
    if text.startswith("---"):
        return parse_frontmatter_text(text)
    metadata, body = parse_html_comment_metadata(text)
    return metadata, body


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return []


def normalize_lookup_key(value: str) -> str:
    text = normalize_wikilink_target(str(value).strip())
    text = text.lower().replace("`", "")
    return re.sub(r"[\s_:/.-]+", "", text)


def fallback_title(path: Path) -> str:
    return path.stem.replace("_", " ").strip() or path.stem


def extract_title(body: str, fallback: str) -> str:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip() or fallback
    return fallback


def infer_platform(metadata: dict[str, Any], relative_parts: tuple[str, ...]) -> str:
    raw = str(metadata.get("platform", "")).strip()
    if raw:
        return raw
    if len(relative_parts) >= 3:
        return relative_parts[1]
    return ""


def extract_source(metadata: dict[str, Any], body: str, relative_path: str) -> str:
    for key in ("sdk_source", "source"):
        raw = str(metadata.get(key, "")).strip()
        if raw:
            return raw

    for pattern in SOURCE_PATTERNS:
        match = pattern.search(body)
        if match:
            return match.group(1).strip()

    return f"legacy:{relative_path}"


def build_tags(metadata: dict[str, Any], platform: str) -> list[str]:
    tags = normalize_list(metadata.get("tags"))
    topic_tags = normalize_list(metadata.get("topic"))
    tags.extend(topic_tags)
    if platform:
        tags.append(platform)
    return unique(tags)


def build_aliases(metadata: dict[str, Any]) -> list[str]:
    aliases = normalize_list(metadata.get("aliases"))
    note_id = str(metadata.get("note_id", "")).strip()
    if note_id:
        aliases.append(note_id)
        if "_" in note_id:
            aliases.append(note_id.split("_", 1)[1])
    return unique(aliases)


def parse_legacy_note(legacy_root: Path, category: str, path: Path) -> LegacyNote:
    relative_path = path.relative_to(legacy_root).as_posix()
    metadata, body = parse_legacy_document(path.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict):
        raise MemoryError(f"invalid legacy metadata: {relative_path}")

    relative_parts = path.relative_to(legacy_root).parts
    platform = infer_platform(metadata, relative_parts)
    title = extract_title(body, str(metadata.get("title") or fallback_title(path)))
    note_id = str(metadata.get("note_id") or path.stem)
    return LegacyNote(
        path=path,
        relative_path=relative_path,
        category=category,
        platform=platform,
        title=title,
        body=body.strip() + "\n" if body.strip() else "",
        metadata=metadata,
        tags=build_tags(metadata, platform),
        related_apis=normalize_list(metadata.get("related_apis")),
        note_id=note_id,
        aliases=build_aliases(metadata),
    )


def build_provenance(note: LegacyNote, imported_at: str) -> dict[str, Any]:
    provenance: dict[str, Any] = {
        "by": "imported",
        "legacy_path": note.relative_path,
        "imported_at": imported_at,
    }
    if note.note_id:
        provenance["legacy_note_id"] = note.note_id
    if note.platform:
        provenance["legacy_platform"] = note.platform
    if note.metadata.get("verified") is not None:
        provenance["legacy_verified"] = bool(note.metadata.get("verified"))
    return provenance


def build_legacy_context(note: LegacyNote) -> str:
    lines = ["## Legacy Context", "", f"- Legacy path: `{note.relative_path}`"]
    if note.note_id:
        lines.append(f"- Legacy note id: `{note.note_id}`")
    if note.platform:
        lines.append(f"- Legacy platform: `{note.platform}`")
    context = "\n".join(lines)
    if note.body:
        return f"{context}\n\n{note.body.rstrip()}\n"
    return f"{context}\n"


def build_target_stem(note: LegacyNote) -> str:
    stem = slugify(note.title)
    if not stem or stem.startswith("entry-"):
        candidate = slugify(note.path.stem)
        if candidate and not candidate.startswith("entry-"):
            stem = candidate
    if not stem or stem.startswith("entry-"):
        candidate = slugify(note.note_id)
        if candidate and not candidate.startswith("entry-"):
            stem = candidate

    if note.platform:
        platform_slug = slugify(note.platform)
        if platform_slug and stem and not stem.startswith(platform_slug):
            stem = f"{platform_slug}-{stem}"

    if stem:
        return stem
    return f"imported-{slugify(note.category)}"


def allocate_target(
    note: LegacyNote,
    layer: str,
    note_type: str,
    used_target_ids: set[str],
) -> dict[str, str]:
    base_dir = get_type_dir(layer, note_type)
    stem = build_target_stem(note)
    if layer == "experience":
        stem = f"{now_timestamp()[:10]}-{stem}"

    candidate = stem
    counter = 2
    while True:
        relative_path = (base_dir / f"{candidate}.md").as_posix()
        target_id = (base_dir / candidate).as_posix()
        if target_id not in used_target_ids:
            used_target_ids.add(target_id)
            return {"path": relative_path, "id": target_id}
        candidate = f"{stem}-{counter}"
        counter += 1


def build_lookup_keys(note: LegacyNote, target_id: str, target_path: str) -> list[str]:
    candidates = [
        target_id,
        target_path,
        note.note_id,
        note.title,
        note.path.stem,
        *note.aliases,
    ]
    keys: list[str] = []
    for candidate in candidates:
        raw = str(candidate).strip()
        if not raw:
            continue
        keys.append(raw)
        normalized = normalize_lookup_key(raw)
        if normalized:
            keys.append(normalized)
        if "_" in raw:
            stripped = raw.split("_", 1)[1]
            keys.append(stripped)
            stripped_normalized = normalize_lookup_key(stripped)
            if stripped_normalized:
                keys.append(stripped_normalized)
    return unique(keys)


def build_core_frontmatter(note: LegacyNote, target: dict[str, str], imported_at: str) -> dict[str, Any]:
    frontmatter: dict[str, Any] = {
        "id": target["id"],
        "layer": "core",
        "type": target["type"],
        "title": note.title,
        "created": imported_at,
        "updated": imported_at,
        "verified": False,
        "status": "draft",
        "source": extract_source(note.metadata, note.body, note.relative_path),
        "provenance": build_provenance(note, imported_at),
    }
    if note.tags:
        frontmatter["tags"] = note.tags
    return frontmatter


def extract_identifier_candidates(note: LegacyNote) -> list[str]:
    candidates = list(note.related_apis)
    if candidates:
        return unique(candidates)

    for match in IDENTIFIER_RE.finditer(f"{note.title}\n{note.body}"):
        candidate = match.group(1) or match.group(2)
        if candidate:
            candidates.append(candidate)
    return unique(candidates)


def resolve_refs(note: LegacyNote, core_lookup: dict[str, str]) -> list[str]:
    refs: list[str] = []
    for candidate in extract_identifier_candidates(note):
        normalized = normalize_lookup_key(candidate)
        if not normalized:
            continue
        target_id = core_lookup.get(normalized)
        if target_id and target_id not in refs:
            refs.append(target_id)
    return refs


def build_experience_frontmatter(
    note: LegacyNote,
    target: dict[str, str],
    imported_at: str,
    refs: list[str],
) -> dict[str, Any]:
    frontmatter: dict[str, Any] = {
        "id": target["id"],
        "layer": "experience",
        "type": target["type"],
        "title": note.title,
        "created": imported_at,
        "updated": imported_at,
        "verified": False,
        "status": "active",
        "refs": [wikilink(ref) for ref in refs],
        "provenance": build_provenance(note, imported_at),
        "confidence": "medium",
        "evidence": [f"legacy:{note.relative_path}"],
    }
    if note.tags:
        frontmatter["tags"] = note.tags
    return frontmatter


def build_manifest_entry(
    note: LegacyNote,
    layer: str,
    note_type: str,
    target: dict[str, str],
    imported_at: str,
    *,
    refs: list[str] | None = None,
    reason: str = "",
) -> dict[str, Any]:
    target_info = {
        "layer": layer,
        "type": note_type,
        "path": target["path"],
        "id": target["id"],
    }
    if layer == "core":
        frontmatter = build_core_frontmatter(note, target_info, imported_at)
    else:
        frontmatter = build_experience_frontmatter(note, target_info, imported_at, refs or [])

    entry = {
        "legacy": {
            "path": note.relative_path,
            "category": note.category,
            "note_id": note.note_id,
            "title": note.title,
            "platform": note.platform,
        },
        "target": target_info,
        "import": not reason,
        "frontmatter": frontmatter,
        "body": build_legacy_context(note),
    }
    if reason:
        entry["reason"] = reason
    return entry


def rewrite_body_links(body: str, imported_lookup: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        target = match.group(1).strip()
        label = (match.group(2) or "").strip()
        normalized = normalize_lookup_key(target)
        mapped = imported_lookup.get(normalized)
        if mapped:
            if label:
                return f"[[{mapped}|{label}]]"
            return f"[[{mapped}]]"
        return f"`{label or target}`"

    return WIKILINK_RE.sub(replace, body)


def register_lookup_key(
    lookup: dict[str, str],
    ambiguous_keys: set[str],
    key: str,
    target_id: str,
) -> None:
    normalized = normalize_lookup_key(key)
    if not normalized or normalized in ambiguous_keys:
        return
    existing = lookup.get(normalized)
    if existing and existing != target_id:
        lookup.pop(normalized, None)
        ambiguous_keys.add(normalized)
        return
    lookup[normalized] = target_id


def resolve_target_path(memory_root: Path, relative_path: str) -> Path:
    raw_path = Path(relative_path)
    candidate = (memory_root / raw_path).resolve()
    if raw_path.is_absolute() or ".." in raw_path.parts or not candidate.is_relative_to(memory_root.resolve()):
        raise MemoryError(f"invalid target.path outside memory root: {relative_path}")
    return candidate


def render_report(
    *,
    project_root: Path,
    legacy_root: Path,
    include_categories: list[str],
    category_totals: Counter[str],
    imported_core_count: int,
    imported_experience_count: int,
    unresolved_count: int,
    parse_errors: list[str],
) -> str:
    lines = [
        "# Memory Import Classification Report",
        "",
        f"- Project root: `{project_root}`",
        f"- Legacy notes root: `{legacy_root}`",
        f"- Included categories: {', '.join(include_categories) if include_categories else '-'}",
        "",
        "## Scanned Categories",
        "",
    ]

    for category in sorted(category_totals):
        lines.append(f"- `{category}`: {category_totals[category]}")

    lines.extend(
        [
            "",
            "## Imported",
            "",
            f"- core: {imported_core_count}",
            f"- experience: {imported_experience_count}",
            f"- unresolved pitfall: {unresolved_count}",
            "",
            "## Deferred Categories",
            "",
        ]
    )
    for category in DEFERRED_CATEGORIES:
        lines.append(f"- `{category}`: {category_totals.get(category, 0)}")

    lines.extend(
        [
            "",
            "These categories are visible in scan results but deferred from automatic import in this pass.",
        ]
    )

    if parse_errors:
        lines.extend(["", "## Parse Errors", ""])
        lines.extend(f"- {message}" for message in parse_errors)

    return "\n".join(lines).rstrip() + "\n"


def scan_command(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).resolve()
    legacy_root = resolve_project_path(project_root, args.legacy_notes_root)
    output_root = resolve_project_path(project_root, args.import_output_root)
    include_categories = normalize_csv(args.include_categories)
    include_set = set(include_categories)

    if not legacy_root.exists():
        raise MemoryError(f"legacy notes root does not exist: {legacy_root}")

    category_totals: Counter[str] = Counter()
    parse_errors: list[str] = []
    parsed_notes: dict[str, list[LegacyNote]] = {}

    for category_root in sorted(path for path in legacy_root.iterdir() if path.is_dir()):
        category = category_root.name
        files = iter_category_files(legacy_root, category)
        category_totals[category] = len(files)

        if category not in include_set and category not in DEFERRED_CATEGORIES:
            continue

        notes: list[LegacyNote] = []
        for path in files:
            try:
                notes.append(parse_legacy_note(legacy_root, category, path))
            except MemoryError as exc:
                parse_errors.append(f"{path.relative_to(legacy_root).as_posix()}: {exc}")
        parsed_notes[category] = notes

    imported_at = now_timestamp()
    used_target_ids: set[str] = set()
    core_lookup: dict[str, str] = {}
    ambiguous_core_keys: set[str] = set()
    imported_lookup: dict[str, str] = {}
    ambiguous_imported_keys: set[str] = set()
    manifest_entries: list[dict[str, Any]] = []
    unresolved_entries: list[dict[str, Any]] = []
    imported_core_count = 0
    imported_experience_count = 0

    for category in CORE_IMPORT_ORDER:
        if category not in include_set:
            continue
        mapped = CATEGORY_TARGETS.get(category)
        if not mapped:
            continue
        layer, note_type = mapped
        for note in parsed_notes.get(category, []):
            target = allocate_target(note, layer, note_type, used_target_ids)
            entry = build_manifest_entry(note, layer, note_type, target, imported_at)
            manifest_entries.append(entry)
            imported_core_count += 1
            for key in build_lookup_keys(note, target["id"], target["path"]):
                register_lookup_key(core_lookup, ambiguous_core_keys, key, target["id"])
                register_lookup_key(imported_lookup, ambiguous_imported_keys, key, target["id"])

    if "pitfalls" in include_set:
        layer, note_type = CATEGORY_TARGETS["pitfalls"]
        for note in parsed_notes.get("pitfalls", []):
            target = allocate_target(note, layer, note_type, used_target_ids)
            refs = resolve_refs(note, core_lookup)
            if refs:
                entry = build_manifest_entry(note, layer, note_type, target, imported_at, refs=refs)
                manifest_entries.append(entry)
                imported_experience_count += 1
                for key in build_lookup_keys(note, target["id"], target["path"]):
                    register_lookup_key(imported_lookup, ambiguous_imported_keys, key, target["id"])
                continue

            manifest_entries.append(
                build_manifest_entry(
                    note,
                    layer,
                    note_type,
                    target,
                    imported_at,
                    refs=[],
                    reason="missing_core_ref",
                )
            )
            unresolved_entries.append(
                {
                    "legacy_path": note.relative_path,
                    "note_id": note.note_id,
                    "title": note.title,
                    "related_apis": note.related_apis,
                    "reason": "missing_core_ref",
                }
            )

    for entry in manifest_entries:
        entry["body"] = rewrite_body_links(str(entry["body"]), imported_lookup)

    manifest = {
        "generated_at": imported_at,
        "project_root": str(project_root),
        "legacy_notes_root": str(legacy_root),
        "include_categories": include_categories,
        "entries": manifest_entries,
    }
    unresolved = {"generated_at": imported_at, "entries": unresolved_entries}
    report = render_report(
        project_root=project_root,
        legacy_root=legacy_root,
        include_categories=include_categories,
        category_totals=category_totals,
        imported_core_count=imported_core_count,
        imported_experience_count=imported_experience_count,
        unresolved_count=len(unresolved_entries),
        parse_errors=parse_errors,
    )

    output_root.mkdir(parents=True, exist_ok=True)
    write_json(output_root / "import_manifest.json", manifest)
    write_json(output_root / "unresolved_refs.json", unresolved)
    write_text(output_root / "classification_report.md", report)
    print(output_root)
    return 0


def run_script(script_name: str, *args: str) -> None:
    script_path = Path(__file__).with_name(script_name)
    result = subprocess.run(
        [sys.executable, str(script_path), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        output = (result.stdout + result.stderr).strip()
        raise MemoryError(output or f"{script_name} failed")


def apply_command(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).resolve()
    output_root = resolve_project_path(project_root, args.import_output_root)
    manifest_path = output_root / "import_manifest.json"
    if not manifest_path.exists():
        raise MemoryError(f"import manifest does not exist: {manifest_path}")

    manifest = load_json(manifest_path)
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        raise MemoryError(f"invalid import manifest: {manifest_path}")

    memory_root = resolve_memory_root(project_root)
    if memory_root.exists() and any(memory_root.iterdir()):
        raise MemoryError(f"memory root already exists and is not empty: {memory_root}")

    run_script("memory_init.py", "--project-root", str(project_root), "--memory-root", str(memory_root))

    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("import"):
            continue
        target = entry.get("target") or {}
        relative_path = str(target.get("path", "")).strip()
        if not relative_path:
            raise MemoryError("import manifest entry is missing target.path")

        frontmatter = entry.get("frontmatter")
        if not isinstance(frontmatter, dict):
            raise MemoryError(f"import manifest entry is missing frontmatter: {relative_path}")

        target_path = resolve_target_path(memory_root, relative_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        body = str(entry.get("body", "")).rstrip() + "\n"
        target_path.write_text(render_frontmatter(frontmatter) + body, encoding="utf-8")

    run_script("memory_lint.py", "--memory-root", str(memory_root))
    run_script("memory_rebuild_catalog.py", "--memory-root", str(memory_root))
    print(memory_root)
    return 0


def main() -> int:
    args = parse_args()
    if args.command == "scan":
        return scan_command(args)
    return apply_command(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MemoryError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
