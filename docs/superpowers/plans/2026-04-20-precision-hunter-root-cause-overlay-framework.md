# Precision Hunter Root-Cause Overlay Framework Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the first phase of the `root-cause overlay framework` to `ascendc-precision-hunter` so the skill can activate an `addressing-offset overlay` after `Scout Burst` and require `ADDR-*` hypothesis coverage when boundary-shaped evidence appears.

**Architecture:** Keep the existing symptom routing intact and add the overlay framework as a second-layer protocol. Phase 1 only wires the framework plus the first concrete overlay (`addressing-offset`), updates the relevant notes and workflow entry points, and adds tests that lock the new trigger language and hypothesis catalog entries.

**Tech Stack:** Markdown references in `skills/ascendc-precision-hunter/`, Python tests in `tests/unit/skills/test_precision_hunter.py`

---

### Task 1: Add the Root-Cause Overlay Framework References

**Files:**
- Create: `skills/ascendc-precision-hunter/references/addressing-offset-note.md`
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
- Modify: `skills/ascendc-precision-hunter/references/hypothesis-catalog.md`

- [ ] **Step 1: Write the failing reference test**

```python
def test_precision_hunter_docs_define_root_cause_overlay_framework() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    catalog = (SKILL_ROOT / "references" / "hypothesis-catalog.md").read_text(encoding="utf-8")
    overlay = (SKILL_ROOT / "references" / "addressing-offset-note.md").read_text(encoding="utf-8")

    assert "root-cause overlay" in skill.lower()
    assert "overlay trigger check" in workflow.lower()
    assert "cross-cutting root-cause overlays" in catalog.lower()
    assert "ADDR-1" in overlay
    assert "addressing-offset overlay" in overlay
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run: `python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k root_cause_overlay_framework`
Expected: FAIL because the new note and framework wording do not exist yet.

- [ ] **Step 3: Add the new reference note**

Write `skills/ascendc-precision-hunter/references/addressing-offset-note.md` with these sections:

```md
# Addressing-Offset Note

## Purpose
- Use this overlay when scout evidence suggests boundary-shaped drift, shifted regions, tail-only corruption, neighboring-region corruption, or scale-dependent failure.

## Overlay Triggers
- first wrong region starts at a boundary
- only tail region fails
- block 0 passes and later blocks fail
- output looks shifted or written into the wrong window
- neighboring region or sibling output is polluted
- aligned case passes and non-aligned case fails

## Default Hypothesis Templates
- `ADDR-1` base / slot mismatch
- `ADDR-2` bytes-vs-elements mismatch
- `ADDR-3` block / tile / loop offset mismatch
- `ADDR-4` tail valid-count mismatch
- `ADDR-5` copy-out destination offset mismatch
- `ADDR-6` alias / overlap corruption

## Default Observation Priorities
- identify the first shifted or zeroed region
- verify the intended write window start
- verify the valid-count / copy span
- check neighboring region pollution
```

- [ ] **Step 4: Wire the framework entry points**

Update the docs with these minimum additions:

```md
<!-- SKILL.md -->
- After `Scout Burst`, run an `overlay trigger check` before finalizing hypotheses.
- If a root-cause overlay is activated, the hypothesis set must include at least one template from that overlay family.

<!-- workflow.md -->
4.5. `Overlay Trigger Check`
- check scout evidence for cross-cutting overlays
- activate `addressing-offset overlay` when boundary-shaped or shifted-region evidence appears
- require at least one `ADDR-*` hypothesis before dispatch

<!-- hypothesis-catalog.md -->
## Cross-Cutting Root-Cause Overlays
- `addressing-offset overlay` -> [Addressing-Offset Note](addressing-offset-note.md)
```

- [ ] **Step 5: Re-run the targeted test**

Run: `python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k root_cause_overlay_framework`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/workflow.md \
  skills/ascendc-precision-hunter/references/hypothesis-catalog.md \
  skills/ascendc-precision-hunter/references/addressing-offset-note.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "docs: add precision hunter overlay framework entry points"
```

---

### Task 2: Add Addressing Trigger Hooks to Symptom Notes

**Files:**
- Modify: `skills/ascendc-precision-hunter/references/numeric-mismatch-note.md`
- Modify: `skills/ascendc-precision-hunter/references/all-zero-output-note.md`
- Modify: `skills/ascendc-precision-hunter/references/aic-error-note.md`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing symptom-hook test**

