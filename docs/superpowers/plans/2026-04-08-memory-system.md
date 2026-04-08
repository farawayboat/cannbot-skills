# Knowledge Memory System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace compiled/ with a knowledge index + smart retrieval system, and add automatic knowledge reflux from development sessions.

**Architecture:** notes/ is the single source of truth. knowledge_index.json provides fast structured lookup with summaries and relations. search_knowledge.py does 3-stage retrieval (filter → LLM rerank → expand + budget). reflux.py extracts new knowledge from sessions and writes back to notes/.

**Tech Stack:** Python 3, standard library + yaml/json, LLM calls via subprocess (same pattern as existing scripts), no external dependencies.

**Spec:** `docs/superpowers/specs/2026-04-08-memory-system-design.md`

---

## Phase 0: Index Foundation

### Task 1: Create knowledge package structure and shared data models

**Files:**
- Create: `scripts/fusion_ops/knowledge/__init__.py`
- Create: `scripts/fusion_ops/knowledge/models.py`

- [ ] **Step 1: Create the package directory and __init__.py**

```bash
mkdir -p scripts/fusion_ops/knowledge
touch scripts/fusion_ops/knowledge/__init__.py
```

- [ ] **Step 2: Write models.py with shared data structures**

```python
# scripts/fusion_ops/knowledge/models.py
"""Shared data models for the knowledge system."""

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

# note_id type prefixes per spec §11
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
        import os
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
```

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/knowledge/__init__.py scripts/fusion_ops/knowledge/models.py
git commit -m "feat(knowledge): add package structure and shared data models"
```

---

### Task 2: Build frontmatter parser (extracted from compile_knowledge.py)

**Files:**
- Create: `scripts/fusion_ops/knowledge/frontmatter.py`
- Create: `tests/fusion_ops/test_frontmatter.py`
- Reference: `scripts/fusion_ops/compile_knowledge.py:55-130` (parse_frontmatter, parse_list_value)

- [ ] **Step 1: Write the failing test**

```python
# tests/fusion_ops/test_frontmatter.py
"""Tests for frontmatter parsing."""
import tempfile
from pathlib import Path
from scripts.fusion_ops.knowledge.frontmatter import parse_note

def test_parse_knowledge_card():
    md = """\
---
type: knowledge_card
platform: 950-regbase
verified: true
patterns: [reduction, tiling]
tags: [ReduceMax, work_buffer]
related_apis: [ReduceMax, Add]
related_notes: [pit_reduce_align]
---

## Reduction optimization

Some content here.
"""
    with tempfile.NamedTemporaryFile(suffix=".md", mode="w", delete=False) as f:
        f.write(md)
        path = Path(f.name)
    fm, body = parse_note(path)
    assert fm["type"] == "knowledge_card"
    assert fm["platform"] == "950-regbase"
    assert fm["patterns"] == ["reduction", "tiling"]
    assert fm["tags"] == ["ReduceMax", "work_buffer"]
    assert fm["related_apis"] == ["ReduceMax", "Add"]
    assert "Reduction optimization" in body
    path.unlink()


def test_parse_missing_optional_fields():
    md = """\
---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
---

## Some pitfall
"""
    with tempfile.NamedTemporaryFile(suffix=".md", mode="w", delete=False) as f:
        f.write(md)
        path = Path(f.name)
    fm, body = parse_note(path)
    assert fm["type"] == "pitfall"
    assert fm["related_apis"] == []
    assert fm["patterns"] == []
    assert fm["related_notes"] == []
    path.unlink()


def test_parse_no_frontmatter_returns_none():
    md = "# Just a plain markdown file\nNo frontmatter."
    with tempfile.NamedTemporaryFile(suffix=".md", mode="w", delete=False) as f:
        f.write(md)
        path = Path(f.name)
    result = parse_note(path)
    assert result is None
    path.unlink()
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_frontmatter.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'scripts.fusion_ops.knowledge.frontmatter'`

- [ ] **Step 3: Write frontmatter.py**

Extract and improve `parse_frontmatter` from `compile_knowledge.py:55-130`. Add support for `related_apis`, `related_notes`, `summary` fields that the old parser didn't handle.

```python
# scripts/fusion_ops/knowledge/frontmatter.py
"""Parse YAML frontmatter from markdown knowledge notes."""

import re
from pathlib import Path
from typing import Optional

# Reuse parse_list_value from compile_knowledge.py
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


# Fields that are always lists
_LIST_FIELDS = {"tags", "patterns", "related_apis", "related_notes", "knowledge_refs"}
# Fields that are booleans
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
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_frontmatter.py -v
```

Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/knowledge/frontmatter.py tests/fusion_ops/test_frontmatter.py
git commit -m "feat(knowledge): add frontmatter parser with tests"
```

---

### Task 3: Build build_index.py — full index construction

**Files:**
- Create: `scripts/fusion_ops/knowledge/build_index.py`
- Create: `tests/fusion_ops/test_build_index.py`
- Reference: `scripts/fusion_ops/knowledge/models.py`, `scripts/fusion_ops/knowledge/frontmatter.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/fusion_ops/test_build_index.py
"""Tests for build_index.py — index construction from notes/."""
import json
import tempfile
from pathlib import Path
from scripts.fusion_ops.knowledge.build_index import scan_notes, build_index

def _make_note(tmpdir: Path, rel_path: str, content: str) -> Path:
    p = tmpdir / rel_path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    return p

def test_scan_notes_finds_all_md():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir) / "notes"
        _make_note(root, "pitfalls/common/p001.md", """\
---
type: pitfall
platform: common
verified: true
tags: [bfloat16, cast]
---
## BFloat16 cast issue
Content here.
""")
        _make_note(root, "knowledge_cards/reduction_opt.md", """\
---
type: knowledge_card
platform: 950-regbase
verified: false
patterns: [reduction]
tags: [ReduceMax]
---
## Reduction tips
Content here.
""")
        # _patterns.yaml and _pending/ should be skipped
        _make_note(root, "_patterns.yaml", "patterns: [elementwise]")
        (root / "_pending").mkdir(exist_ok=True)
        _make_note(root, "_pending/draft.md", """\
---
type: pitfall
platform: common
verified: false
---
## Draft
""")

        entries = scan_notes(root)
        # Should find 2 regular notes + 1 pending
        regular = [e for e in entries if not e["is_pending"]]
        pending = [e for e in entries if e["is_pending"]]
        assert len(regular) == 2
        assert len(pending) == 1


def test_build_index_generates_ids_and_structure():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir) / "notes"
        _make_note(root, "pitfalls/common/atomic_add.md", """\
---
type: pitfall
platform: common
verified: true
tags: [atomic, Add]
related_apis: [SetAtomicAdd]
related_notes: []
---
## Atomic add alignment
Must be 32B aligned.
""")
        index = build_index(root, generate_summaries=False)
        assert "pit_atomic_add" in index.notes
        entry = index.notes["pit_atomic_add"]
        assert entry.type == "pitfall"
        assert entry.platform == "common"
        assert "atomic" in entry.tags
        assert "SetAtomicAdd" in entry.related_apis


def test_build_index_verify_mode():
    """--verify mode: all notes must have summary and tags."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir) / "notes"
        _make_note(root, "hw/spec.md", """\
---
type: hardware
platform: 950-regbase
verified: true
---
## Hardware spec
""")
        index = build_index(root, generate_summaries=False)
        entry = list(index.notes.values())[0]
        # No summary → verify would flag this
        assert entry.summary == ""
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_build_index.py -v
```

Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Write build_index.py**

