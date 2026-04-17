# Precision Hunter Reference Note Refactor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor `ascendc-precision-hunter` references into a clearer protocol-vs-scenario structure, with four dedicated scenario notes: `aic-error`, `hang-timeout`, `all-zero-output`, and `numeric-mismatch`.

**Architecture:** Keep protocol documents (`workflow`, `runtime-modes`, `subagent-contract`, `recheck-rules`, `memory-schema`, `escalation-protocol`) as-is conceptually, but move scenario-specific guidance out of generic references into dedicated `*-note.md` files. Promote `observation-note.md` as the only canonical observation reference, retire the legacy `observation-playbook.md` filename, slim `hypothesis-catalog.md` into a symptom-to-note index, and add explicit test coverage for the new note topology and all-zero debugging examples.

**Tech Stack:** Markdown skill docs, pytest skill tests, repo-local documentation references.

---

## File Map

**Create:**
- `skills/ascendc-precision-hunter/references/observation-note.md`
- `skills/ascendc-precision-hunter/references/aic-error-note.md`
- `skills/ascendc-precision-hunter/references/hang-timeout-note.md`
- `skills/ascendc-precision-hunter/references/all-zero-output-note.md`
- `skills/ascendc-precision-hunter/references/numeric-mismatch-note.md`

**Modify:**
- `skills/ascendc-precision-hunter/SKILL.md`
- `skills/ascendc-precision-hunter/references/hypothesis-catalog.md`
- `tests/unit/skills/test_precision_hunter.py`

**Delete:**
- `skills/ascendc-precision-hunter/references/observation-playbook.md` (legacy name to delete)

**Primary verification:**
- `python3 -m pytest -q tests/unit/skills/test_precision_hunter.py`

---

### Task 1: Lock the New Reference Topology with Failing Tests

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing topology assertions**

Add or update the reference existence test so it expects the new note set and treats `observation-playbook.md` only as a legacy path that must disappear.

```python
def test_precision_hunter_reference_and_asset_files_exist() -> None:
    expected = [
        SKILL_ROOT / "references" / "workflow.md",
        SKILL_ROOT / "references" / "runtime-modes.md",
        SKILL_ROOT / "references" / "subagent-contract.md",
        SKILL_ROOT / "references" / "recheck-rules.md",
        SKILL_ROOT / "references" / "memory-schema.md",
        SKILL_ROOT / "references" / "escalation-protocol.md",
        SKILL_ROOT / "references" / "hypothesis-catalog.md",
        SKILL_ROOT / "references" / "observation-note.md",
        SKILL_ROOT / "references" / "aic-error-note.md",
        SKILL_ROOT / "references" / "hang-timeout-note.md",
        SKILL_ROOT / "references" / "all-zero-output-note.md",
        SKILL_ROOT / "references" / "numeric-mismatch-note.md",
        SKILL_ROOT / "assets" / "schemas" / "state.schema.json",
        SKILL_ROOT / "assets" / "schemas" / "hypothesis.schema.json",
        SKILL_ROOT / "assets" / "schemas" / "subagent_report.schema.json",
        SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2",
        SKILL_ROOT / "assets" / "templates" / "session_report.md.j2",
    ]
    missing = [str(path.relative_to(REPO_ROOT)) for path in expected if not path.exists()]
    assert missing == []
    assert not (SKILL_ROOT / "references" / "observation-playbook.md").exists()
```

- [ ] **Step 2: Add SKILL reference-link assertions**

Extend the metadata test so the skill root must reference the new note files.

```python
def test_precision_hunter_skill_metadata_and_links_exist() -> None:
    frontmatter, body = parse_frontmatter(SKILL_ROOT / "SKILL.md")

    assert frontmatter["name"] == "ascendc-precision-hunter"
    assert "AIC error" in frontmatter["description"]
    assert "references/observation-note.md" in body
    assert "references/aic-error-note.md" in body
    assert "references/hang-timeout-note.md" in body
    assert "references/all-zero-output-note.md" in body
    assert "references/numeric-mismatch-note.md" in body
```

- [ ] **Step 3: Run the unit test to verify RED**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected: FAIL because the new note files and links do not exist yet.

- [ ] **Step 4: Commit the failing-test checkpoint**

```bash
git add tests/unit/skills/test_precision_hunter.py
git commit -m "test: require precision hunter scenario notes"
```

---

### Task 2: Replace the Legacy Observation Playbook Name with a Neutral Observation Note

