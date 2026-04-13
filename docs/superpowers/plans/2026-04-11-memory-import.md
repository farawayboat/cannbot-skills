# Memory Import Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a scan/apply import pipeline that migrates selected legacy notes into a brand-new `memory/` tree using the current three-layer memory skill.

**Architecture:** Keep the import feature inside `skills/memory/`. Add one skill-local `config.yaml`, one focused import script, and a small extension to the shared memory helpers for config/path resolution. The import script will support `scan` and `apply`: `scan` builds manifest/report artifacts without touching `memory/`, while `apply` creates a new memory tree from the manifest, then runs the existing lint/catalog steps.

**Tech Stack:** Python 3, `pytest`, `PyYAML`, standard library JSON/pathlib/dataclasses, existing `skills/memory` scripts

**Spec:** `docs/superpowers/specs/2026-04-11-memory-import-design.md`

---

## File Map

| File | Action | Responsibility |
|---|---|---|
| `docs/superpowers/plans/2026-04-11-memory-import.md` | Create | This plan |
| `skills/memory/config.yaml` | Create | Skill-local default config for `memory_root` |
| `skills/memory/SKILL.md` | Modify | Mention config and import workflow |
| `skills/memory/scripts/_memory_common.py` | Modify | Config loading + configurable memory root resolution |
| `skills/memory/scripts/memory_init.py` | Modify | Use skill config for default target path |
| `skills/memory/scripts/memory_import.py` | Create | `scan` and `apply` import workflow |
| `skills/memory/references/import.md` | Create | Import behavior, category mapping, unresolved policy |
| `tests/unit/skills/test_memory.py` | Modify | Config-driven init regression |
| `tests/unit/skills/test_memory_import.py` | Create | Import scan/apply regressions |

---

### Task 1: Add skill-local config and configurable memory root

**Files:**
- Create: `skills/memory/config.yaml`
- Modify: `skills/memory/scripts/_memory_common.py`
- Modify: `skills/memory/scripts/memory_init.py`
- Modify: `skills/memory/SKILL.md`
- Test: `tests/unit/skills/test_memory.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_memory_init_uses_skill_config_memory_root(tmp_path, monkeypatch):
    config_path = REPO_ROOT / "skills" / "memory" / "config.yaml"
    original = config_path.read_text(encoding="utf-8")
    config_path.write_text("paths:\n  memory_root: imported-memory\n", encoding="utf-8")
    try:
        result = run_ok(MEMORY_INIT, "--project-root", str(tmp_path))
        assert Path(result.stdout.strip()) == tmp_path / "imported-memory"
        assert (tmp_path / "imported-memory" / ".memory-version").exists()
    finally:
        config_path.write_text(original, encoding="utf-8")
```

- [ ] **Step 2: Run the failing test**

Run: `python3 -m pytest tests/unit/skills/test_memory.py -q -k skill_config_memory_root`
Expected: FAIL because `memory_init.py` still hardcodes `memory/`

- [ ] **Step 3: Implement the minimal config loader**

```python
# skills/memory/scripts/_memory_common.py
def load_skill_config(skill_root: Path) -> dict[str, Any]:
    config_path = skill_root / "config.yaml"
    if not config_path.exists():
        return {}
    return yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}


def resolve_memory_root(project_root: Path, explicit_memory_root: str | None = None) -> Path:
    if explicit_memory_root:
        return (project_root / explicit_memory_root).resolve() if not Path(explicit_memory_root).is_absolute() else Path(explicit_memory_root)
    config = load_skill_config(Path(__file__).resolve().parents[1])
    configured = config.get("paths", {}).get("memory_root", "memory")
    return (project_root / configured).resolve()
```

```python
# skills/memory/scripts/memory_init.py
memory_root = resolve_memory_root(Path(args.project_root).resolve(), args.memory_root)
```

- [ ] **Step 4: Re-run the focused test**

Run: `python3 -m pytest tests/unit/skills/test_memory.py -q -k skill_config_memory_root`
Expected: PASS

---

### Task 2: Build `scan` import manifest generation

**Files:**
- Create: `skills/memory/scripts/memory_import.py`
- Create: `tests/unit/skills/test_memory_import.py`
- Reference: `docs/superpowers/specs/2026-04-11-memory-import-design.md`

- [ ] **Step 1: Write the failing scan tests**