```python
# scripts/fusion_ops/knowledge/build_index.py
"""Build knowledge_index.json from notes/ directory.

Usage:
  python scripts/fusion_ops/knowledge/build_index.py
  python scripts/fusion_ops/knowledge/build_index.py --notes-dir docs/knowledge/notes --output docs/knowledge/knowledge_index.json
  python scripts/fusion_ops/knowledge/build_index.py --verify
  python scripts/fusion_ops/knowledge/build_index.py --generate-summaries
"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from scripts.fusion_ops.knowledge.frontmatter import parse_note
from scripts.fusion_ops.knowledge.models import (
    KnowledgeIndex, NoteEntry, Relation, get_note_id,
)


def scan_notes(notes_dir: Path) -> list[dict]:
    """Walk notes_dir, parse every .md file, return list of parsed entries.

    Skips files starting with '_' (like _patterns.yaml).
    Marks notes in _pending/ subdirectory with is_pending=True.
    """
    entries = []
    for md_file in sorted(notes_dir.rglob("*.md")):
        if md_file.name.startswith("_"):
            continue
        result = parse_note(md_file)
        if result is None:
            continue
        fm, body = result
        if not fm.get("type"):
            continue

        # Determine if this is a pending note
        rel = md_file.relative_to(notes_dir)
        is_pending = rel.parts[0] == "_pending" if rel.parts else False

        entries.append({
            "path": md_file,
            "rel_path": str(rel),
            "frontmatter": fm,
            "body": body,
            "is_pending": is_pending,
        })
    return entries


def build_index(notes_dir: Path, generate_summaries: bool = False) -> KnowledgeIndex:
    """Build a KnowledgeIndex from all notes in notes_dir.

    Args:
        notes_dir: Path to the notes/ directory.
        generate_summaries: If True, call LLM to generate missing summaries.
                            If False, leave summary empty (for testing).
    """
    entries = scan_notes(notes_dir)
    index = KnowledgeIndex(
        updated_at=datetime.now(timezone.utc).isoformat(),
    )

    for entry in entries:
        fm = entry["frontmatter"]
        path = entry["path"]
        note_type = fm["type"]
        nid = get_note_id(fm, path)

        # Handle duplicate IDs (different files with same stem+type)
        if nid in index.notes:
            # Append parent dir name to disambiguate
            parent = path.parent.name
            nid = f"{nid}_{parent}"

        note_entry = NoteEntry(
            path=f"notes/{entry['rel_path']}",
            type=note_type,
            platform=fm.get("platform", ""),
            tags=fm.get("tags", []),
            related_apis=fm.get("related_apis", []),
            patterns=fm.get("patterns", []),
            summary=fm.get("summary", ""),
            verified=fm.get("verified", False),
            auto_extracted=fm.get("auto_extracted", False),
        )

        # Generate summary if missing and requested
        if generate_summaries and not note_entry.summary:
            note_entry.summary = _generate_summary(entry["body"])

        index.notes[nid] = note_entry

        # Build relations from related_notes in frontmatter
        for related_id in fm.get("related_notes", []):
            index.relations.append(Relation(
                from_id=nid,
                to_id=related_id,
                type="relevant_to",
                reason="declared in frontmatter",
            ))

    return index


def _generate_summary(body: str) -> str:
    """Generate a one-line summary from note body.

    Without LLM: extract first heading + first sentence.
    With LLM: would call LLM API (not implemented in Phase 0).
    """
    lines = body.strip().split("\n")
    # Find first heading
    for line in lines:
        if line.startswith("## "):
            return line.lstrip("# ").strip()
    # Fallback: first non-empty line
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped[:120]
    return ""


def verify_index(index: KnowledgeIndex) -> list[str]:
    """Check index for completeness. Returns list of warnings."""
    warnings = []
    for nid, entry in index.notes.items():
        if not entry.summary:
            warnings.append(f"[{nid}] missing summary")
        if not entry.tags:
            warnings.append(f"[{nid}] missing tags")
        if not entry.platform:
            warnings.append(f"[{nid}] missing platform")
    return warnings


def main():
    parser = argparse.ArgumentParser(description="Build knowledge_index.json")
    parser.add_argument("--notes-dir", default="docs/knowledge/notes",
                        help="Path to notes/ directory")
    parser.add_argument("--output", default="docs/knowledge/knowledge_index.json",
                        help="Output path for index file")
    parser.add_argument("--verify", action="store_true",
                        help="Verify index completeness and report warnings")
    parser.add_argument("--generate-summaries", action="store_true",
                        help="Generate missing summaries (uses first heading as fallback)")
    args = parser.parse_args()

    notes_dir = Path(args.notes_dir)
    if not notes_dir.is_dir():
        print(f"Error: {notes_dir} is not a directory", file=sys.stderr)
        sys.exit(1)

    index = build_index(notes_dir, generate_summaries=args.generate_summaries)

    if args.verify:
        warnings = verify_index(index)
        for w in warnings:
            print(f"WARNING: {w}", file=sys.stderr)
        print(f"Index: {len(index.notes)} notes, {len(index.relations)} relations, {len(warnings)} warnings")
        if warnings:
            sys.exit(1)
        sys.exit(0)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    index.save(output)
    print(f"Built index: {len(index.notes)} notes, {len(index.relations)} relations → {output}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_build_index.py -v
```

Expected: 3 passed

- [ ] **Step 5: Run against real notes/ to verify**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/knowledge/build_index.py --notes-dir docs/knowledge/notes --output docs/knowledge/knowledge_index.json --generate-summaries
```

Expected: prints `Built index: ~519 notes, N relations → docs/knowledge/knowledge_index.json`

- [ ] **Step 6: Run verify mode**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/knowledge/build_index.py --notes-dir docs/knowledge/notes --verify --generate-summaries
```

Expected: reports warnings for notes missing tags (should be ~25 per earlier analysis). These will be addressed by frontmatter enrichment in Task 4.

- [ ] **Step 7: Commit**

```bash
git add scripts/fusion_ops/knowledge/build_index.py tests/fusion_ops/test_build_index.py
git commit -m "feat(knowledge): add build_index.py for index construction"
```

---

### Task 4: Enrich notes/ frontmatter — add missing tags and related_apis

**Files:**
- Create: `scripts/fusion_ops/knowledge/enrich_frontmatter.py`
- Modify: `docs/knowledge/notes/**/*.md` (batch update frontmatter)

This script reads each note, extracts API names from the body text (regex for `Vec::`, `Pipe::`, CamelCase API patterns), and writes `related_apis` and any missing `tags` into the frontmatter.

- [ ] **Step 1: Write enrich_frontmatter.py**

