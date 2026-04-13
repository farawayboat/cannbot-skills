# Three-Layer Memory Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the Phase 1 `memory` skill with a fixed three-layer memory layout, four CLI scripts, basic templates, and `CATALOG.md` rebuild/lint workflows defined in the spec.

**Architecture:** Keep all Phase 1 implementation local to `skills/memory/`. The four public scripts stay at `skills/memory/scripts/`, while shared parsing, taxonomy, wikilink, and catalog helpers live in one internal helper module in the same directory. Tests exercise the real CLIs against temporary `memory/` projects so the spec is verified end-to-end instead of only by unit-level helpers.

**Tech Stack:** Python 3, `pytest`, `PyYAML`, markdown templates, existing repo shell skill validators

**Spec:** `docs/superpowers/specs/2026-04-11-three-layer-memory-skill-design.md`

---

## File Map

| File | Action | Responsibility |
|---|---|---|
| `docs/superpowers/plans/2026-04-11-three-layer-memory.md` | Create | This plan |
| `tests/unit/skills/test_memory.py` | Create | CLI-first regression coverage for Phase 1 |
| `skills/memory/SKILL.md` | Create | Skill entrypoint and user workflow |
| `skills/memory/references/frontmatter.md` | Create | Field contract |
| `skills/memory/references/wikilinks.md` | Create | Wikilink rules |
| `skills/memory/references/layering.md` | Create | L1/L2 decision rules |
| `skills/memory/references/writing.md` | Create | Entry writing guidance |
| `skills/memory/templates/core/api.md` | Create | Core API body skeleton |
| `skills/memory/templates/core/hardware.md` | Create | Core hardware body skeleton |
| `skills/memory/templates/core/concept.md` | Create | Core concept body skeleton |
| `skills/memory/templates/core/convention.md` | Create | Core convention body skeleton |
| `skills/memory/templates/experience/pitfall.md` | Create | Experience pitfall body skeleton |
| `skills/memory/templates/experience/pattern.md` | Create | Experience pattern body skeleton |
| `skills/memory/templates/experience/recipe.md` | Create | Experience recipe body skeleton |
| `skills/memory/templates/experience/decision.md` | Create | Experience decision body skeleton |
| `skills/memory/scripts/_memory_common.py` | Create | Shared taxonomy, parsing, rendering, lint helpers |
| `skills/memory/scripts/memory_init.py` | Create | Initialize `memory/` with fixed taxonomy and `CATALOG.md` |
| `skills/memory/scripts/memory_new.py` | Create | Create L1/L2 entries from templates and refresh `CATALOG.md` |
| `skills/memory/scripts/memory_lint.py` | Create | Frontmatter, refs, status, and duplicate validation |
| `skills/memory/scripts/memory_rebuild_catalog.py` | Create | Rebuild mechanical `CATALOG.md` summary |

---

### Task 1: Lock the CLI contract with failing tests

**Files:**
- Create: `tests/unit/skills/test_memory.py`

- [ ] **Step 1: Write failing tests for initialization and entry creation**

```python
def test_memory_init_creates_fixed_taxonomy(tmp_path):
    result = run_cli(MEMORY_INIT, "--project-root", str(tmp_path))
    assert result.returncode == 0
    memory_root = tmp_path / "memory"
    assert (memory_root / "CATALOG.md").exists()
    assert (memory_root / ".memory-version").exists()
    assert (memory_root / "core" / "api" / ".gitkeep").exists()
    assert (memory_root / "experience" / "pitfalls" / ".gitkeep").exists()


def test_memory_new_creates_core_entry_and_updates_catalog(tmp_path):
    run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
    memory_root = tmp_path / "memory"
    result = run_cli(
        MEMORY_NEW,
        "--memory-root", str(memory_root),
        "--layer", "core",
        "--type", "api",
        "--title", "DataCopy API spec",
        "--source", "$ASCEND_HOME_PATH/include/datacopy.h",
        "--tags", "dma,copy",
    )
    assert result.returncode == 0
    created_path = Path(result.stdout.strip().splitlines()[-1])
    assert created_path == memory_root / "core" / "api" / "datacopy-api-spec.md"
    assert "[[core/api/datacopy-api-spec]]" in (memory_root / "CATALOG.md").read_text(encoding="utf-8")


def test_memory_new_rejects_experience_without_existing_core_ref(tmp_path):
    run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
    memory_root = tmp_path / "memory"
    result = run_cli(
        MEMORY_NEW,
        "--memory-root", str(memory_root),
        "--layer", "experience",
        "--type", "pitfall",
        "--title", "DataCopy alignment failure",
        "--refs", "core/api/missing-core",
        "--evidence", "logs/compile.txt",
        "--provenance-by", "agent",
        "--agent-name", "compile-debugger",
        "--session", "sess_demo",
        "--confidence", "high",
    )
    assert result.returncode != 0
    assert "core ref" in result.stderr.lower()
```