```python
def test_precision_hunter_symptom_notes_hook_addressing_overlay() -> None:
    numeric = (SKILL_ROOT / "references" / "numeric-mismatch-note.md").read_text(encoding="utf-8")
    all_zero = (SKILL_ROOT / "references" / "all-zero-output-note.md").read_text(encoding="utf-8")
    aic = (SKILL_ROOT / "references" / "aic-error-note.md").read_text(encoding="utf-8")

    assert "addressing-offset overlay" in numeric
    assert "boundary" in numeric.lower()
    assert "addressing-offset overlay" in all_zero
    assert "partial-zero" in all_zero.lower()
    assert "addressing-offset overlay" in aic
    assert "tail" in aic.lower() or "boundary" in aic.lower()
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run: `python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k symptom_notes_hook_addressing_overlay`
Expected: FAIL because the notes do not yet contain the overlay trigger language.

- [ ] **Step 3: Update the three symptom notes**

Use these exact guidance additions:

```md
<!-- numeric-mismatch-note.md -->
- When the mismatch is boundary-shaped, tail-only, shifted, or scale-dependent, activate the `addressing-offset overlay` before finalizing hypotheses.

<!-- all-zero-output-note.md -->
- If the output is only partially zero, or if signal disappears only after a boundary, reclassify to `numeric_mismatch` or `mixed`, then check whether the `addressing-offset overlay` should be activated.

<!-- aic-error-note.md -->
- If the crash is tail-shaped, boundary-shaped, or tied to a specific block/tile transition, activate the `addressing-offset overlay`.
```

- [ ] **Step 4: Re-run the targeted test**

Run: `python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k symptom_notes_hook_addressing_overlay`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/references/numeric-mismatch-note.md \
  skills/ascendc-precision-hunter/references/all-zero-output-note.md \
  skills/ascendc-precision-hunter/references/aic-error-note.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "docs: hook addressing overlay into symptom notes"
```

---

### Task 3: Add Addressing Overlay Hypothesis Catalog Coverage

**Files:**
- Modify: `skills/ascendc-precision-hunter/references/hypothesis-catalog.md`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing catalog test**

```python
def test_precision_hunter_catalog_lists_addr_templates() -> None:
    catalog = (SKILL_ROOT / "references" / "hypothesis-catalog.md").read_text(encoding="utf-8")

    assert "ADDR-1" in catalog
    assert "ADDR-2" in catalog
    assert "ADDR-3" in catalog
    assert "ADDR-4" in catalog
    assert "ADDR-5" in catalog
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run: `python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k catalog_lists_addr_templates`
Expected: FAIL because the catalog does not list the `ADDR-*` family yet.

- [ ] **Step 3: Extend the catalog**

Append this block:

```md
### `addressing-offset overlay`
- `ADDR-1` base / slot mismatch
- `ADDR-2` bytes-vs-elements mismatch
- `ADDR-3` block / tile / loop offset mismatch
- `ADDR-4` tail valid-count mismatch
- `ADDR-5` copy-out destination offset mismatch
- `ADDR-6` alias / overlap corruption
```

- [ ] **Step 4: Re-run the targeted test**

Run: `python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k catalog_lists_addr_templates`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/references/hypothesis-catalog.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "docs: add addressing overlay hypothesis templates"
```

---

### Task 4: Run the Full Precision Hunter Gate

**Files:**
- Verify only:
  - `skills/ascendc-precision-hunter/**`
  - `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Run the full unit test gate**

Run: `python3 -m pytest -q tests/unit/skills/test_precision_hunter.py`
Expected: PASS with all tests green.

- [ ] **Step 2: Run syntax verification**

Run:

```bash
python3 -m py_compile \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py \
  skills/ascendc-precision-hunter/scripts/report_merge.py \
  skills/ascendc-precision-hunter/scripts/closeout_lint.py \
  skills/ascendc-precision-hunter/scripts/recheck_runner.py \
  skills/ascendc-precision-hunter/scripts/workspace_helper.py
```

Expected: exit code `0`

- [ ] **Step 3: Commit the final integration batch if needed**

```bash
git add skills/ascendc-precision-hunter tests/unit/skills/test_precision_hunter.py
git commit -m "docs: add precision hunter addressing overlay"
```

- [ ] **Step 4: Record follow-up scope**

Leave explicit follow-up notes for the next phase:
- `sync-ordering overlay`
- `ub-layout-lifetime overlay`
- `tiling-contract overlay`

These should reuse the same overlay framework rather than inventing a new routing model.
