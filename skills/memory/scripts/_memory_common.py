"""Shared helpers for the memory Phase 1 scripts."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
import re
from typing import Any

import yaml


CORE_TYPES = ("api", "hardware", "concept", "convention")
EXPERIENCE_TYPES = ("pitfall", "pattern", "recipe", "decision")
STATUS_VALUES = {"draft", "active", "deprecated", "superseded"}
CONFIDENCE_VALUES = {"low", "medium", "high"}
TYPE_DIRS = {
    ("core", "api"): Path("core/api"),
    ("core", "hardware"): Path("core/hardware"),
    ("core", "concept"): Path("core/concepts"),
    ("core", "convention"): Path("core/conventions"),
    ("experience", "pitfall"): Path("experience/pitfalls"),
    ("experience", "pattern"): Path("experience/patterns"),
    ("experience", "recipe"): Path("experience/recipes"),
    ("experience", "decision"): Path("experience/decisions"),
}
INIT_DIRS = tuple(TYPE_DIRS.values())
WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")
EXPERIENCE_SLUG_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-(.+)$")
VERSION = "1"


class MemoryError(Exception):
    """Raised when memory validation fails."""


@dataclass(frozen=True)
class Issue:
    severity: str
    path: str
    message: str


@dataclass
class MemoryEntry:
    path: Path
    relative_path: str
    id: str
    layer: str
    note_type: str
    title: str
    frontmatter: dict[str, Any]
    body: str
    refs: list[str]
    body_links: list[str]
    superseded_by: str | None
    created: str | None
    updated: str | None
    verified: Any
    status: str | None

    @property
    def slug(self) -> str:
        match = EXPERIENCE_SLUG_RE.match(self.path.stem)
        if self.layer == "experience" and match:
            return match.group(1)
        return self.path.stem

    def all_targets(self) -> list[str]:
        targets = []
        for value in self.refs + self.body_links:
            if value not in targets:
                targets.append(value)
        if self.superseded_by and self.superseded_by not in targets:
            targets.append(self.superseded_by)
        return targets


def now_timestamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def today_iso() -> str:
    return datetime.now().astimezone().date().isoformat()


def make_issue(severity: str, path: Path | str, message: str) -> Issue:
    return Issue(severity=severity, path=str(path), message=message)


def unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    if slug:
        return slug
    return f"entry-{datetime.now().strftime('%Y%m%d%H%M%S')}"


def normalize_csv(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def extract_wikilink_targets(text: str) -> list[str]:
    return unique([match.group(1).strip() for match in WIKILINK_RE.finditer(text)])


def normalize_wikilink_target(value: str) -> str:
    value = value.strip()
    if value.startswith("[[") and value.endswith("]]"):
        targets = extract_wikilink_targets(value)
        if not targets:
            raise MemoryError(f"invalid wikilink: {value}")
        return targets[0]
    return value


def wikilink(target_id: str) -> str:
    return f"[[{target_id}]]"


def get_type_dir(layer: str, note_type: str) -> Path:
    try:
        return TYPE_DIRS[(layer, note_type)]
    except KeyError as exc:
        raise MemoryError(f"unsupported layer/type: {layer}/{note_type}") from exc


def ensure_memory_root(memory_root: Path) -> Path:
    if not memory_root.exists():
        raise MemoryError(f"memory root does not exist: {memory_root}")
    if not (memory_root / "core").is_dir() or not (memory_root / "experience").is_dir():
        raise MemoryError(f"invalid memory root: {memory_root}")
    return memory_root


def write_version_file(memory_root: Path) -> None:
    version_path = memory_root / ".memory-version"
    version_path.write_text(f"{VERSION}\n", encoding="utf-8")


def skill_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_skill_config(root: Path | None = None) -> dict[str, Any]:
    config_path = (root or skill_root()) / "config.yaml"
    if not config_path.exists():
        return {}
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise MemoryError(f"invalid skill config: {config_path}")
    return data


def resolve_project_path(project_root: Path, raw_path: str) -> Path:
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return (project_root / path).resolve()


def resolve_memory_root(project_root: Path, explicit_memory_root: str | None = None) -> Path:
    if explicit_memory_root:
        return resolve_project_path(project_root, explicit_memory_root)
    config = load_skill_config()
    configured = str(config.get("paths", {}).get("memory_root", "memory"))
    return resolve_project_path(project_root, configured)


def initialize_memory_root(memory_root: Path) -> Path:
    memory_root.mkdir(parents=True, exist_ok=True)

    for relative_dir in INIT_DIRS:
        directory = memory_root / relative_dir
        directory.mkdir(parents=True, exist_ok=True)
        (directory / ".gitkeep").touch(exist_ok=True)

    write_version_file(memory_root)
    write_catalog(memory_root)
    return memory_root


def parse_frontmatter_text(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---\n"):
        raise MemoryError("missing YAML frontmatter")

    end_marker = "\n---\n"
    end_index = text.find(end_marker, 4)
    marker_length = len(end_marker)
    if end_index == -1:
        end_marker = "\n---"
        end_index = text.find(end_marker, 4)
        marker_length = len(end_marker)
    if end_index == -1:
        raise MemoryError("unterminated YAML frontmatter")

    try:
        frontmatter = yaml.safe_load(text[4:end_index]) or {}
    except yaml.YAMLError as exc:
        raise MemoryError(f"invalid YAML frontmatter: {exc}") from exc

    if not isinstance(frontmatter, dict):
        raise MemoryError("frontmatter must be a YAML mapping")

    return frontmatter, text[end_index + marker_length :].lstrip("\n")


def render_frontmatter(frontmatter: dict[str, Any]) -> str:
    text = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{text}\n---\n\n"


def load_template(skill_root: Path, layer: str, note_type: str) -> str:
    template_path = skill_root / "templates" / layer / f"{note_type}.md"
    if not template_path.exists():
        raise MemoryError(f"missing template: {template_path}")
    return template_path.read_text(encoding="utf-8")


def render_template(raw_template: str, context: dict[str, str]) -> str:
    rendered = raw_template
    for key, value in context.items():
        rendered = rendered.replace(f"{{{{{key}}}}}", value)
    return rendered.rstrip() + "\n"


def resolve_entry_path(memory_root: Path, target_id: str) -> Path:
    return memory_root / f"{target_id}.md"


def parse_created_timestamp(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        if len(raw) == 10:
            return datetime.fromisoformat(f"{raw}T00:00:00")
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def iter_entry_files(memory_root: Path) -> list[Path]:
    files: list[Path] = []
    for root in ("core", "experience"):
        base = memory_root / root
        if not base.exists():
            continue
        files.extend(sorted(base.rglob("*.md")))
    return files


def load_entry(memory_root: Path, path: Path) -> MemoryEntry:
    frontmatter, body = parse_frontmatter_text(path.read_text(encoding="utf-8"))
    relative_path = path.relative_to(memory_root).as_posix()
    relative_id = path.relative_to(memory_root).with_suffix("").as_posix()

    refs_raw = frontmatter.get("refs") or []
    if isinstance(refs_raw, str):
        refs_items = [refs_raw]
    elif isinstance(refs_raw, list):
        refs_items = [str(item) for item in refs_raw]
    else:
        refs_items = []
    refs = unique([normalize_wikilink_target(item) for item in refs_items if str(item).strip()])

    superseded_by = None
    if frontmatter.get("superseded_by"):
        superseded_by = normalize_wikilink_target(str(frontmatter["superseded_by"]))

    return MemoryEntry(
        path=path,
        relative_path=relative_path,
        id=str(frontmatter.get("id", "")),
        layer=str(frontmatter.get("layer", "")),
        note_type=str(frontmatter.get("type", "")),
        title=str(frontmatter.get("title", "")),
        frontmatter=frontmatter,
        body=body,
        refs=refs,
        body_links=extract_wikilink_targets(body),
        superseded_by=superseded_by,
        created=frontmatter.get("created"),
        updated=frontmatter.get("updated"),
        verified=frontmatter.get("verified"),
        status=frontmatter.get("status"),
    )


def load_entries(memory_root: Path) -> tuple[list[MemoryEntry], list[Issue]]:
    entries: list[MemoryEntry] = []
    issues: list[Issue] = []
    for path in iter_entry_files(memory_root):
        try:
            entries.append(load_entry(memory_root, path))
        except MemoryError as exc:
            issues.append(make_issue("error", path, str(exc)))
    return entries, issues


def validate_existing_tree(memory_root: Path) -> None:
    entries, issues = load_entries(memory_root)
    del entries
    errors = [issue for issue in issues if issue.severity == "error"]
    if errors:
        message = "; ".join(f"{issue.path}: {issue.message}" for issue in errors)
        raise MemoryError(f"invalid memory tree: {message}")


def build_backlinks(entries: list[MemoryEntry]) -> dict[str, list[str]]:
    backlink_map: dict[str, list[str]] = defaultdict(list)
    for entry in entries:
        for target in entry.all_targets():
            if target != entry.id and entry.id not in backlink_map[target]:
                backlink_map[target].append(entry.id)
    return dict(backlink_map)


def count_recent_entries(entries: list[MemoryEntry]) -> int:
    now = datetime.now().astimezone()
    threshold = now - timedelta(days=7)
    count = 0
    for entry in entries:
        created = parse_created_timestamp(entry.created)
        if created is None:
            continue
        if created.tzinfo is None:
            created = created.replace(tzinfo=now.tzinfo)
        if created >= threshold:
            count += 1
    return count


def escape_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", "<br>")


def render_catalog_table(
    note_type: str,
    entries: list[MemoryEntry],
    backlinks: dict[str, list[str]],
) -> list[str]:
    lines = [f"### {note_type}", ""]
    if not entries:
        lines.extend(["_No entries._", ""])
        return lines

    lines.extend(
        [
            "| ID | Title | Status | Verified | Refs | Backlinks | Superseded By |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for entry in sorted(entries, key=lambda item: item.id):
        refs_text = ", ".join(wikilink(ref) for ref in entry.refs) or "-"
        backlinks_text = ", ".join(wikilink(ref) for ref in backlinks.get(entry.id, [])) or "-"
        superseded_text = wikilink(entry.superseded_by) if entry.superseded_by else "-"
        verified_text = "yes" if bool(entry.verified) else "no"
        lines.append(
            "| "
            f"{wikilink(entry.id)} | "
            f"{escape_cell(entry.title)} | "
            f"{entry.status or '-'} | "
            f"{verified_text} | "
            f"{escape_cell(refs_text)} | "
            f"{escape_cell(backlinks_text)} | "
            f"{escape_cell(superseded_text)} |"
        )
    lines.append("")
    return lines


def build_catalog_text(entries: list[MemoryEntry]) -> str:
    backlinks = build_backlinks(entries)
    core_entries = [entry for entry in entries if entry.layer == "core"]
    experience_entries = [entry for entry in entries if entry.layer == "experience"]

    lines = [
        "# Memory Catalog",
        "",
        f"Generated: {now_timestamp()}",
        "",
        "## Statistics",
        "",
        f"- Core entries: {len(core_entries)}",
        f"- Experience entries: {len(experience_entries)}",
        f"- Recent additions (7d): {count_recent_entries(entries)}",
        "",
        "## Core Knowledge",
        "",
    ]
    for note_type in CORE_TYPES:
        lines.extend(
            render_catalog_table(
                note_type,
                [entry for entry in core_entries if entry.note_type == note_type],
                backlinks,
            )
        )

    lines.extend(["## Experience Memory", ""])
    for note_type in EXPERIENCE_TYPES:
        lines.extend(
            render_catalog_table(
                note_type,
                [entry for entry in experience_entries if entry.note_type == note_type],
                backlinks,
            )
        )

    return "\n".join(lines).rstrip() + "\n"


def write_catalog(memory_root: Path) -> Path:
    catalog_path = memory_root / "CATALOG.md"
    entries, issues = load_entries(memory_root)
    if any(issue.severity == "error" for issue in issues):
        messages = "; ".join(f"{issue.path}: {issue.message}" for issue in issues)
        raise MemoryError(f"cannot rebuild catalog with invalid entries: {messages}")
    catalog_path.write_text(build_catalog_text(entries), encoding="utf-8")
    return catalog_path