```python
# scripts/fusion_ops/knowledge/enrich_frontmatter.py
"""Batch-enrich frontmatter fields for notes that are missing related_apis/tags.

Usage:
  python scripts/fusion_ops/knowledge/enrich_frontmatter.py --notes-dir docs/knowledge/notes --dry-run
  python scripts/fusion_ops/knowledge/enrich_frontmatter.py --notes-dir docs/knowledge/notes --apply
"""

import argparse
import re
from pathlib import Path

from scripts.fusion_ops.knowledge.frontmatter import parse_note

# Patterns to extract API names from markdown body
API_PATTERNS = [
    re.compile(r'\b(Vec::\w+)'),
    re.compile(r'\b(Pipe::\w+)'),
    re.compile(r'\b(AscendC::\w+)'),
    re.compile(r'\b(DataCopy\w*)'),
    re.compile(r'\b(SetAtomicAdd|SetAtomicType|SetAtomicNone)'),
    re.compile(r'\b(Reduce(?:Sum|Max|Min|Prod)\w*)'),
    re.compile(r'\b(Cast|Muls|Adds|Abs|Exp|Ln|Sqrt|Rsqrt|Relu|Sigmoid|Tanh|Gelu)\b'),
    re.compile(r'\b(SoftMax|LayerNorm|BatchNorm|RmsNorm)\b'),
    re.compile(r'\b(EnQue|DeQue|AllocTensor|FreeTensor)\b'),
    re.compile(r'\b(SetFlag|WaitFlag|PipeBarrier|HardEvent)\b'),
    re.compile(r'\b(GetBlockIdx|GetBlockNum|GetBlockDim)\b'),
]


def extract_apis_from_body(body: str) -> list[str]:
    """Extract API names from note body text."""
    apis = set()
    for pattern in API_PATTERNS:
        apis.update(pattern.findall(body))
    return sorted(apis)


def enrich_note(path: Path, dry_run: bool = True) -> dict:
    """Enrich a single note's frontmatter. Returns change summary."""
    result = parse_note(path)
    if result is None:
        return {"path": str(path), "status": "skipped", "reason": "no frontmatter"}

    fm, body = result
    changes = {}

    # Extract and add related_apis if missing
    if not fm.get("related_apis"):
        apis = extract_apis_from_body(body)
        if apis:
            changes["related_apis"] = apis

    if not changes:
        return {"path": str(path), "status": "unchanged"}

    if not dry_run:
        _write_enriched_frontmatter(path, changes)

    return {"path": str(path), "status": "enriched", "changes": changes}


def _write_enriched_frontmatter(path: Path, changes: dict) -> None:
    """Write new frontmatter fields into the file, preserving existing content."""
    text = path.read_text(encoding="utf-8")
    parts = text.split("---", 2)
    if len(parts) < 3:
        return

    fm_section = parts[1]
    # Add new fields before the closing ---
    new_lines = []
    for key, value in changes.items():
        if isinstance(value, list):
            formatted = "[" + ", ".join(value) + "]"
            new_lines.append(f"{key}: {formatted}")
        else:
            new_lines.append(f"{key}: {value}")

    enriched_fm = fm_section.rstrip() + "\n" + "\n".join(new_lines) + "\n"
    path.write_text("---" + enriched_fm + "---" + parts[2])


def main():
    parser = argparse.ArgumentParser(description="Enrich notes frontmatter")
    parser.add_argument("--notes-dir", default="docs/knowledge/notes")
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--apply", action="store_true",
                        help="Actually write changes (overrides --dry-run)")
    args = parser.parse_args()

    dry_run = not args.apply
    notes_dir = Path(args.notes_dir)
    enriched = 0
    for md in sorted(notes_dir.rglob("*.md")):
        if md.name.startswith("_"):
            continue
        result = enrich_note(md, dry_run=dry_run)
        if result["status"] == "enriched":
            enriched += 1
            if dry_run:
                print(f"[dry-run] Would enrich: {result['path']}")
                for k, v in result.get("changes", {}).items():
                    print(f"  + {k}: {v}")

    mode = "dry-run" if dry_run else "applied"
    print(f"\n{mode}: {enriched} notes would be enriched")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Dry-run to review proposed changes**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/knowledge/enrich_frontmatter.py --notes-dir docs/knowledge/notes --dry-run
```

Review output to confirm API extraction looks reasonable.

- [ ] **Step 3: Apply enrichment**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/knowledge/enrich_frontmatter.py --notes-dir docs/knowledge/notes --apply
```

- [ ] **Step 4: Rebuild index and verify improvement**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/knowledge/build_index.py --notes-dir docs/knowledge/notes --output docs/knowledge/knowledge_index.json --generate-summaries --verify
```

Expected: fewer warnings than before (related_apis should now be populated for many notes).

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/knowledge/enrich_frontmatter.py docs/knowledge/notes/ docs/knowledge/knowledge_index.json
git commit -m "feat(knowledge): enrich frontmatter with related_apis, build initial index"
```

---

### Task 5: Create _pending/ directory and .gitignore for .cache/

**Files:**
- Create: `docs/knowledge/notes/_pending/.gitkeep`
- Modify: `.gitignore` (add `.cache/` entry)

- [ ] **Step 1: Create _pending directory**

```bash
mkdir -p docs/knowledge/notes/_pending
touch docs/knowledge/notes/_pending/.gitkeep
```

- [ ] **Step 2: Add .cache/ to .gitignore**

Check existing `.gitignore` and append `.cache/` if not present:

```bash
cd /mnt/workspace/code/opensource_skill && grep -q '\.cache/' .gitignore 2>/dev/null || echo '.cache/' >> .gitignore
```

- [ ] **Step 3: Commit**

```bash
git add docs/knowledge/notes/_pending/.gitkeep .gitignore
git commit -m "feat(knowledge): add _pending/ staging area and .cache/ gitignore"
```

---

## Phase 1: Smart Retrieval

### Task 6: Migrate synonym table and keyword extraction from knowledge_match.py

**Files:**
- Create: `scripts/fusion_ops/knowledge/keywords.py`
- Create: `tests/fusion_ops/test_keywords.py`
- Reference: `scripts/fusion_ops/knowledge_match.py:26-70` (SYNONYMS, expand_synonyms, STOP_WORDS)
- Reference: `scripts/fusion_ops/knowledge_match.py:125-200` (extract_from_spec, extract_from_design)

- [ ] **Step 1: Write the failing test**

```python
# tests/fusion_ops/test_keywords.py
"""Tests for keyword extraction and synonym expansion."""
from scripts.fusion_ops.knowledge.keywords import (
    expand_synonyms, extract_query_keywords, STOP_WORDS,
)

def test_expand_synonyms_basic():
    result = expand_synonyms({"fp8"})
    assert "e4m3" in result
    assert "float8" in result
    assert "fp8" in result


def test_expand_synonyms_no_match():
    result = expand_synonyms({"unknown_keyword_xyz"})
    assert result == {"unknown_keyword_xyz"}


def test_stop_words_filtered():
    assert "tensor" in STOP_WORDS
    assert "ReduceMax" not in STOP_WORDS


def test_extract_query_keywords_from_text():
    text = "This operator uses Vec::Add and DataCopy for float16 reduction"
    keywords = extract_query_keywords(text=text)
    assert "Add" in keywords or "Vec::Add" in keywords
    assert "DataCopy" in keywords
    assert "reduction" in keywords or "reduce" in keywords
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_keywords.py -v
```

- [ ] **Step 3: Write keywords.py**

Migrate `SYNONYMS`, `STOP_WORDS`, `expand_synonyms`, `_normalize_case`, `_fuzzy_match` from `knowledge_match.py`. Add `extract_query_keywords(text=None, spec_path=None, design_path=None)` that combines the extraction logic from `extract_from_spec` and `extract_from_design`.

```python
# scripts/fusion_ops/knowledge/keywords.py
"""Keyword extraction and synonym expansion for knowledge retrieval.

Migrated from scripts/fusion_ops/knowledge_match.py with the following changes:
- Combined into a single extract_query_keywords() entry point
- Added text-based extraction (not just spec/design files)
- Synonym table and stop words unchanged
"""

import json
import re
from pathlib import Path

# --- Migrated verbatim from knowledge_match.py ---

STOP_WORDS = frozenset({
    "tensor", "float", "int", "input", "output", "buffer", "data",
    "size", "shape", "kernel", "op", "operator", "compute", "process",
    "tiling", "const", "true", "false", "none", "type", "default",
    "value", "name", "mode", "num", "count", "index", "result",
})

