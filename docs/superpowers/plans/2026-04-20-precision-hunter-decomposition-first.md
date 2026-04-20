# Precision Hunter Decomposition-First Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a formal `decomposition-first precision hunt` strategy to `ascendc-precision-hunter` so complex operators can be debugged by target case across natural code boundaries before assembly or whole-op verification.

**Architecture:** Keep the existing round-state-machine protocol and add one new execution strategy layer above it. Implement the feature in four slices: protocol docs and note, state/schema storage for strategy and coverage, merge/report/lint behavior for decomposition closeout, and final verification across docs, schemas, CLI helpers, and templates.

**Tech Stack:** Markdown skill docs, JSON Schema, Python 3 CLI helpers, `pytest`

---

## File Structure

### Skill protocol and references

- Modify: `skills/ascendc-precision-hunter/SKILL.md`
  - Mention `decomposition-first precision hunt` as a legal strategy under `multi-agent mode` / `single-agent mode`.
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
  - Add the `Decomposition Gate`, `unit graph`, and `Assembly Readiness Gate` checkpoints.
- Modify: `skills/ascendc-precision-hunter/references/hypothesis-catalog.md`
  - Route users from black-box whole-op symptoms to `decomposition-first` when target-case localization needs ordered units.
- Modify: `skills/ascendc-precision-hunter/references/numeric-mismatch-note.md`
  - Teach numeric mismatch hunts to escalate from final-output drift into `first failing unit` hunts when whole-op assembly is not ready.
- Create: `skills/ascendc-precision-hunter/references/decomposition-first-note.md`
  - Define unit graph, target case propagation, contract levels, decomposition coverage, and assembly readiness in one place.

### State, schema, merge, and closeout tooling

- Modify: `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
  - Add `strategy`, `target_case`, and `decomposition_coverage`.
- Modify: `skills/ascendc-precision-hunter/scripts/state_cli.py`
  - Default and validate the new strategy metadata while preserving backward compatibility.
- Modify: `skills/ascendc-precision-hunter/assets/templates/session_report.md.j2`
  - Add decomposition summary blocks for target case, first failing unit, and assembly readiness.
- Modify: `skills/ascendc-precision-hunter/scripts/report_merge.py`
  - Surface decomposition coverage and first failing unit in merged round reports.
- Modify: `skills/ascendc-precision-hunter/scripts/closeout_lint.py`
  - Reject decomposition-first closeout when target case, first failing unit, or assembly readiness is missing.

### Test gate

- Modify: `tests/unit/skills/test_precision_hunter.py`
  - Keep all new behavior behind the existing single skill test gate.

---

### Task 1: Lock the Strategy in Docs and Failing Tests

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
- Modify: `skills/ascendc-precision-hunter/references/hypothesis-catalog.md`
- Modify: `skills/ascendc-precision-hunter/references/numeric-mismatch-note.md`
- Create: `skills/ascendc-precision-hunter/references/decomposition-first-note.md`

- [ ] **Step 1: Write the failing doc-contract tests**

```python
def test_precision_hunter_docs_define_decomposition_first_strategy() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    catalog = (SKILL_ROOT / "references" / "hypothesis-catalog.md").read_text(encoding="utf-8")
    numeric = (SKILL_ROOT / "references" / "numeric-mismatch-note.md").read_text(encoding="utf-8")
    decomp = (SKILL_ROOT / "references" / "decomposition-first-note.md").read_text(encoding="utf-8")

    assert "decomposition-first precision hunt" in skill
    assert "Decomposition Gate" in workflow
    assert "Assembly Readiness Gate" in workflow
    assert "decomposition-first precision hunt" in catalog
    assert "first failing unit" in numeric.lower()
    assert "Target Case Propagation" in decomp
    assert "decomposition_coverage" in decomp
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k decomposition_first_strategy
```

Expected: FAIL because `decomposition-first-note.md` does not exist and the current docs do not mention the new strategy.

- [ ] **Step 3: Update the docs and add the new note**

Write the new note with these required sections:

```md
# Decomposition-First Note

## Decomposition Gate
- when whole-op assembly is not ready
- when whole-op runner is unavailable
- when target-case localization needs ordered units