- [ ] **Step 2: Run the test file and confirm it fails for the missing implementation**

Run: `pytest tests/unit/skills/test_memory.py -q`
Expected: FAIL with missing `skills/memory/scripts/*.py`

- [ ] **Step 3: Implement the minimal creation path**

```python
# skills/memory/scripts/_memory_common.py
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


def slugify(title: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return re.sub(r"-{2,}", "-", text) or "entry"
```

```python
# skills/memory/scripts/memory_init.py
def main() -> int:
    project_root = Path(args.project_root).resolve()
    memory_root = project_root / "memory"
    for relative_dir in INIT_DIRS:
        target = memory_root / relative_dir
        target.mkdir(parents=True, exist_ok=True)
        (target / ".gitkeep").touch(exist_ok=True)
    write_version_file(memory_root)
    rebuild_catalog(memory_root)
    return 0
```

```python
# skills/memory/scripts/memory_new.py
def main() -> int:
    payload = build_entry_payload(args)
    target_path = compute_target_path(memory_root, payload)
    target_path.write_text(render_entry(payload), encoding="utf-8")
    rebuild_catalog(memory_root)
    print(target_path)
    return 0
```

- [ ] **Step 4: Re-run the focused tests**

Run: `pytest tests/unit/skills/test_memory.py -q -k 'init or creates_core_entry or rejects_experience'`
Expected: PASS

---

### Task 2: Lock lint and `CATALOG.md` behavior before expanding the implementation

**Files:**
- Modify: `tests/unit/skills/test_memory.py`
- Create: `skills/memory/scripts/memory_lint.py`
- Create: `skills/memory/scripts/memory_rebuild_catalog.py`

- [ ] **Step 1: Add failing tests for lint errors, warnings, and catalog summaries**

```python
def test_memory_lint_reports_invalid_refs_and_superseded_rules(tmp_path):
    memory_root = seeded_memory_root(tmp_path)
    broken = memory_root / "experience" / "pitfalls" / "2026-04-11-bad-link.md"
    broken.write_text(BROKEN_ENTRY, encoding="utf-8")
    result = run_cli(MEMORY_LINT, "--memory-root", str(memory_root))
    assert result.returncode == 1
    assert "superseded_by" in result.stdout
    assert "broken wikilink" in result.stdout.lower()


def test_memory_lint_warns_for_unreferenced_core(tmp_path):
    memory_root = seeded_memory_root(tmp_path)
    result = run_cli(MEMORY_LINT, "--memory-root", str(memory_root))
    assert result.returncode == 0
    assert "warning" in result.stdout.lower()
    assert "not referenced by any experience entry" in result.stdout.lower()


def test_memory_rebuild_catalog_groups_by_layer_and_type(tmp_path):
    memory_root = seeded_memory_root(tmp_path)
    result = run_cli(MEMORY_REBUILD, "--memory-root", str(memory_root))
    assert result.returncode == 0
    catalog = (memory_root / "CATALOG.md").read_text(encoding="utf-8")
    assert "## Core Knowledge" in catalog
    assert "### api" in catalog
    assert "## Experience Memory" in catalog
    assert "Recent additions (7d)" in catalog
```

- [ ] **Step 2: Run the expanded test file and confirm the new assertions fail first**

Run: `pytest tests/unit/skills/test_memory.py -q -k 'lint or catalog'`
Expected: FAIL because linting and catalog summaries are incomplete

- [ ] **Step 3: Implement lint and catalog generation against the spec hard constraints**