SYNONYMS = {
    "rsqrt": ["倒数平方根", "Newton-Raphson", "reciprocal_sqrt", "Rsqrt"],
    "fp8": ["e4m3", "e5m2", "float8", "mxfp8", "fp8e4m3_t", "fp8_e4m3fn_t"],
    "reduce": ["归约", "ReduceSum", "WholeReduceSum", "累加", "ReduceMax"],
    "broadcast": ["广播", "BroadcastTo"],
    "cast": ["类型转换", "Cast", "CAST_B16_TO_B32", "CAST_B32_TO_B16", "dtype转换"],
    "tiling": ["切分", "分片", "TilingData", "tileLength", "TilingKey"],
    "contiguous": ["连续", "IgnoreContiguous", "non_contiguous"],
    "double_buffer": ["双缓冲", "TQue", "EnQue", "DeQue"],
    "norm": ["归一化", "RmsNorm", "LayerNorm", "BatchNorm"],
    "quant": ["量化", "Quantize", "MxQuant", "DynamicQuant"],
    "softmax": ["SoftMax", "LogSoftmax", "safe_softmax"],
    "mask": ["掩码", "MaskReg", "UpdateMask", "MASK_PLACEHOLDER"],
    "sync": ["同步", "SetFlag", "WaitFlag", "PipeBarrier", "HardEvent"],
    "workspace": ["工作空间", "Workspace", "GetWorkspace"],
}

# Build reverse index
_REVERSE_SYNONYMS: dict[str, set[str]] = {}
for _canonical, _aliases in SYNONYMS.items():
    _all_terms = {_canonical} | set(_aliases)
    for _term in _all_terms:
        _REVERSE_SYNONYMS.setdefault(_term.lower(), set()).update(_all_terms)


def expand_synonyms(keywords: set[str]) -> set[str]:
    """Expand a keyword set with synonyms."""
    expanded = set(keywords)
    for kw in keywords:
        matches = _REVERSE_SYNONYMS.get(kw.lower(), set())
        expanded.update(matches)
    return expanded


def _normalize_case(s: str) -> str:
    """CamelCase → snake_case for fuzzy comparison."""
    result = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', s)
    return result.lower()


# --- New: unified keyword extraction ---

_API_RE = re.compile(r'\b(?:Vec|Pipe|AscendC)::(\w+)')
_CAMEL_RE = re.compile(r'\b([A-Z][a-z]+(?:[A-Z][a-z]+)+)\b')
_DTYPE_RE = re.compile(r'\b(float16|float32|bfloat16|int8|int32|fp16|bf16|fp8|half|uint8)\b', re.I)


def extract_query_keywords(
    text: str = None,
    spec_path: Path = None,
    design_path: Path = None,
) -> set[str]:
    """Extract keywords from text, spec.json, and/or design.md.

    Returns a set of keywords suitable for search_knowledge() query construction.
    """
    keywords = set()

    if text:
        keywords.update(_extract_from_text(text))

    if spec_path and spec_path.exists():
        keywords.update(_extract_from_spec(spec_path))

    if design_path and design_path.exists():
        keywords.update(_extract_from_text(design_path.read_text()))

    # Filter stop words
    keywords = {kw for kw in keywords if kw.lower() not in STOP_WORDS}
    return keywords


def _extract_from_text(text: str) -> set[str]:
    """Extract API names, CamelCase identifiers, and dtypes from text."""
    keywords = set()
    keywords.update(_API_RE.findall(text))
    keywords.update(_CAMEL_RE.findall(text))
    keywords.update(dt.lower() for dt in _DTYPE_RE.findall(text))
    return keywords


def _extract_from_spec(spec_path: Path) -> set[str]:
    """Extract keywords from spec.json using actual schema fields:
    op_name, category, dtypes, attrs, complexity_type, reference_operators.
    """
    keywords = set()
    try:
        spec = json.loads(spec_path.read_text())
    except (json.JSONDecodeError, FileNotFoundError):
        return keywords
    # Op name
    op_name = spec.get("op_name", "")
    if op_name:
        keywords.add(op_name)
    # Category (e.g. "elementwise", "reduction")
    category = spec.get("category", "")
    if category and category.lower() not in STOP_WORDS:
        keywords.add(category)
    # Attrs
    for attr in spec.get("attrs", []):
        name = attr.get("name", "")
        if name and name.lower() not in STOP_WORDS:
            keywords.add(name)
    # Dtypes
    for dt in spec.get("dtypes", []):
        if isinstance(dt, str) and dt.lower() not in STOP_WORDS:
            keywords.add(dt)
    # Reference operators
    for ref_op in spec.get("reference_operators", []):
        if isinstance(ref_op, str):
            keywords.add(ref_op)
    # Complexity type
    ctype = spec.get("complexity_type", "")
    if ctype and ctype.lower() not in STOP_WORDS:
        keywords.add(ctype)
    return keywords
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_keywords.py -v
```

Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/knowledge/keywords.py tests/fusion_ops/test_keywords.py
git commit -m "feat(knowledge): migrate keyword extraction and synonym expansion"
```

---

### Task 7: Implement search_knowledge.py — 3-stage retrieval

**Files:**
- Create: `scripts/fusion_ops/knowledge/search_knowledge.py`
- Create: `tests/fusion_ops/test_search_knowledge.py`
- Reference: `scripts/fusion_ops/knowledge/models.py`, `scripts/fusion_ops/knowledge/keywords.py`

- [ ] **Step 1: Write the failing test for Stage 1 (structural filtering)**

```python
# tests/fusion_ops/test_search_knowledge.py
"""Tests for search_knowledge.py — 3-stage retrieval."""
import json
import tempfile
from pathlib import Path
from scripts.fusion_ops.knowledge.search_knowledge import (
    stage1_filter, stage3_expand_and_fill, SearchResult,
)
from scripts.fusion_ops.knowledge.models import KnowledgeIndex, NoteEntry, Relation

def _make_test_index() -> KnowledgeIndex:
    idx = KnowledgeIndex()
    idx.notes = {
        "pit_atomic_align": NoteEntry(
            path="notes/pitfalls/910b-membase/atomic_align.md",
            type="pitfall", platform="910b-membase",
            tags=["atomic", "Add", "alignment"],
            related_apis=["SetAtomicAdd", "Add"],
            patterns=["elementwise"],
            summary="SetAtomicAdd requires 32B output alignment on 910b",
            verified=True,
        ),
        "kc_reduction_opt": NoteEntry(
            path="notes/knowledge_cards/reduction_opt.md",
            type="knowledge_card", platform="950-regbase",
            tags=["reduction", "ReduceMax", "work_buffer"],
            related_apis=["ReduceMax", "Add"],
            patterns=["reduction"],
            summary="Reduction work_buffer allocation strategy for ascend950",
            verified=True,
        ),
        "hw_common_alignment": NoteEntry(
            path="notes/hardware/common/alignment.md",
            type="hardware", platform="common",
            tags=["alignment", "32B", "memory"],
            related_apis=[],
            patterns=[],
            summary="All DMA transfers require 32B alignment",
            verified=True,
        ),
        "pit_pending_draft": NoteEntry(
            path="notes/_pending/draft.md",
            type="pitfall", platform="950-regbase",
            tags=["draft"],
            related_apis=[],
            patterns=[],
            summary="Some unverified pitfall",
            verified=False, auto_extracted=True,
        ),
    }
    idx.relations = [
        Relation(from_id="pit_atomic_align", to_id="hw_common_alignment",
                 type="relevant_to", reason="alignment requirement"),
    ]
    return idx


def test_stage1_platform_filter():
    idx = _make_test_index()
    results = stage1_filter(idx, query_keywords={"Add"}, platform="910b-membase")
    ids = [r.note_id for r in results]
    assert "pit_atomic_align" in ids       # 910b match + tag match
    assert "hw_common_alignment" in ids    # common always included
    assert "kc_reduction_opt" not in ids   # 950 should not appear


def test_stage1_tag_matching():
    idx = _make_test_index()
    results = stage1_filter(idx, query_keywords={"ReduceMax", "work_buffer"}, platform="950-regbase")
    ids = [r.note_id for r in results]
    assert "kc_reduction_opt" in ids


def test_stage1_pending_included_but_marked():
    idx = _make_test_index()
    results = stage1_filter(idx, query_keywords={"draft"}, platform="950-regbase")
    pending = [r for r in results if r.note_id == "pit_pending_draft"]
    assert len(pending) == 1
    assert pending[0].is_pending is True
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_search_knowledge.py -v
```