**Files:**
- Create: `skills/ascendc-precision-hunter/references/observation-note.md`
- Delete: `skills/ascendc-precision-hunter/references/observation-playbook.md`
- Modify: `skills/ascendc-precision-hunter/SKILL.md`

- [ ] **Step 1: Write the new observation note**

Create `references/observation-note.md` with only cross-scenario observation mechanics.

```md
# Observation Note

## First-Line Checks

- Use `PRINTF/printf` to confirm control flow and scalar values.
- Use `DumpTensor` to inspect tensor segments when scalar prints are not enough.
- Use `GetValue/SetValue` to mirror a few key values into a debug buffer.

## Narrowing Techniques

- Binary-search comment out suspect blocks.
- Insert early returns to isolate the failing stage.
- Add checkpoint copyouts between stages.

## Guidance

Start light, then increase observability only as needed. Prefer the smallest observation that can confirm or reject the current hypothesis.
Each hypothesis observation plan should be written as an ordered checklist:

- first observation to take
- expected signal if the hypothesis is correct
- fallback observation if the signal is missing or contradictory
```

- [ ] **Step 2: Update SKILL references from the legacy playbook name to the canonical note**

Edit `skills/ascendc-precision-hunter/SKILL.md` so the References section swaps the legacy observation link to:

```md
- [Observation Note](references/observation-note.md)
```

Do not add the four scenario-note links in this task; they land with the actual scenario note files in Task 3.
Also update any inline mention of the legacy `observation-playbook.md` path to `observation-note.md`.

- [ ] **Step 3: Remove the legacy file**

Delete:

```bash
rm skills/ascendc-precision-hunter/references/observation-playbook.md
```

- [ ] **Step 4: Run the unit test to verify the topology is still RED for missing scenario notes**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected: FAIL only because the four scenario notes do not exist yet.

- [ ] **Step 5: Commit**

```bash
git add skills/ascendc-precision-hunter/SKILL.md \
        skills/ascendc-precision-hunter/references/observation-note.md \
        skills/ascendc-precision-hunter/references/observation-playbook.md
git commit -m "docs: rename precision hunter observation reference"
```

---

### Task 3: Add the Four Dedicated Scenario Notes and Re-scope the Hypothesis Catalog

**Files:**
- Create: `skills/ascendc-precision-hunter/references/aic-error-note.md`
- Create: `skills/ascendc-precision-hunter/references/hang-timeout-note.md`
- Create: `skills/ascendc-precision-hunter/references/all-zero-output-note.md`
- Create: `skills/ascendc-precision-hunter/references/numeric-mismatch-note.md`
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/hypothesis-catalog.md`

- [ ] **Step 0: Add the scenario-note links to `SKILL.md`**

Extend the References section so it points at the four scenario notes once they exist:

```md
- [AIC Error Note](references/aic-error-note.md)
- [Hang Timeout Note](references/hang-timeout-note.md)
- [All-Zero Output Note](references/all-zero-output-note.md)
- [Numeric Mismatch Note](references/numeric-mismatch-note.md)
```

- [ ] **Step 1: Create the AIC error note**

```md
# AIC Error Note

## Symptom Signature

- `AIC error`
- invalid access / unsupported operation / fault during kernel execution

## Common Root-Cause Buckets

- out-of-bounds or misaligned access
- invalid GM/UB address derivation
- unsupported instruction or dtype combination
- tiling-derived loop bounds that overrun valid data
- pipe/queue misuse that corrupts access order

## Default Localization Order

1. Confirm the failing stage and exact runtime message.
2. Check launch arguments, tiling fields, and loop bounds.
3. Add the smallest control-flow / scalar observation that can confirm the first illegal access point.
4. Escalate to tensor-level observation only after the first scalar signal is stable.
```

- [ ] **Step 2: Create the hang/timeout note**

```md
# Hang Timeout Note

## Symptom Signature

- launch succeeds but the host never reaches the expected completion point
- `after_launch` appears but `after_sync` or later checkpoints never arrive

## Common Root-Cause Buckets

- pipe or queue deadlock
- event or tail contract mismatch
- missing dequeue / free / barrier pair
- kernel never exits a loop
- runtime launch contract mismatch that leaves the kernel waiting forever

## Default Localization Order

1. Add host-side checkpoints around launch and sync.
2. Confirm whether the kernel really started.
3. Use binary-search early returns to isolate the first stage that never completes.
4. Inspect queue balance and tail/event handling before changing math logic.
```

- [ ] **Step 3: Create the numeric mismatch note**

```md
# Numeric Mismatch Note