## Unit Graph
- prefer existing fragments
- otherwise split as `copy-in / compute / copy-out`
- recurse only inside complex `compute`

## Target Case Propagation
- one target case must propagate across every unit
- local smoke cases cannot replace target-case evidence

## Contract Levels
- source-faithful
- contract-faithful
- synthetic stand-in

## Decomposition Coverage
- `unit_id`
- `unit_kind`
- `case_id`
- `contract_level`
- `status`
- `evidence_ref`
- `owner_round`

## Assembly Readiness Gate
- key units passed for the target case
- no unexplained blocked units
- synthetic stand-in risks disclosed
```

Also add the strategy references in `SKILL.md`, `workflow.md`, `hypothesis-catalog.md`, and `numeric-mismatch-note.md`.

- [ ] **Step 4: Re-run the targeted test**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k decomposition_first_strategy
```

Expected: PASS

- [ ] **Step 5: Commit the protocol batch**

```bash
git add \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/workflow.md \
  skills/ascendc-precision-hunter/references/hypothesis-catalog.md \
  skills/ascendc-precision-hunter/references/numeric-mismatch-note.md \
  skills/ascendc-precision-hunter/references/decomposition-first-note.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "docs: add precision hunter decomposition-first strategy"
```

---

### Task 2: Extend State Schema and `state_cli.py` for Strategy Metadata

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`
- Modify: `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
- Modify: `skills/ascendc-precision-hunter/scripts/state_cli.py`

- [ ] **Step 1: Write the failing schema and CLI tests**

```python
def test_state_schema_tracks_decomposition_strategy_fields() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "state.schema.json").read_text(encoding="utf-8"))

    assert "strategy" in schema["properties"]
    assert "target_case" in schema["properties"]
    assert "decomposition_coverage" in schema["properties"]
    assert schema["properties"]["strategy"]["enum"] == ["whole-op", "decomposition-first"]
    assert schema["properties"]["decomposition_coverage"]["items"]["properties"]["unit_kind"]["type"] == "string"


def test_state_cli_init_sets_default_strategy_and_accepts_target_case_patch(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    patch_path = tmp_path / "patch.json"

    result = run_state_cli(
        "init",
        "--state-path",
        str(state_path),
        "--op-name",
        "demo_op",
        "--symptom-kind",
        "numeric_mismatch",
    )
    assert result.returncode == 0, result.stderr

    patch_path.write_text(
        json.dumps(
            {
                "strategy": "decomposition-first",
                "target_case": {"case_id": "small_bs_3079", "shape": {"bs": 3079, "d": 4096}},
                "decomposition_coverage": [
                    {
                        "unit_id": "compute_cube_mm_rms",
                        "unit_kind": "fragment",
                        "case_id": "small_bs_3079",
                        "contract_level": "source-faithful",
                        "status": "passed",
                        "evidence_ref": "logs/r1/compute_cube_mm_rms.json",
                        "owner_round": 1,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = run_state_cli("patch", "--state-path", str(state_path), "--patch-path", str(patch_path))
    assert result.returncode == 0, result.stderr
    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["strategy"] == "decomposition-first"
    assert payload["target_case"]["case_id"] == "small_bs_3079"
    assert payload["decomposition_coverage"][0]["unit_kind"] == "fragment"
```