- [ ] **Step 3: Write search_knowledge.py**

```python
# scripts/fusion_ops/knowledge/search_knowledge.py
"""Unified knowledge retrieval — 3-stage search.

Usage:
  python scripts/fusion_ops/knowledge/search_knowledge.py \
    --query "elementwise Add float16" \
    --platform "950-regbase" \
    --budget 4000 \
    [--filters '{"patterns": ["elementwise"]}'] \
    [--expand-hops 1] \
    [--index-path docs/knowledge/knowledge_index.json] \
    [--notes-base docs/knowledge] \
    [--sources-json output/op/knowledge/sources.json] \
    [--agent implementer] \
    [--stage step3]
"""

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from scripts.fusion_ops.knowledge.models import KnowledgeIndex, NoteEntry
from scripts.fusion_ops.knowledge.keywords import expand_synonyms


@dataclass
class SearchResult:
    """One candidate from Stage 1 filtering."""
    note_id: str
    entry: NoteEntry
    tag_overlap: int = 0      # number of matching tags/apis
    is_pending: bool = False


@dataclass
class RankedResult:
    """One result after Stage 2 reranking."""
    note_id: str
    entry: NoteEntry
    score: float = 0.0
    source: str = "direct"    # "direct" or "expand_hop"
    is_pending: bool = False


def stage1_filter(
    index: KnowledgeIndex,
    query_keywords: set[str],
    platform: str,
    filters: dict = None,
) -> list[SearchResult]:
    """Stage 1: Structural filtering from index. Zero LLM calls.

    Platform matching: exact + common. Cross-platform notes excluded.
    _pending/ notes are included but marked.
    """
    filters = filters or {}
    # Expand keywords with synonyms
    expanded_kw = expand_synonyms(query_keywords)
    expanded_lower = {kw.lower() for kw in expanded_kw}

    candidates = []
    for nid, entry in index.notes.items():
        # Platform filter: match exact platform or common
        if entry.platform not in (platform, "common"):
            continue

        # Optional type filter
        if "type" in filters and entry.type != filters["type"]:
            continue

        # Optional patterns filter
        if "patterns" in filters:
            if not set(entry.patterns) & set(filters["patterns"]):
                continue

        # Calculate tag overlap (tags + related_apis vs expanded keywords)
        entry_terms = {t.lower() for t in entry.tags + entry.related_apis}
        overlap = len(entry_terms & expanded_lower)

        # Also check if any keyword appears as substring in summary
        summary_lower = entry.summary.lower()
        summary_hits = sum(1 for kw in expanded_lower if kw in summary_lower)
        total_score = overlap + summary_hits

        if total_score == 0:
            continue

        is_pending = "/_pending/" in entry.path
        candidates.append(SearchResult(
            note_id=nid, entry=entry,
            tag_overlap=total_score, is_pending=is_pending,
        ))

    # Sort by overlap descending
    candidates.sort(key=lambda c: c.tag_overlap, reverse=True)
    return candidates


def stage2_rerank_simple(
    candidates: list[SearchResult],
    query: str,
) -> list[RankedResult]:
    """Stage 2: Simple scoring without LLM (fallback).

    For LLM reranking, see stage2_rerank_llm().
    Score = tag_overlap normalized to 0-10 scale.
    _pending/ notes get 0.5 penalty per spec §4.5.
    """
    if not candidates:
        return []

    max_overlap = max(c.tag_overlap for c in candidates)
    ranked = []
    for c in candidates:
        score = (c.tag_overlap / max_overlap) * 10 if max_overlap > 0 else 0
        if c.is_pending:
            score *= 0.5  # penalty per spec §4.5
        ranked.append(RankedResult(
            note_id=c.note_id, entry=c.entry,
            score=round(score, 1), source="direct",
            is_pending=c.is_pending,
        ))
    ranked.sort(key=lambda r: r.score, reverse=True)
    return ranked


def stage3_expand_and_fill(
    ranked: list[RankedResult],
    index: KnowledgeIndex,
    notes_base: Path,
    budget_tokens: int = 4000,
    expand_hops: int = 1,
) -> tuple[str, list[dict]]:
    """Stage 3: Relation expansion + token budget filling.

    Reads note bodies, expands 1-hop relations, fills until budget.
    Returns (assembled_markdown, sources_list).
    """
    # Build quick lookup for existing ranked note IDs
    ranked_ids = {r.note_id: r for r in ranked}

    # Expand relations
    if expand_hops > 0:
        expanded_additions = []
        for r in ranked:
            for rel in index.relations:
                neighbor_id = None
                if rel.from_id == r.note_id:
                    neighbor_id = rel.to_id
                elif rel.to_id == r.note_id:
                    neighbor_id = rel.from_id

                if neighbor_id and neighbor_id not in ranked_ids and neighbor_id in index.notes:
                    # Score: source_score * 0.6 per spec §6.2
                    expanded_score = r.score * 0.6
                    entry = index.notes[neighbor_id]
                    expanded_additions.append(RankedResult(
                        note_id=neighbor_id, entry=entry,
                        score=round(expanded_score, 1), source="expand_hop",
                        is_pending="/_pending/" in entry.path,
                    ))
                    ranked_ids[neighbor_id] = expanded_additions[-1]

        ranked = ranked + expanded_additions

    # Re-sort all by score
    ranked.sort(key=lambda r: r.score, reverse=True)

    # Fill budget
    assembled_parts = []
    sources = []
    token_count = 0

    for r in ranked:
        note_path = notes_base / r.entry.path
        if not note_path.exists():
            continue

        body = note_path.read_text(encoding="utf-8", errors="replace")
        # Strip frontmatter for injection
        if body.startswith("---"):
            parts = body.split("---", 2)
            if len(parts) >= 3:
                body = parts[2].strip()

        # Rough token estimate: chars / 3 for Chinese-heavy content
        est_tokens = len(body) // 3

        if token_count + est_tokens > budget_tokens and assembled_parts:
            break  # Budget exceeded, stop (but always include at least one)

        unverified_marker = " [unverified]" if r.is_pending else ""
        assembled_parts.append(f"<!-- source: {r.note_id} (score: {r.score}){unverified_marker} -->\n{body}")
        sources.append({
            "note_id": r.note_id,
            "score": r.score,
            "tokens": est_tokens,
            "source": r.source,
            **({"unverified": True} if r.is_pending else {}),
        })
        token_count += est_tokens

    assembled_md = "\n\n---\n\n".join(assembled_parts)
    return assembled_md, sources


def search_knowledge(
    query: str,
    platform: str,
    index: KnowledgeIndex,
    notes_base: Path,
    filters: dict = None,
    budget_tokens: int = 4000,
    expand_hops: int = 1,
) -> tuple[str, list[dict]]:
    """Full 3-stage search. Returns (markdown_context, sources_list)."""
    from scripts.fusion_ops.knowledge.keywords import extract_query_keywords

    keywords = extract_query_keywords(text=query)
    candidates = stage1_filter(index, keywords, platform, filters)
    ranked = stage2_rerank_simple(candidates, query)
    return stage3_expand_and_fill(ranked, index, notes_base, budget_tokens, expand_hops)


def main():
    parser = argparse.ArgumentParser(description="Search knowledge base")
    parser.add_argument("--query", required=True, help="Search query")
    parser.add_argument("--platform", required=True, help="950-regbase | 910b-membase")
    parser.add_argument("--filters", default="{}", help="JSON filters dict")
    parser.add_argument("--budget", type=int, default=4000, help="Token budget")
    parser.add_argument("--expand-hops", type=int, default=1, help="Relation expansion hops")
    parser.add_argument("--index-path", default="docs/knowledge/knowledge_index.json")
    parser.add_argument("--notes-base", default="docs/knowledge")
    parser.add_argument("--sources-json", default=None,
                        help="Path to append sources record (optional)")
    parser.add_argument("--agent", default=None, help="Agent name for sources tracking")
    parser.add_argument("--stage", default=None, help="Stage name for sources tracking")
    args = parser.parse_args()

    index_path = Path(args.index_path)
    if not index_path.exists():
        print(f"Error: index not found at {index_path}", file=sys.stderr)
        sys.exit(1)

    index = KnowledgeIndex.load(index_path)
    notes_base = Path(args.notes_base)
    filters = json.loads(args.filters)

    markdown, sources = search_knowledge(
        query=args.query,
        platform=args.platform,
        index=index,
        notes_base=notes_base,
        filters=filters,
        budget_tokens=args.budget,
        expand_hops=args.expand_hops,
    )

    # Output markdown to stdout
    print(markdown)

    # Append sources to file if specified
    if args.sources_json:
        sources_path = Path(args.sources_json)
        sources_path.parent.mkdir(parents=True, exist_ok=True)
        existing = []
        if sources_path.exists():
            existing = json.loads(sources_path.read_text())
        existing.append({
            "agent": args.agent,
            "stage": args.stage,
            "query": args.query,
            "results": sources,
            "total_tokens": sum(s["tokens"] for s in sources),
            "budget_tokens": args.budget,
        })
        sources_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_search_knowledge.py -v
```