## Symptom Signature

- outputs are not all zero, but differ from golden
- a specific intermediate or final tensor drifts, saturates, or misaligns

## Common Root-Cause Buckets

- layout or tail handling mismatch
- copy offset or stride bug
- dtype conversion or precision-loss bug
- reduction / accumulation order bug
- partially correct pipeline with one intermediate overwritten or skipped

## Default Localization Order

1. Confirm the first tensor that diverges from golden.
2. Compare shape, layout, and tail assumptions before rewriting arithmetic.
3. Use scalar checks for summary values, then tensor observation for the first divergent segment.
4. Recheck unseen cases before claiming a confirmed numeric fix.
```

- [ ] **Step 4: Create the all-zero output note**

Use this structure as the initial skeleton:

```md
# All-Zero Output Note

## Symptom Signature

- output tensor is all zero
- run may succeed, but final bins or host-visible outputs are all zero

## Common Root-Cause Buckets

- input never actually arrived in the kernel
- dataflow broke between copy-in and compute
- compute ran but output never got written back
- kernel never really started
- tiling or bounds reduced the effective loop count to zero

## Default Localization Order

1. Confirm whether the kernel really launched and reached the expected stage.
2. Check whether non-zero input is visible at the first read point.
3. Identify the first stage where non-zero data becomes zero.
4. Separate write-back failure from compute failure before changing arithmetic logic.
```

- [ ] **Step 5: Turn `hypothesis-catalog.md` into a symptom-to-note index**

Replace the current generic hypothesis list with a short index:

```md
# Hypothesis Catalog

Use up to three hypotheses per round. Pick mutually distinct root-cause theories.

## Scenario Notes

- `AIC error` -> `references/aic-error-note.md`
- `hang_timeout` -> `references/hang-timeout-note.md`
- `no_output` with all-zero results -> `references/all-zero-output-note.md`
- `numeric_mismatch` -> `references/numeric-mismatch-note.md`

## Cross-Cutting Rule

Each hypothesis should name:

- the first observation
- the expected signal
- the fallback observation if the first signal is absent
```

- [ ] **Step 6: Run the unit test to verify GREEN on the note topology**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected: PASS on the topology and SKILL-link checks. If later tasks add content assertions, this run may still fail for missing all-zero examples.

- [ ] **Step 7: Commit**

```bash
git add skills/ascendc-precision-hunter/references/aic-error-note.md \
        skills/ascendc-precision-hunter/references/hang-timeout-note.md \
        skills/ascendc-precision-hunter/references/all-zero-output-note.md \
        skills/ascendc-precision-hunter/references/numeric-mismatch-note.md \
        skills/ascendc-precision-hunter/references/hypothesis-catalog.md
git commit -m "docs: add precision hunter scenario notes"
```

---

### Task 4: Add All-Zero Localization Content with Real `printf` / `DumpTensor` / `GetValue-SetValue` Examples

**Files:**
- Modify: `skills/ascendc-precision-hunter/references/all-zero-output-note.md`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Add test coverage for the all-zero note content**

Add a test that checks the note includes the required root-cause buckets and observation APIs.

```python
def test_precision_hunter_all_zero_note_covers_debug_paths() -> None:
    note = (SKILL_ROOT / "references" / "all-zero-output-note.md").read_text(encoding="utf-8")

    assert "input never actually arrived" in note
    assert "dataflow broke" in note
    assert "output never got written back" in note
    assert "kernel never really started" in note
    assert "effective loop count to zero" in note
    assert "PRINTF/printf" in note
    assert "DumpTensor" in note
    assert "GetValue/SetValue" in note
```

- [ ] **Step 2: Add a second test for concrete code examples**

```python
def test_precision_hunter_all_zero_note_includes_debug_code_examples() -> None:
    note = (SKILL_ROOT / "references" / "all-zero-output-note.md").read_text(encoding="utf-8")

    assert "AscendC::PRINTF" in note
    assert "DumpTensor(" in note
    assert "ReinterpretCast<uint32_t>()" in note
    assert "SetGlobalBuffer" in note
    assert "SetValue(" in note
    assert "GetValue(" in note
```

- [ ] **Step 3: Run the unit test to verify RED**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected: FAIL because `all-zero-output-note.md` does not yet contain the required details and examples.

- [ ] **Step 4: Fill in the all-zero note with the actual localization guidance**

Expand `all-zero-output-note.md` with these sections:

```md
## Observation Ladder