```python
# skills/memory/scripts/memory_lint.py
def validate_entry(entry: MemoryEntry, index: dict[str, MemoryEntry]) -> list[Issue]:
    issues = []
    if entry.id != entry.relative_path_no_suffix:
        issues.append(error(entry.path, "id does not match file path"))
    if entry.layer == "experience" and not any(ref.startswith("core/") for ref in entry.refs):
        issues.append(error(entry.path, "experience refs must include at least one core entry"))
    if entry.status == "superseded" and not entry.superseded_by:
        issues.append(error(entry.path, "superseded_by is required when status is superseded"))
    return issues
```

```python
# skills/memory/scripts/memory_rebuild_catalog.py
def build_catalog(entries: list[MemoryEntry]) -> str:
    return "\n".join([
        "# Memory Catalog",
        "",
        "## Statistics",
        f"- Core entries: {core_count}",
        f"- Experience entries: {experience_count}",
        f"- Recent additions (7d): {recent_count}",
        "",
        render_group("Core Knowledge", core_entries),
        render_group("Experience Memory", experience_entries),
    ]) + "\n"
```

- [ ] **Step 4: Re-run the lint/catalog tests**

Run: `pytest tests/unit/skills/test_memory.py -q -k 'lint or catalog'`
Expected: PASS

---

### Task 3: Add the skill-facing docs, references, and templates

**Files:**
- Create: `skills/memory/SKILL.md`
- Create: `skills/memory/references/frontmatter.md`
- Create: `skills/memory/references/wikilinks.md`
- Create: `skills/memory/references/layering.md`
- Create: `skills/memory/references/writing.md`
- Create: `skills/memory/templates/core/*.md`
- Create: `skills/memory/templates/experience/*.md`

- [ ] **Step 1: Write the skill entrypoint and references with the v1 workflow**

```markdown
---
name: memory
description: 使用于开发、调试和知识沉淀场景，帮助 Agent 在项目中初始化、维护和验证三层 memory wiki。
---

# Memory Wiki

1. 查询：先 `Grep memory/`，再按需读 `memory/CATALOG.md`
2. 写入：先查重，再优先编辑已有条目
3. 新建：仅在无合适条目时运行 `python skills/memory/scripts/memory_new.py ...`
4. 验证：运行 `memory_lint.py`
5. 目录重建：运行 `memory_rebuild_catalog.py`
```

- [ ] **Step 2: Write the templates with separate core/experience bodies**

```markdown
## Why It Matters

- What stable fact this note captures

## Source Evidence

- Primary source: {{source}}

## Related Notes

- Add `[[core/...]]` or `[[experience/...]]` links here
```

```markdown
## Symptom

- What failed or what pattern was observed

## Root Cause / Insight

- Explain the finding and cite `refs`

## Evidence

- Keep concrete logs, commands, or output paths

## Follow-up

- Optional next action or replacement note
```

- [ ] **Step 3: Run the repo skill validators**

Run: `bash tests/unit/skills/test-structure.sh`
Expected: PASS

Run: `bash tests/unit/skills/test-content.sh`
Expected: PASS

---

### Task 4: Run the full Phase 1 verification and smoke flow

**Files:**
- Modify: `tests/unit/skills/test_memory.py` (only if verification reveals a missing regression)

- [ ] **Step 1: Run the full targeted Python regression suite**

Run: `pytest tests/unit/skills/test_memory.py -q`
Expected: PASS

- [ ] **Step 2: Run a real smoke workflow in a temporary project**

Run: `tmpdir=$(mktemp -d) && python skills/memory/scripts/memory_init.py --project-root "$tmpdir" && python skills/memory/scripts/memory_new.py --memory-root "$tmpdir/memory" --layer core --type api --title "DataCopy API spec" --source "CANN API Ref" && python skills/memory/scripts/memory_new.py --memory-root "$tmpdir/memory" --layer experience --type pitfall --title "DataCopy alignment failure" --refs core/api/datacopy-api-spec --evidence logs/compile.txt --provenance-by agent --agent-name compile-debugger --session sess_demo --confidence high && python skills/memory/scripts/memory_lint.py --memory-root "$tmpdir/memory" && python skills/memory/scripts/memory_rebuild_catalog.py --memory-root "$tmpdir/memory"`
Expected: all commands exit 0 and `"$tmpdir/memory/CATALOG.md"` contains both entries

- [ ] **Step 3: Verify final changed files**

Run: `git status --short`
Expected: only the new Phase 1 files plus any pre-existing unrelated user changes