Expected: 3 passed

- [ ] **Step 5: Integration test against real index**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/knowledge/search_knowledge.py \
  --query "ReduceMax reduction work_buffer ascend950" \
  --platform "950-regbase" \
  --budget 4000 \
  --index-path docs/knowledge/knowledge_index.json \
  --notes-base docs/knowledge | head -50
```

Expected: returns markdown with reduction-related knowledge cards.

- [ ] **Step 6: Commit**

```bash
git add scripts/fusion_ops/knowledge/search_knowledge.py tests/fusion_ops/test_search_knowledge.py
git commit -m "feat(knowledge): implement 3-stage search_knowledge retrieval"
```

---

### Task 8: Implement assemble.py — human-readable aggregation

**Files:**
- Create: `scripts/fusion_ops/knowledge/assemble.py`

- [ ] **Step 1: Write assemble.py**

```python
# scripts/fusion_ops/knowledge/assemble.py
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


def assemble(
    index: KnowledgeIndex,
    notes_base: Path,
    note_type: str,
    platform: str,
    pattern: str = None,
) -> str:
    """Assemble all matching notes into a single markdown document."""
    parts = []
    for nid, entry in sorted(index.notes.items()):
        if entry.type != note_type:
            continue
        if entry.platform not in (platform, "common"):
            continue
        if pattern and pattern not in entry.patterns:
            continue
        # Skip _pending/ notes for human reading
        if "/_pending/" in entry.path:
            continue

        note_path = notes_base / entry.path
        if not note_path.exists():
            continue

        body = note_path.read_text(encoding="utf-8", errors="replace")
        # Strip frontmatter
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
    parser.add_argument("--type", required=True, help="Note type to assemble")
    parser.add_argument("--platform", required=True, help="Platform filter")
    parser.add_argument("--pattern", default=None, help="Pattern filter (for knowledge_cards)")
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
```

- [ ] **Step 2: Test against real data**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/knowledge/assemble.py --type pitfall --platform 950-regbase
```

Expected: prints `Assembled → .cache/assembled_pitfall_950_regbase.md`

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/knowledge/assemble.py
git commit -m "feat(knowledge): add assemble.py for human-readable note aggregation"
```

---

### Task 9: Update workflow templates to use search_knowledge

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md`
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`

This is the critical integration task. The workflow knowledge injection sections need to change from `Read compiled/` to `search_knowledge()`.

- [ ] **Step 1: Read current workflow to identify all knowledge injection points**

```bash
cd /mnt/workspace/code/opensource_skill && grep -n "compiled\|Read.*knowledge\|knowledge_injection\|COMPILED_DIR" teams/ascendc-fusion-ops-team/references/workflows/new_operator.md | head -30
```

Identify every line that references compiled/ or knowledge injection.

- [ ] **Step 2: Update CLAUDE.md knowledge path conventions**

In `teams/ascendc-fusion-ops-team/CLAUDE.md`, replace the "知识库路径约定" section. Change from:

```
COMPILED_DIR = docs/knowledge/compiled
```

To:

```
KNOWLEDGE_INDEX = docs/knowledge/knowledge_index.json
NOTES_BASE = docs/knowledge
```

Update the knowledge injection timing section to reference `search_knowledge.py` instead of direct Read of compiled/ files.

- [ ] **Step 3: Update new_operator.md workflow**

Replace each `Read compiled/...` injection template with:

```bash
python scripts/fusion_ops/knowledge/search_knowledge.py \
  --query "{从 spec/design 提取的关键信息}" \
  --platform "{PLATFORM}" \
  --budget {BUDGET} \
  --index-path docs/knowledge/knowledge_index.json \
  --notes-base docs/knowledge \
  --sources-json output/{op_name}/knowledge/sources.json \
  --agent {AGENT_NAME} \
  --stage {STEP}
```

Save the output to `output/{op_name}/knowledge/{agent}_{stage}.md`.

Keep compiled/ references as fallback comments (to be removed in Phase 3).

- [ ] **Step 4: Verify CLAUDE.md is syntactically valid**

Read the modified CLAUDE.md to confirm no broken markdown or missing sections.

- [ ] **Step 5: Regenerate agent.md**

Per CLAUDE.md rule §12:

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/gen_agent_md.py
```

- [ ] **Step 6: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md teams/ascendc-fusion-ops-team/references/workflows/new_operator.md
git commit -m "feat(knowledge): update workflows to use search_knowledge instead of compiled/"
```

---

## Phase 2: Knowledge Reflux

### Task 10: Implement reflux.py — extract, dedupe, write

**Files:**
- Create: `scripts/fusion_ops/knowledge/reflux.py`
- Create: `tests/fusion_ops/test_reflux.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/fusion_ops/test_reflux.py
"""Tests for knowledge reflux — extraction, dedup, write."""
import json
import tempfile
from pathlib import Path
from scripts.fusion_ops.knowledge.reflux import (
    extract_candidates_from_issues,
    deduplicate_against_index,
    route_and_write,
    CandidateEntry,
)
from scripts.fusion_ops.knowledge.models import KnowledgeIndex, NoteEntry