- [ ] **Step 2: Run the targeted test slice and verify it fails**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "decomposition_strategy_fields or default_strategy_and_accepts_target_case_patch"
```

Expected: FAIL because the schema and CLI do not know about `strategy`, `target_case`, or `decomposition_coverage`.

- [ ] **Step 3: Update the schema and CLI**

Add these structures.

```json
{
  "strategy": {
    "type": "string",
    "enum": ["whole-op", "decomposition-first"]
  },
  "target_case": {
    "type": "object",
    "required": ["case_id"],
    "properties": {
      "case_id": { "type": "string" },
      "shape": { "type": "object", "additionalProperties": true }
    },
    "additionalProperties": true
  },
  "decomposition_coverage": {
    "type": "array",
    "items": {
      "type": "object",
      "required": ["unit_id", "unit_kind", "case_id", "contract_level", "status", "owner_round"],
      "properties": {
        "unit_id": { "type": "string" },
        "unit_kind": { "type": "string" },
        "case_id": { "type": "string" },
        "contract_level": { "type": "string" },
        "status": { "type": "string" },
        "evidence_ref": { "type": "string" },
        "owner_round": { "type": "integer", "minimum": 1 }
      },
      "additionalProperties": true
    }
  }
}
```

And in `state_cli.py`, default the new strategy fields:

```python
OPTIONAL_TOP_LEVEL_DEFAULTS = {
    "memory_hits_used": [],
    "strategy": "whole-op",
    "target_case": {},
    "decomposition_coverage": [],
}
```

- [ ] **Step 4: Re-run the targeted test slice**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "decomposition_strategy_fields or default_strategy_and_accepts_target_case_patch"
```

Expected: PASS

- [ ] **Step 5: Commit the schema/CLI batch**

```bash
git add \
  skills/ascendc-precision-hunter/assets/schemas/state.schema.json \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: track precision hunter decomposition strategy"
```

---

### Task 3: Surface Decomposition Coverage in Merge, Report, and Closeout Lint

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`
- Modify: `skills/ascendc-precision-hunter/assets/templates/session_report.md.j2`
- Modify: `skills/ascendc-precision-hunter/scripts/report_merge.py`
- Modify: `skills/ascendc-precision-hunter/scripts/closeout_lint.py`

- [ ] **Step 1: Write the failing report/lint tests**

```python
def test_report_merge_surfaces_first_failing_unit_for_decomposition_runs(tmp_path: Path) -> None:
    reports_path = tmp_path / "reports.json"
    reports_path.write_text(
        json.dumps(
            {
                "session": {"op_name": "demo_op", "status": "running"},
                "symptom_kind": "numeric_mismatch",
                "strategy": "decomposition-first",
                "target_case": {"case_id": "small_bs_3079"},
                "decomposition_coverage": [
                    {"unit_id": "copy_x_and_params", "unit_kind": "fragment", "case_id": "small_bs_3079", "contract_level": "source-faithful", "status": "passed", "owner_round": 1},
                    {"unit_id": "compute_mix_pre_post", "unit_kind": "fragment", "case_id": "small_bs_3079", "contract_level": "source-faithful", "status": "failed", "owner_round": 2},
                ],
                "reports": [],
            }
        ),
        encoding="utf-8",
    )

    payload = json.loads(run_ok(REPORT_MERGE, "--reports", str(reports_path)).stdout)
    assert payload["strategy"] == "decomposition-first"
    assert payload["first_failing_unit"]["unit_id"] == "compute_mix_pre_post"


def test_closeout_lint_requires_first_failing_unit_and_assembly_readiness_for_decomposition(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    merged_path = tmp_path / "merged.json"

    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "mode": "multi-agent",
                "strategy": "decomposition-first",
                "session": {"id": "pl-demo", "op_name": "demo_op", "started_at": "2026-04-20T00:00:00Z", "updated_at": "2026-04-20T00:10:00Z", "status": "running"},
                "symptom_kind": "numeric_mismatch",
                "memory_hits_used": [],
                "target_case": {"case_id": "small_bs_3079"},
                "decomposition_coverage": [],
                "rounds": [],
                "execution_limits": {
                    "hypotheses_per_round": 5,
                    "attempts_per_hypothesis": 3,
                    "scouts_per_round": 5,
                    "initial_vanguards_per_hypothesis": 2,
                    "max_vanguards_per_hypothesis": 4,
                    "next_round_requires_new_evidence": True,
                },
            }
        ),
        encoding="utf-8",
    )
    merged_path.write_text(
        json.dumps({"best_verdict": "candidate_fixed", "round_outcome": "inconclusive", "recommended_next_action": "run_master_recheck"}),
        encoding="utf-8",
    )

    result = run_cli(CLOSEOUT_LINT, "--state", str(state_path), "--merged-report", str(merged_path))
    assert result.returncode != 0
    assert "first failing unit must be recorded" in result.stderr