```python
def test_memory_import_scan_generates_manifest_and_reports(tmp_path):
    project_root = tmp_path / "project"
    legacy_root = project_root / "legacy"
    write_legacy_fixture(legacy_root)

    result = run_cli(
        MEMORY_IMPORT,
        "scan",
        "--project-root", str(project_root),
        "--legacy-notes-root", str(legacy_root),
        "--import-output-root", "output/memory-import",
        "--include-categories", "api,api_reference,hardware,conventions,pitfalls",
    )

    out_root = project_root / "output" / "memory-import"
    manifest = json.loads((out_root / "import_manifest.json").read_text(encoding="utf-8"))
    unresolved = json.loads((out_root / "unresolved_refs.json").read_text(encoding="utf-8"))
    report = (out_root / "classification_report.md").read_text(encoding="utf-8")

    assert result.returncode == 0
    assert manifest["entries"]
    assert any(item["target"]["layer"] == "core" for item in manifest["entries"])
    assert any(item["target"]["type"] == "pitfall" for item in manifest["entries"])
    assert "knowledge_cards" in report
    assert unresolved["entries"]
```

```python
def test_memory_import_scan_marks_pitfall_without_core_ref_unresolved(tmp_path):
    project_root = tmp_path / "project"
    legacy_root = project_root / "legacy"
    write_unresolved_pitfall_fixture(legacy_root)

    run_ok(
        MEMORY_IMPORT,
        "scan",
        "--project-root", str(project_root),
        "--legacy-notes-root", str(legacy_root),
        "--import-output-root", "output/memory-import",
        "--include-categories", "pitfalls",
    )

    unresolved = json.loads((project_root / "output" / "memory-import" / "unresolved_refs.json").read_text(encoding="utf-8"))
    assert unresolved["entries"][0]["reason"] == "missing_core_ref"
```

- [ ] **Step 2: Run the failing scan tests**

Run: `python3 -m pytest tests/unit/skills/test_memory_import.py -q -k scan`
Expected: FAIL because `memory_import.py` does not exist yet

- [ ] **Step 3: Implement minimal scan support**

```python
# skills/memory/scripts/memory_import.py
def scan_command(args: argparse.Namespace) -> int:
    notes_root = resolve_path(args.project_root, args.legacy_notes_root)
    output_root = resolve_path(args.project_root, args.import_output_root)
    manifest, unresolved, report = build_scan_outputs(notes_root, parse_categories(args.include_categories))
    output_root.mkdir(parents=True, exist_ok=True)
    write_json(output_root / "import_manifest.json", manifest)
    write_json(output_root / "unresolved_refs.json", unresolved)
    (output_root / "classification_report.md").write_text(report, encoding="utf-8")
    print(output_root)
    return 0
```

- [ ] **Step 4: Re-run the scan tests**

Run: `python3 -m pytest tests/unit/skills/test_memory_import.py -q -k scan`
Expected: PASS

---

### Task 3: Implement `apply` to create a brand-new memory tree

**Files:**
- Modify: `skills/memory/scripts/memory_import.py`
- Test: `tests/unit/skills/test_memory_import.py`

- [ ] **Step 1: Write the failing apply tests**

```python
def test_memory_import_apply_creates_new_memory_tree_and_catalog(tmp_path):
    project_root = tmp_path / "project"
    legacy_root = project_root / "legacy"
    write_legacy_fixture(legacy_root)
    run_ok(
        MEMORY_IMPORT,
        "scan",
        "--project-root", str(project_root),
        "--legacy-notes-root", str(legacy_root),
        "--import-output-root", "output/memory-import",
        "--include-categories", "api,api_reference,hardware,conventions,pitfalls",
    )

    result = run_cli(
        MEMORY_IMPORT,
        "apply",
        "--project-root", str(project_root),
        "--import-output-root", "output/memory-import",
    )

    memory_root = project_root / "memory"
    assert result.returncode == 0
    assert (memory_root / "CATALOG.md").exists()
    assert next((memory_root / "core" / "api").glob("*.md"))
    assert next((memory_root / "experience" / "pitfalls").glob("*.md"))
```

```python
def test_memory_import_apply_fails_if_memory_root_already_exists(tmp_path):
    project_root = tmp_path / "project"
    memory_root = project_root / "memory"
    memory_root.mkdir(parents=True)
    (memory_root / "keep.txt").write_text("existing", encoding="utf-8")
    output_root = project_root / "output" / "memory-import"
    output_root.mkdir(parents=True)
    (output_root / "import_manifest.json").write_text('{"entries": []}', encoding="utf-8")

    result = run_cli(
        MEMORY_IMPORT,
        "apply",
        "--project-root", str(project_root),
        "--import-output-root", "output/memory-import",
    )
    assert result.returncode != 0
    assert "already exists" in (result.stdout + result.stderr).lower()
```

- [ ] **Step 2: Run the failing apply tests**

Run: `python3 -m pytest tests/unit/skills/test_memory_import.py -q -k apply`
Expected: FAIL because `apply` is not implemented

- [ ] **Step 3: Implement the minimal apply path**