def test_extract_from_op_issues():
    issues = [
        {
            "source": "compile_debugger",
            "severity": "blocking",
            "type": "pitfall_violation",
            "description": "DataCopy不支持int4输入，ascend950编译报错",
            "suggested_action": "改用float16再Cast",
        }
    ]
    candidates = extract_candidates_from_issues(issues, platform="950-regbase", op_name="TestOp")
    assert len(candidates) >= 1
    c = candidates[0]
    assert c.confidence in ("high", "medium", "low")
    assert c.platform == "950-regbase"


def test_deduplicate_finds_duplicate():
    idx = KnowledgeIndex()
    idx.notes = {
        "pit_datacopy_int4": NoteEntry(
            path="notes/pitfalls/950-regbase/datacopy_int4.md",
            type="pitfall", platform="950-regbase",
            tags=["DataCopy", "int4"],
            related_apis=["DataCopy"],
            summary="DataCopy does not support int4 on ascend950",
            verified=True,
        ),
    }
    candidate = CandidateEntry(
        title="DataCopy int4 not supported",
        type="pitfall",
        platform="950-regbase",
        tags=["DataCopy", "int4"],
        related_apis=["DataCopy"],
        confidence="high",
        body="DataCopy does not support int4 input on ascend950.",
        source="compile_debugger",
    )
    result = deduplicate_against_index(candidate, idx)
    assert result in ("DUPLICATE", "UPDATE")


def test_route_high_confidence_pitfall_to_notes():
    with tempfile.TemporaryDirectory() as tmpdir:
        notes_dir = Path(tmpdir) / "notes"
        notes_dir.mkdir()
        (notes_dir / "pitfalls" / "950-regbase").mkdir(parents=True)
        (notes_dir / "_pending").mkdir()

        candidate = CandidateEntry(
            title="New pitfall discovery",
            type="pitfall",
            platform="950-regbase",
            tags=["newbug"],
            related_apis=["SomeAPI"],
            confidence="high",
            body="This is a new pitfall.",
            source="compile_debugger",
        )
        path = route_and_write(candidate, notes_dir, op_name="TestOp")
        assert "_pending" not in str(path)
        assert path.exists()
        content = path.read_text()
        assert "auto_extracted: true" in content


def test_route_low_confidence_to_pending():
    with tempfile.TemporaryDirectory() as tmpdir:
        notes_dir = Path(tmpdir) / "notes"
        notes_dir.mkdir()
        (notes_dir / "_pending").mkdir()

        candidate = CandidateEntry(
            title="Maybe a pattern",
            type="knowledge_card",
            platform="950-regbase",
            tags=["pattern"],
            related_apis=[],
            confidence="low",
            body="Might be a useful pattern.",
            source="session_reflux",
        )
        path = route_and_write(candidate, notes_dir, op_name="TestOp")
        assert "_pending" in str(path)
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_reflux.py -v
```

- [ ] **Step 3: Write reflux.py**

```python
# scripts/fusion_ops/knowledge/reflux.py
"""Knowledge reflux — extract learnings from development sessions.

Usage (session-end reflux):
  python scripts/fusion_ops/knowledge/reflux.py \
    --op-dir output/CustomAdd \
    --platform 950-regbase \
    --notes-dir docs/knowledge/notes \
    --index-path docs/knowledge/knowledge_index.json

Usage (step reflux from op_issues.json):
  python scripts/fusion_ops/knowledge/reflux.py \
    --op-issues output/CustomAdd/op_issues.json \
    --platform 950-regbase \
    --notes-dir docs/knowledge/notes \
    --index-path docs/knowledge/knowledge_index.json
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

from scripts.fusion_ops.knowledge.models import KnowledgeIndex, NoteEntry, note_id_from_path
from scripts.fusion_ops.knowledge.keywords import expand_synonyms


@dataclass
class CandidateEntry:
    """A candidate knowledge entry extracted from session."""
    title: str
    type: str           # pitfall | api_behavior | pattern | convention
    platform: str
    tags: list[str] = field(default_factory=list)
    related_apis: list[str] = field(default_factory=list)
    related_notes: list[str] = field(default_factory=list)
    confidence: str = "medium"  # high | medium | low
    body: str = ""
    source: str = ""


# High confidence auto-write types (per spec §4.3)
_AUTO_WRITE_TYPES = {"pitfall", "api_behavior"}


def extract_candidates_from_issues(
    issues: list[dict],
    platform: str,
    op_name: str,
) -> list[CandidateEntry]:
    """Extract candidate knowledge entries from op_issues.json entries.

    Each issue with severity 'blocking' or type 'pitfall_violation' / 'api_issue'
    is considered a candidate.
    """
    candidates = []
    for issue in issues:
        severity = issue.get("severity", "")
        issue_type = issue.get("type", "")
        desc = issue.get("description", "")

        if not desc:
            continue

        # Determine knowledge type
        if "pitfall" in issue_type.lower():
            ktype = "pitfall"
            confidence = "high"
        elif "api" in issue_type.lower():
            ktype = "api_behavior"
            confidence = "high"
        elif severity == "blocking":
            ktype = "pitfall"
            confidence = "medium"
        else:
            ktype = "pattern"
            confidence = "low"

        # Extract API names from description
        apis = set(re.findall(r'\b([A-Z][a-z]+(?:[A-Z][a-z]+)+)\b', desc))
        apis.update(re.findall(r'\b(?:Vec|Pipe)::(\w+)', desc))

        # Build tags from description keywords
        tags = list(apis)

        candidates.append(CandidateEntry(
            title=desc[:80],
            type=ktype,
            platform=platform,
            tags=tags,
            related_apis=sorted(apis),
            confidence=confidence,
            body=desc + "\n\n" + issue.get("suggested_action", ""),
            source=issue.get("source", "unknown"),
        ))

    return candidates


def deduplicate_against_index(
    candidate: CandidateEntry,
    index: KnowledgeIndex,
) -> str:
    """Check if candidate duplicates an existing note.

    Returns: "DUPLICATE" | "UPDATE" | "NEW"
    """
    candidate_tags = {t.lower() for t in candidate.tags + candidate.related_apis}
    if not candidate_tags:
        return "NEW"

    best_overlap = 0
    best_nid = None

    for nid, entry in index.notes.items():
        if entry.platform not in (candidate.platform, "common"):
            continue
        entry_tags = {t.lower() for t in entry.tags + entry.related_apis}
        overlap = len(candidate_tags & entry_tags)
        if overlap > best_overlap:
            best_overlap = overlap
            best_nid = nid

    # Heuristic: if >=60% of candidate tags match an existing note, likely duplicate
    if best_overlap >= max(1, len(candidate_tags) * 0.6):
        return "DUPLICATE"
    elif best_overlap >= max(1, len(candidate_tags) * 0.3):
        return "UPDATE"
    else:
        return "NEW"


def route_and_write(
    candidate: CandidateEntry,
    notes_dir: Path,
    op_name: str,
) -> Path:
    """Write candidate to appropriate location based on confidence and type.

    Per spec §4.3:
    - high confidence + pitfall/api_behavior → notes/{type}/{platform}/
    - everything else → notes/_pending/
    """
    auto_write = (
        candidate.confidence == "high"
        and candidate.type in _AUTO_WRITE_TYPES
    )

    if auto_write:
        # Determine subdirectory
        type_dir = "pitfalls" if candidate.type == "pitfall" else "api"
        platform_dir = candidate.platform
        dest_dir = notes_dir / type_dir / platform_dir
    else:
        dest_dir = notes_dir / "_pending"

    dest_dir.mkdir(parents=True, exist_ok=True)

    # Generate filename from title
    slug = re.sub(r'[^a-z0-9]+', '_', candidate.title.lower())[:60].strip('_')
    filename = f"{slug}.md"
    dest_path = dest_dir / filename

    # Avoid overwriting
    counter = 1
    while dest_path.exists():
        dest_path = dest_dir / f"{slug}_{counter}.md"
        counter += 1

    # Format as note with frontmatter
    tags_str = "[" + ", ".join(candidate.tags) + "]" if candidate.tags else "[]"
    apis_str = "[" + ", ".join(candidate.related_apis) + "]" if candidate.related_apis else "[]"
    notes_str = "[" + ", ".join(candidate.related_notes) + "]" if candidate.related_notes else "[]"

    content = f"""---