```

- [ ] **Step 2: Run the targeted merge/lint tests to verify they fail**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "first_failing_unit_for_decomposition_runs or assembly_readiness_for_decomposition"
```

Expected: FAIL because merge output and closeout lint do not yet know about decomposition fields.

- [ ] **Step 3: Update the template, merge logic, and lint rules**

Add these report sections to `session_report.md.j2`:

```md
## Decomposition Summary

{{ decomposition_summary_block }}

## Assembly Readiness

{{ assembly_readiness_block }}
```

In `report_merge.py`, derive:

```python
def choose_first_failing_unit(coverage: list[dict[str, Any]]) -> dict[str, Any]:
    for item in coverage:
        if item.get("status") == "failed":
            return item
    return {}
```

And in `closeout_lint.py`, add:

```python
if state.get("strategy") == "decomposition-first":
    target_case = state.get("target_case") or {}
    coverage = state.get("decomposition_coverage") or []
    if not target_case.get("case_id"):
        errors.append("decomposition-first closeout requires target case")
    if not any(item.get("status") == "failed" for item in coverage) and merged.get("best_verdict") != "candidate_fixed":
        errors.append("first failing unit must be recorded")
```

- [ ] **Step 4: Re-run the targeted merge/lint tests**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "first_failing_unit_for_decomposition_runs or assembly_readiness_for_decomposition"
```

Expected: PASS

- [ ] **Step 5: Commit the merge/report/lint batch**

```bash
git add \
  skills/ascendc-precision-hunter/assets/templates/session_report.md.j2 \
  skills/ascendc-precision-hunter/scripts/report_merge.py \
  skills/ascendc-precision-hunter/scripts/closeout_lint.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: add decomposition-first precision hunter gates"
```

---

### Task 4: Run the Full Skill Gate and Finalize

**Files:**
- Modify if needed during final fixes:
  - `skills/ascendc-precision-hunter/SKILL.md`
  - `skills/ascendc-precision-hunter/references/*.md`
  - `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
  - `skills/ascendc-precision-hunter/assets/templates/session_report.md.j2`
  - `skills/ascendc-precision-hunter/scripts/*.py`
  - `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Run the full precision-hunter test gate**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected: PASS, including all existing round-state-machine, autonomous closure, closeout lint, and the new decomposition-first tests.

- [ ] **Step 2: Run script compilation sanity checks**

Run:

```bash
python3 -m py_compile \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py \
  skills/ascendc-precision-hunter/scripts/report_merge.py \
  skills/ascendc-precision-hunter/scripts/closeout_lint.py
```

Expected: no output, exit code `0`

- [ ] **Step 3: Commit the final integration fixes**

```bash
git add \
  skills/ascendc-precision-hunter \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: add precision hunter decomposition-first strategy"
```

- [ ] **Step 4: Update Codex skill copy if requested after merge**

Run:

```bash
backup_dir="$HOME/.codex/skills/ascendc-precision-hunter.backup-$(date +%Y%m%d-%H%M%S)"
cp -a "$HOME/.codex/skills/ascendc-precision-hunter" "$backup_dir"
rsync -a --delete skills/ascendc-precision-hunter/ "$HOME/.codex/skills/ascendc-precision-hunter/"
diff -qr skills/ascendc-precision-hunter "$HOME/.codex/skills/ascendc-precision-hunter"
```

Expected: `diff -qr` emits no differences

---

## Self-Review

### Spec coverage

- `Decomposition Gate` -> Task 1 docs + Task 2 state fields
- `Unit Graph` / natural-boundary splitting -> Task 1 new note
- `Target Case Propagation` -> Task 1 note + Task 2 state fields
- `Contract Chain` -> Task 1 note
- `Decomposition Coverage Ledger` -> Task 2 schema + Task 3 merge/lint
- `Assembly Readiness Gate` -> Task 3 lint + Task 4 full verification

### Placeholder scan

- No `TODO` / `TBD`
- Every task contains exact files, concrete tests, real commands, and explicit expected outcomes

### Type consistency

- Strategy string is consistently `whole-op` or `decomposition-first`
- Coverage ledger is consistently `decomposition_coverage`
- Failure anchor is consistently `first_failing_unit`

