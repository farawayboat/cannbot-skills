"""Parse YAML frontmatter from markdown knowledge notes."""

import re
from pathlib import Path
from typing import Optional


def parse_list_value(raw: str) -> list[str]:
    """Parse a YAML-like list value: '[a, b, c]' → ['a', 'b', 'c']."""
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if not inner:
            return []
        items = []
        for item in inner.split(","):
            item = item.strip()
            if len(item) >= 2 and item[0] in ('"', "'") and item[-1] == item[0]:
                item = item[1:-1]
            if item:
                items.append(item)
        return items
    else:
        return [raw] if raw else []


_LIST_FIELDS = {"tags", "patterns", "related_apis", "related_notes", "knowledge_refs"}
_BOOL_FIELDS = {"verified", "auto_extracted"}


def parse_note(path: Path) -> Optional[tuple[dict, str]]:
    """Parse a markdown note file into (frontmatter_dict, body_text).

    Returns None if the file has no valid frontmatter.
    Ensures all expected fields exist with defaults.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---"):
        return None

    parts = text.split("---", 2)
    if len(parts) < 3:
        return None

    fm_raw = parts[1].strip()
    body = parts[2].strip()

    fm = {}
    for line in fm_raw.split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^(\w[\w_]*):\s*(.*)", line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()

        if key in _LIST_FIELDS:
            fm[key] = parse_list_value(value)
        elif key in _BOOL_FIELDS:
            fm[key] = value.lower() in ("true", "yes", "1")
        else:
            # Strip surrounding quotes from scalar values
            if len(value) >= 2 and value[0] in ('"', "'") and value[-1] == value[0]:
                value = value[1:-1]
            fm[key] = value

    # Ensure defaults for all expected fields
    fm.setdefault("note_id", "")
    fm.setdefault("type", "")
    fm.setdefault("platform", "")
    fm.setdefault("verified", False)
    fm.setdefault("auto_extracted", False)
    fm.setdefault("tags", [])
    fm.setdefault("patterns", [])
    fm.setdefault("related_apis", [])
    fm.setdefault("related_notes", [])
    fm.setdefault("summary", "")

    return fm, body