type: {candidate.type}
platform: {candidate.platform}
verified: false
auto_extracted: true
source_op: {op_name}
source_session: {date.today().isoformat()}
confidence: {candidate.confidence}
tags: {tags_str}
related_apis: {apis_str}
related_notes: {notes_str}
---

## {candidate.title}

{candidate.body}

### 来源
{candidate.source}
"""
    dest_path.write_text(content)
    return dest_path


def reflux_from_issues(
    issues_path: Path,
    platform: str,
    op_name: str,
    notes_dir: Path,
    index: KnowledgeIndex,
) -> list[dict]:
    """Run reflux pipeline on op_issues.json.

    Returns list of actions taken.
    """
    issues = json.loads(issues_path.read_text())
    candidates = extract_candidates_from_issues(issues, platform, op_name)

    actions = []
    for candidate in candidates:
        decision = deduplicate_against_index(candidate, index)
        if decision == "DUPLICATE":
            actions.append({"title": candidate.title, "action": "skipped_duplicate"})
            continue
        elif decision == "UPDATE":
            # For now, write as new to _pending/ for human review
            candidate.confidence = "medium"  # Downgrade to force pending
            path = route_and_write(candidate, notes_dir, op_name)
            actions.append({"title": candidate.title, "action": "pending_update", "path": str(path)})
        else:  # NEW
            path = route_and_write(candidate, notes_dir, op_name)
            action_name = "auto_written" if "_pending" not in str(path) else "pending_review"
            actions.append({"title": candidate.title, "action": action_name, "path": str(path)})

    return actions


def main():
    parser = argparse.ArgumentParser(description="Knowledge reflux")
    parser.add_argument("--op-issues", help="Path to op_issues.json")
    parser.add_argument("--op-dir", help="Path to op output directory (for session reflux)")
    parser.add_argument("--platform", required=True)
    parser.add_argument("--op-name", default="unknown")
    parser.add_argument("--notes-dir", default="docs/knowledge/notes")
    parser.add_argument("--index-path", default="docs/knowledge/knowledge_index.json")
    args = parser.parse_args()

    notes_dir = Path(args.notes_dir)
    index_path = Path(args.index_path)

    if not index_path.exists():
        print(f"Error: index not found at {index_path}", file=sys.stderr)
        sys.exit(1)

    index = KnowledgeIndex.load(index_path)

    if args.op_issues:
        issues_path = Path(args.op_issues)
        if not issues_path.exists():
            print(f"Error: {issues_path} not found", file=sys.stderr)
            sys.exit(1)
        actions = reflux_from_issues(issues_path, args.platform, args.op_name, notes_dir, index)
    else:
        print("Error: --op-issues or --op-dir required", file=sys.stderr)
        sys.exit(1)

    for action in actions:
        print(json.dumps(action, ensure_ascii=False))

    print(f"\nReflux complete: {len(actions)} candidates processed")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_reflux.py -v
```

Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/knowledge/reflux.py tests/fusion_ops/test_reflux.py
git commit -m "feat(knowledge): implement reflux.py for knowledge extraction and dedup"
```

---

### Task 11: Add _pending/ check to session start

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md` (环境检测 section)

- [ ] **Step 1: Add _pending/ check to environment detection**

In `teams/ascendc-fusion-ops-team/CLAUDE.md`, after the CANN environment check in the 环境检测 section, add a step 4:

```markdown
4. **检查待审核知识**（`docs/knowledge/notes/_pending/`）
   - 目录中有 .md 文件 → 提醒用户："有 N 条待审核的自动提取知识，是否现在审核？"
   - 空或不存在 → 跳过
```

- [ ] **Step 2: Regenerate agent.md**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/gen_agent_md.py
```

- [ ] **Step 3: Commit**

```bash
git add teams/ascendc-fusion-ops-team/CLAUDE.md
git commit -m "feat(knowledge): add _pending/ review check to session startup"
```

---

## Phase 3: Cleanup

### Task 12: Remove compiled/ dependency and deprecate old scripts

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md` — remove all compiled/ references
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md` — remove fallback comments
- Deprecate: `scripts/fusion_ops/compile_knowledge.py` — add deprecation notice
- Deprecate: `scripts/fusion_ops/knowledge_match.py` — add deprecation notice

**Prerequisites:** Phase 1+2 verified passing per spec §13 Phase Gate criteria.

- [ ] **Step 1: Verify Phase Gate conditions**

```bash
# Check no compiled/ fallback triggers in recent logs
cd /mnt/workspace/code/opensource_skill && echo "Manual verification required:"
echo "1. search_knowledge returns relevant results for 3 test operators"
echo "2. Average injected tokens <= 60% of compiled/ size"
echo "3. reflux extracted at least 1 valid entry"
echo "4. No compiled/ fallback triggered in 2 consecutive operator dev sessions"
```

- [ ] **Step 2: Remove compiled/ references from CLAUDE.md**

Remove the `COMPILED_DIR` and `PLATFORM_SUFFIX` variable definitions. Remove all sections referencing `docs/knowledge/compiled/`. Replace with `knowledge_index.json` and `search_knowledge()` references.

- [ ] **Step 3: Remove fallback comments from workflows**

In `new_operator.md` and `kernel_direct_invoke.md`, remove any `<!-- fallback: Read compiled/... -->` comments added in Task 9.

- [ ] **Step 4: Add deprecation notice to old scripts**

Add to top of `scripts/fusion_ops/compile_knowledge.py`:

```python
# DEPRECATED: This script is replaced by scripts/fusion_ops/knowledge/build_index.py
# and scripts/fusion_ops/knowledge/assemble.py. See spec:
# docs/superpowers/specs/2026-04-08-memory-system-design.md
```

Add to top of `scripts/fusion_ops/knowledge_match.py`:

```python
# DEPRECATED: Functionality migrated to scripts/fusion_ops/knowledge/keywords.py
# and scripts/fusion_ops/knowledge/search_knowledge.py. See spec:
# docs/superpowers/specs/2026-04-08-memory-system-design.md
```

- [ ] **Step 5: Regenerate agent.md**

```bash
cd /mnt/workspace/code/opensource_skill && python scripts/fusion_ops/gen_agent_md.py
```

- [ ] **Step 6: Commit**

```bash
git add teams/ascendc-fusion-ops-team/ scripts/fusion_ops/compile_knowledge.py scripts/fusion_ops/knowledge_match.py
git commit -m "chore(knowledge): remove compiled/ dependency, deprecate old scripts"
```
