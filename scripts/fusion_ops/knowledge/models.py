"""Shared data models for the knowledge system."""

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

# note_id type prefixes per spec §12
TYPE_PREFIX = {
    "knowledge_card": "kc",
    "operator_card": "oc",
    "pitfall": "pit",
    "api_behavior": "api",
    "api": "api",
    "hardware": "hw",
    "convention": "conv",
}

VALID_PLATFORMS = {"950-regbase", "910b-membase", "common"}
VALID_RELATION_TYPES = {"relevant_to", "encountered_in", "supersedes", "extends"}


def generate_note_id(path: Path, note_type: str) -> str:
    """Generate note_id from file path and type (used when frontmatter has no note_id).

    Rule: {type_prefix}_{filename_stem}
    Example: notes/pitfalls/910b-membase/atomic_add.md → pit_atomic_add
    """
    prefix = TYPE_PREFIX.get(note_type, note_type[:3])
    stem = path.stem  # filename without .md
    return f"{prefix}_{stem}"


def get_note_id(frontmatter: dict, path: Path) -> str:
    """Get note_id: prefer frontmatter field, fallback to path-based generation."""
    if frontmatter.get("note_id"):
        return frontmatter["note_id"]
    return generate_note_id(path, frontmatter.get("type", ""))


@dataclass
class NoteEntry:
    """One entry in knowledge_index.json 'notes' dict."""
    path: str
    type: str
    platform: str
    tags: list[str] = field(default_factory=list)
    related_apis: list[str] = field(default_factory=list)
    patterns: list[str] = field(default_factory=list)
    summary: str = ""
    verified: bool = False
    auto_extracted: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Relation:
    """One entry in knowledge_index.json 'relations' list."""
    from_id: str
    to_id: str
    type: str  # relevant_to | encountered_in | supersedes | extends
    reason: str = ""

    def to_dict(self) -> dict:
        return {"from": self.from_id, "to": self.to_id,
                "type": self.type, "reason": self.reason}


@dataclass
class KnowledgeIndex:
    """The full knowledge_index.json structure."""
    version: int = 1
    updated_at: str = ""
    notes: dict[str, NoteEntry] = field(default_factory=dict)
    relations: list[Relation] = field(default_factory=list)

    def save(self, path: Path) -> None:
        """Atomic write: tmp file + os.replace() to prevent corruption."""
        data = {
            "version": self.version,
            "updated_at": self.updated_at,
            "notes": {k: v.to_dict() for k, v in self.notes.items()},
            "relations": [r.to_dict() for r in self.relations],
        }
        tmp_path = path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        os.replace(str(tmp_path), str(path))

    @classmethod
    def load(cls, path: Path) -> "KnowledgeIndex":
        data = json.loads(path.read_text())
        notes = {}
        for nid, ndata in data.get("notes", {}).items():
            notes[nid] = NoteEntry(**ndata)
        relations = []
        for rdata in data.get("relations", []):
            relations.append(Relation(
                from_id=rdata["from"], to_id=rdata["to"],
                type=rdata["type"], reason=rdata.get("reason", ""),
            ))
        return cls(
            version=data.get("version", 1),
            updated_at=data.get("updated_at", ""),
            notes=notes,
            relations=relations,
        )