```python
def apply_command(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).resolve()
    output_root = resolve_path(project_root, args.import_output_root)
    manifest = load_json(output_root / "import_manifest.json")
    memory_root = resolve_memory_root(project_root)
    if memory_root.exists() and any(memory_root.iterdir()):
        raise MemoryError(f"memory root already exists and is not empty: {memory_root}")
    init_memory_root(project_root, memory_root)
    write_manifest_entries(memory_root, manifest["entries"])
    run_lint(memory_root)
    write_catalog(memory_root)
    print(memory_root)
    return 0
```

- [ ] **Step 4: Re-run the apply tests**

Run: `python3 -m pytest tests/unit/skills/test_memory_import.py -q -k apply`
Expected: PASS

---

### Task 4: Cover credibility defaults and unresolved behavior end-to-end

**Files:**
- Modify: `skills/memory/scripts/memory_import.py`
- Modify: `tests/unit/skills/test_memory_import.py`
- Create: `skills/memory/references/import.md`
- Modify: `skills/memory/SKILL.md`

- [ ] **Step 1: Add failing tests for imported field defaults**

```python
def test_memory_import_apply_marks_imported_entries_unverified(tmp_path):
    memory_root = imported_memory_root(tmp_path)
    api_note = next((memory_root / "core" / "api").glob("*.md"))
    pitfall_note = next((memory_root / "experience" / "pitfalls").glob("*.md"))
    api_frontmatter, _ = parse_frontmatter(api_note)
    pitfall_frontmatter, _ = parse_frontmatter(pitfall_note)

    assert api_frontmatter["verified"] is False
    assert api_frontmatter["status"] == "draft"
    assert api_frontmatter["provenance"]["by"] == "imported"
    assert pitfall_frontmatter["verified"] is False
    assert pitfall_frontmatter["status"] == "active"
```

- [ ] **Step 2: Run the targeted test and confirm it fails**

Run: `python3 -m pytest tests/unit/skills/test_memory_import.py -q -k imported_entries_unverified`
Expected: FAIL until import frontmatter mapping is complete

- [ ] **Step 3: Implement the frontmatter mapping and docs**

```python
def build_imported_frontmatter(entry: dict[str, Any]) -> dict[str, Any]:
    if entry["target"]["layer"] == "core":
        return {
            "id": entry["target"]["id"],
            "layer": "core",
            "type": entry["target"]["type"],
            "title": entry["title"],
            "source": entry["source"],
            "created": now_timestamp(),
            "updated": now_timestamp(),
            "verified": False,
            "status": "draft",
            "provenance": entry["provenance"],
        }
```

- [ ] **Step 4: Re-run the full import test file**

Run: `python3 -m pytest tests/unit/skills/test_memory_import.py -q`
Expected: PASS

---

### Task 5: Final verification on real scripts and smoke flow

**Files:**
- Modify: `tests/unit/skills/test_memory.py` (only if a regression is found)
- Modify: `tests/unit/skills/test_memory_import.py` (only if a regression is found)

- [ ] **Step 1: Run both targeted test files**

Run: `python3 -m pytest tests/unit/skills/test_memory.py tests/unit/skills/test_memory_import.py -q`
Expected: PASS

- [ ] **Step 2: Run a smoke import workflow**

Run: `tmpdir=$(mktemp -d) && mkdir -p "$tmpdir/project/docs/knowledge/notes/api/950-regbase" "$tmpdir/project/docs/knowledge/notes/pitfalls/950-regbase" && printf '%s\n' '---' 'type: api' 'platform: 950-regbase' 'sdk_source: "$INCLUDE_DIR/basic_api/kernel_tpipe.h:158"' 'verified: true' 'tags: [api]' 'note_id: api_A1' '---' '' '# A1' > "$tmpdir/project/docs/knowledge/notes/api/950-regbase/A1.md" && printf '%s\n' '---' 'type: pitfall' 'platform: 950-regbase' 'verified: true' 'tags: [pitfall]' 'related_apis: [A1]' 'note_id: pit_demo' '---' '' '# Demo Pitfall' > "$tmpdir/project/docs/knowledge/notes/pitfalls/950-regbase/pit_demo.md" && python3 skills/memory/scripts/memory_import.py scan --project-root "$tmpdir/project" --legacy-notes-root docs/knowledge/notes --import-output-root output/memory-import --include-categories api,pitfalls && python3 skills/memory/scripts/memory_import.py apply --project-root "$tmpdir/project" --import-output-root output/memory-import`
Expected: exit 0 and `"$tmpdir/project/memory/CATALOG.md"` exists

- [ ] **Step 3: Verify changed files**

Run: `git status --short skills/memory tests/unit/skills docs/superpowers/plans docs/superpowers/specs`
Expected: only the new import-related files plus any pre-existing unrelated user changes