1. First confirm the kernel really started.
2. Then confirm the first input read point is non-zero.
3. Then locate the first stage where data becomes zero.
4. Finally confirm whether write-back happened.

## Preferred Tools

- Start with `PRINTF/printf` for control flow and scalar checkpoints.
- Add `DumpTensor` when tensor slices need inspection.
- If `printf` / `DumpTensor` are unavailable or unreliable, mirror key values into GM with `GetValue/SetValue`.
```

Add these code examples directly into the note:

```cpp
AscendC::PRINTF("[dbg] enter Compute, block=%u\n", AscendC::GetBlockIdx());

LocalTensor<uint32_t> xDbg = xLocal.ReinterpretCast<uint32_t>();
AscendC::PRINTF("[dbg] xLocal[0]=0x%x\n", xDbg.GetValue(0));

DumpTensor(xLocal, 101, 8);
```

```cpp
if (GetBlockIdx() == 0) {
    GlobalTensor<uint32_t> dbg;
    dbg.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>(debugOut), 16);

    GlobalTensor<uint32_t> inDbg;
    inDbg.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>(x), 4);

    dbg.SetValue(0, 0xA11E0001);
    dbg.SetValue(1, inDbg.GetValue(0));
    dbg.SetValue(2, inDbg.GetValue(1));
    return;
}
```

```cpp
PipeBarrier<PIPE_MTE2>();

if (GetBlockIdx() == 0) {
    LocalTensor<uint32_t> ubDbg = xLocal.ReinterpretCast<uint32_t>();
    GlobalTensor<uint32_t> dbg;
    dbg.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>(debugOut), 16);

    dbg.SetValue(0, 0xA11E0002);
    dbg.SetValue(1, ubDbg.GetValue(0));
    dbg.SetValue(2, ubDbg.GetValue(1));
    dbg.SetValue(3, ubDbg.GetValue(2));
    dbg.SetValue(4, ubDbg.GetValue(3));
    return;
}
```

Also add a short interpretation table:

```md
| Signal | Likely Meaning |
|---|---|
| input GM already zero | host/input prep issue |
| input GM non-zero, UB zero after CopyIn | copy-in / address / tiling issue |
| UB non-zero, compute result zero | compute-stage logic issue |
| compute result non-zero, final output zero | copy-out / write-back / fetch issue |
| no debug marker at all | kernel did not really start, or the guarded path never ran |
```

In the note footer, cite the internal references used to justify the examples:

- `skills/ascendc-precision-verify/references/debug_code_templates.md`
- `docs/knowledge/notes/api/950-regbase/GetValue.md`
- `docs/knowledge/notes/api/950-regbase/SetValue.md`

- [ ] **Step 5: Run the unit test to verify GREEN**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add skills/ascendc-precision-hunter/references/all-zero-output-note.md \
        tests/unit/skills/test_precision_hunter.py
git commit -m "docs: add all-zero localization note"
```

---

### Task 5: Final Consistency Sweep for the Refactored Reference Layout

**Files:**
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/*.md`
- Test: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Search for stale legacy naming**

Run:

```bash
rg -n "observation-playbook|playbook" skills/ascendc-precision-hunter tests/unit/skills/test_precision_hunter.py
```

Expected: no result pointing to the deleted canonical file.

- [ ] **Step 2: Search for missing scenario-note links**

Run:

```bash
rg -n "aic-error-note|hang-timeout-note|all-zero-output-note|numeric-mismatch-note" \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/hypothesis-catalog.md \
  tests/unit/skills/test_precision_hunter.py
```

Expected: all four note names appear in the skill and the tests.

- [ ] **Step 3: Run the final test suite**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected:

```text
36+ passed
```

or a higher pass count if new tests were added.

- [ ] **Step 4: Commit the final sweep**

```bash
git add skills/ascendc-precision-hunter/SKILL.md \
        skills/ascendc-precision-hunter/references \
        tests/unit/skills/test_precision_hunter.py
git commit -m "docs: refactor precision hunter references into scenario notes"
```

---

## Self-Review

- Spec coverage: this plan covers the requested four scenario-specific notes, the naming shift from `playbook` to `note`, the all-zero debugging guidance with real examples, and test coverage for the new topology.
- Placeholder scan: no `TODO` / `TBD` placeholders remain; each task names exact files, commands, and expected outcomes.
- Type consistency: all file names and note names are consistent across tasks (`aic-error-note`, `hang-timeout-note`, `all-zero-output-note`, `numeric-mismatch-note`, `observation-note`).
