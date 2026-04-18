# Precision Hunter Round State Machine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade `ascendc-precision-hunter` from a linear diagnosis protocol into a round-based state machine with `Scout Burst` (`斥候：猎鹰`), wave-based `Hypothesis Push` (`前锋：猎犬`), explicit reclassification, and mandatory patch+verify closure.

**Architecture:** Keep the existing skill layout and CLI-first test strategy. Implement the redesign in three layers: protocol docs and tests first, then schema/template changes, then script wiring (`state_cli.py`, `render_subagent_prompt.py`, `report_merge.py`) so the data model, prompts, and merged reports all enforce the same round lifecycle.

**Tech Stack:** Markdown skill docs, JSON Schema, Python 3 CLI helpers, `pytest`

---

## File Structure

### Skill protocol and references

- Modify: `skills/ascendc-precision-hunter/SKILL.md`
  - Make `multi-agent mode` explicitly start with `Scout Burst`, target `3-5` mutually exclusive hypotheses, and forbid root-cause-only closeout.
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
  - Convert the numbered loop into the explicit round state machine with `classify -> scout -> reclassify? -> hypotheses -> attempt -> verify -> round outcome`.
- Modify: `skills/ascendc-precision-hunter/references/runtime-modes.md`
  - Clarify that `multi-agent mode` requires scout evidence and round closure, while `single-agent mode` remains a degraded fallback.
- Modify: `skills/ascendc-precision-hunter/references/hypothesis-catalog.md`
  - Promote it to a symptom-to-note index plus scout gate / reclassification gate summary.
- Modify:
  - `skills/ascendc-precision-hunter/references/aic-error-note.md`
  - `skills/ascendc-precision-hunter/references/hang-timeout-note.md`
  - `skills/ascendc-precision-hunter/references/all-zero-output-note.md`
  - `skills/ascendc-precision-hunter/references/numeric-mismatch-note.md`
  - Add `Typical Attempt Shapes` and `Typical Verify Expectations`, and align `Pre-Dispatch Scout` / `Reclassification Triggers` with the new round model.
- Modify: `skills/ascendc-precision-hunter/references/subagent-contract.md`
  - Describe `斥候：猎鹰` vs `前锋：猎犬`, round fields, and the “attempt + verify” obligation for vanguards.

### Schema, prompt, and report assets

- Modify: `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
  - Add round-state-machine fields and expand execution limits for scouts and vanguards.
- Modify: `skills/ascendc-precision-hunter/assets/schemas/subagent_report.schema.json`
  - Add `agent_role`, `round_index`, `attempt_verify_result`, `round_recommendation`.
- Modify: `skills/ascendc-precision-hunter/assets/templates/subagent_prompt.md.j2`
  - Render different mission wording for `scout_falcon` and `vanguard_hound`.
- Modify: `skills/ascendc-precision-hunter/assets/templates/session_report.md.j2`
  - Add round-oriented summary sections: scout summary, reclassification history, attempt/verify matrix, next-round gate.

### Script wiring

- Modify: `skills/ascendc-precision-hunter/scripts/state_cli.py`
  - Expand execution-limit defaults, validate structured round entries, and preserve round ledger semantics.
- Modify: `skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py`
  - Render role-specific prompt blocks and require scout/hound-specific payload fields.
- Modify: `skills/ascendc-precision-hunter/scripts/report_merge.py`
  - Merge scout and vanguard reports separately, emit `round_outcome`, `scout_summary`, `symptom_reclassification`, `next_round_gate`.
- Leave unchanged unless tests force it: `skills/ascendc-precision-hunter/scripts/recheck_runner.py`
  - The redesign changes closeout semantics around it, not the command itself.
- Leave unchanged: `skills/ascendc-precision-hunter/scripts/workspace_helper.py`
  - Existing `round_id` + `hypothesis_id` naming is sufficient for scout/vanguard workspaces.

### Test entry point

- Modify: `tests/unit/skills/test_precision_hunter.py`
  - Keep the skill on one main gate and add focused red/green tests for docs, schemas, templates, and CLI helpers.

---

### Task 1: Lock the Round State Machine in Docs and Failing Tests

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
- Modify: `skills/ascendc-precision-hunter/references/runtime-modes.md`
- Modify: `skills/ascendc-precision-hunter/references/hypothesis-catalog.md`
- Modify: `skills/ascendc-precision-hunter/references/subagent-contract.md`
- Modify:
  - `skills/ascendc-precision-hunter/references/aic-error-note.md`
  - `skills/ascendc-precision-hunter/references/hang-timeout-note.md`
  - `skills/ascendc-precision-hunter/references/all-zero-output-note.md`
  - `skills/ascendc-precision-hunter/references/numeric-mismatch-note.md`

- [ ] **Step 1: Write failing doc-contract tests for scout burst, wave-based pursuit, and round closure**

```python
def test_precision_hunter_docs_require_round_state_machine_and_two_wave_pursuit() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    contract = (SKILL_ROOT / "references" / "subagent-contract.md").read_text(encoding="utf-8")

    assert "Scout Burst" in skill
    assert "斥候：猎鹰" in skill
    assert "前锋：猎犬" in skill
    assert "3-5 mutually exclusive hypotheses" in workflow
    assert "two-wave pursuit" in workflow.lower()
    assert "attempt + verify" in contract
    assert "root-cause-only closeout" in workflow.lower()


def test_precision_hunter_scenario_notes_define_attempt_and_verify_sections() -> None:
    for name in (
        "aic-error-note.md",
        "hang-timeout-note.md",
        "all-zero-output-note.md",
        "numeric-mismatch-note.md",
    ):
        text = (SKILL_ROOT / "references" / name).read_text(encoding="utf-8")
        assert "## Pre-Dispatch Scout" in text
        assert "## Reclassification Triggers" in text
        assert "## Typical Attempt Shapes" in text
        assert "## Typical Verify Expectations" in text
```

- [ ] **Step 2: Run the targeted test slice and verify it fails on the old wording**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "round_state_machine_and_two_wave_pursuit or scenario_notes_define_attempt_and_verify_sections"
```

Expected: FAIL because current docs still say `1-3` hypotheses, do not mention `Scout Burst`, and do not define `Typical Attempt Shapes` / `Typical Verify Expectations`.

- [ ] **Step 3: Update the protocol docs and scenario notes**

Apply the doc edits described below.

```md
# SKILL.md
- Default execution is `multi-agent mode`: the master must first complete one `Scout Burst`.
- `Scout Burst` uses `3-5` `斥候：猎鹰`.
- Build `3-5` mutually exclusive hypotheses when evidence still supports them.
- `Hypothesis Push` uses `前锋：猎犬` in two waves.
- A round is incomplete until it reaches `attempt_patch -> verify -> round_outcome`.

# workflow.md
1. Restore or initialize `state.json`.
2. Classify the symptom.
3. Read relevant memory.
4. Record memory hits used.
5. Run a `Scout Burst`.
6. Reclassify if scout evidence contradicts the symptom.
7. Build `3-5` mutually exclusive hypotheses.
8. Prepare isolated workspaces for each active scout or hypothesis item.
9. Dispatch first-wave `前锋：猎犬`.
10. Require one real attempt and one verify per surviving hypothesis.
11. Merge reports into `round_outcome`.
12. Re-enter the loop if verify fails or reclassification is required.
13. Run clean recheck before any `confirmed_*` closeout.

# scenario notes
## Typical Attempt Shapes
- minimal instrumentation change
- smallest plausible code patch
- launch/contract/scaffold correction

## Typical Verify Expectations
- exact command or evidence class expected after the attempt
- what must be seen before the hypothesis can survive into the next wave
```

- [ ] **Step 4: Re-run the targeted doc test slice**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "round_state_machine_and_two_wave_pursuit or scenario_notes_define_attempt_and_verify_sections"
```

Expected: PASS

- [ ] **Step 5: Commit the protocol-first batch**

```bash
git add \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/workflow.md \
  skills/ascendc-precision-hunter/references/runtime-modes.md \
  skills/ascendc-precision-hunter/references/hypothesis-catalog.md \
  skills/ascendc-precision-hunter/references/subagent-contract.md \
  skills/ascendc-precision-hunter/references/aic-error-note.md \
  skills/ascendc-precision-hunter/references/hang-timeout-note.md \
  skills/ascendc-precision-hunter/references/all-zero-output-note.md \
  skills/ascendc-precision-hunter/references/numeric-mismatch-note.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "docs: add precision hunter round state machine protocol"
```

---

### Task 2: Expand State Schema and `state_cli.py` Around Round Records

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`
- Modify: `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
- Modify: `skills/ascendc-precision-hunter/scripts/state_cli.py`

- [ ] **Step 1: Write failing tests for the upgraded state schema and CLI defaults**

```python
def test_precision_hunter_state_schema_tracks_round_state_machine_fields() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "state.schema.json").read_text(encoding="utf-8"))
    round_item = schema["properties"]["rounds"]["items"]
    limits = schema["properties"]["execution_limits"]["properties"]

    assert "round_index" in round_item["properties"]
    assert "active_symptom_kind" in round_item["properties"]
    assert "initial_symptom_kind" in round_item["properties"]
    assert "scout_burst" in round_item["properties"]
    assert "reclassification_history" in round_item["properties"]
    assert "hypothesis_set" in round_item["properties"]
    assert "round_outcome" in round_item["properties"]
    assert "next_round_action" in round_item["properties"]
    assert limits["hypotheses_per_round"]["maximum"] == 5
    assert limits["scouts_per_round"]["maximum"] == 5
    assert limits["initial_vanguards_per_hypothesis"]["maximum"] == 4


def test_state_cli_init_expands_execution_limits_for_scouts_and_vanguards(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    result = run_state_cli("init", "--state-path", str(state_path), "--op-name", "demo_op", "--symptom-kind", "mixed")
    assert result.returncode == 0, result.stderr
    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["execution_limits"] == {
        "hypotheses_per_round": 5,
        "attempts_per_hypothesis": 3,
        "scouts_per_round": 5,
        "initial_vanguards_per_hypothesis": 2,
        "max_vanguards_per_hypothesis": 4,
        "next_round_requires_new_evidence": True,
    }
```

- [ ] **Step 2: Run the targeted state/schema tests to confirm the current scaffold fails**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "state_schema_tracks_round_state_machine_fields or state_cli_init_expands_execution_limits_for_scouts_and_vanguards"
```

Expected: FAIL because `state.schema.json` still allows only three hypotheses and `state_cli.py` still initializes the old execution limit set.

- [ ] **Step 3: Update `state.schema.json` and `state_cli.py`**

Use these structural changes.

```json
{
  "execution_limits": {
    "required": [
      "hypotheses_per_round",
      "attempts_per_hypothesis",
      "scouts_per_round",
      "initial_vanguards_per_hypothesis",
      "max_vanguards_per_hypothesis",
      "next_round_requires_new_evidence"
    ],
    "properties": {
      "hypotheses_per_round": { "type": "integer", "minimum": 1, "maximum": 5 },
      "attempts_per_hypothesis": { "type": "integer", "minimum": 1, "maximum": 3 },
      "scouts_per_round": { "type": "integer", "minimum": 1, "maximum": 5 },
      "initial_vanguards_per_hypothesis": { "type": "integer", "minimum": 1, "maximum": 4 },
      "max_vanguards_per_hypothesis": { "type": "integer", "minimum": 1, "maximum": 4 }
    }
  }
}
```

```python
DEFAULT_EXECUTION_LIMITS = {
    "hypotheses_per_round": 5,
    "attempts_per_hypothesis": 3,
    "scouts_per_round": 5,
    "initial_vanguards_per_hypothesis": 2,
    "max_vanguards_per_hypothesis": 4,
    "next_round_requires_new_evidence": True,
}

ROUND_REQUIRED_FIELDS = {
    "round_index",
    "active_symptom_kind",
    "initial_symptom_kind",
    "round_goal",
    "scout_burst",
    "reclassification_history",
    "hypothesis_set",
    "round_outcome",
    "next_round_action",
}
```

- [ ] **Step 4: Re-run the targeted state/schema tests**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "state_schema_tracks_round_state_machine_fields or state_cli_init_expands_execution_limits_for_scouts_and_vanguards"
```

Expected: PASS

- [ ] **Step 5: Commit the state-model batch**

```bash
git add \
  skills/ascendc-precision-hunter/assets/schemas/state.schema.json \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: add round state tracking to precision hunter state"
```

---

### Task 3: Make Prompt and Report Assets Role-Aware

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`
- Modify: `skills/ascendc-precision-hunter/assets/schemas/subagent_report.schema.json`
- Modify: `skills/ascendc-precision-hunter/assets/templates/subagent_prompt.md.j2`
- Modify: `skills/ascendc-precision-hunter/assets/templates/session_report.md.j2`
- Modify: `skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py`

- [ ] **Step 1: Write failing tests for falcon/hound prompts and round-aware report schema**

```python
def test_render_subagent_prompt_separates_falcon_and_hound_missions(tmp_path: Path) -> None:
    template = SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"
    falcon_payload = tmp_path / "falcon.json"
    hound_payload = tmp_path / "hound.json"
    falcon_payload.write_text(json.dumps({
        "system_summary": "demo",
        "agent_role": "scout_falcon",
        "round_index": 2,
        "hypothesis_id": "",
        "report_path": "out/falcon.json",
        "workspace_path": "/tmp/falcon",
        "observation_plan": ["find first boundary"],
    }), encoding="utf-8")
    hound_payload.write_text(json.dumps({
        "system_summary": "demo",
        "agent_role": "vanguard_hound",
        "round_index": 2,
        "hypothesis_id": "H3",
        "hypothesis_title": "tail copy bug",
        "report_path": "out/hound.json",
        "workspace_path": "/tmp/hound",
        "attempts_max": 3,
        "observation_plan": ["apply minimal patch", "verify immediately"],
    }), encoding="utf-8")

    falcon = run_ok(RENDER_PROMPT, "--template", str(template), "--payload", str(falcon_payload)).stdout
    hound = run_ok(RENDER_PROMPT, "--template", str(template), "--payload", str(hound_payload)).stdout

    assert "斥候：猎鹰" in falcon
    assert "do not patch first" in falcon.lower()
    assert "前锋：猎犬" in hound
    assert "attempt + verify" in hound


def test_precision_hunter_subagent_report_schema_requires_role_and_round_metadata() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "subagent_report.schema.json").read_text(encoding="utf-8"))
    assert "agent_role" in schema["required"]
    assert "round_index" in schema["required"]
    assert "attempt_verify_result" in schema["properties"]
    assert "round_recommendation" in schema["properties"]
    assert schema["properties"]["agent_role"]["enum"] == ["scout_falcon", "vanguard_hound"]
```

- [ ] **Step 2: Run the targeted prompt/schema tests and confirm failure**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "falcon_and_hound_missions or requires_role_and_round_metadata"
```

Expected: FAIL because the prompt template is still single-role and the report schema does not yet require `agent_role` or `round_index`.

- [ ] **Step 3: Update the prompt template, report schema, and renderer**

Implement the following shape.

```md
## Agent Role
- role: {{ agent_role }}
- round: {{ round_index }}

{% if agent_role == "scout_falcon" %}
## 斥候：猎鹰 Mission
- Confirm whether the symptom is classified correctly.
- Gather first-boundary evidence only.
- Do not patch first. Recommend `reclassify` when evidence overturns the current symptom.
{% else %}
## 前锋：猎犬 Mission
- Advance exactly one hypothesis.
- Complete at least one real attempt.
- Run verify after each attempt.
- If verify fails, recommend `reclassify`, `refute_hypothesis`, or `next_round`.
{% endif %}
```

```json
{
  "required": [
    "agent_role",
    "round_index",
    "hypothesis_id",
    "verdict",
    "attempts",
    "files_changed",
    "patch_summary"
  ],
  "properties": {
    "agent_role": { "type": "string", "enum": ["scout_falcon", "vanguard_hound"] },
    "round_index": { "type": "integer", "minimum": 1 },
    "attempt_verify_result": { "type": "string" },
    "round_recommendation": {
      "type": "string",
      "enum": ["continue_current_symptom", "reclassify", "refute_hypothesis", "escalate"]
    }
  }
}
```

- [ ] **Step 4: Re-run the targeted prompt/schema tests**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "falcon_and_hound_missions or requires_role_and_round_metadata"
```

Expected: PASS

- [ ] **Step 5: Commit the role-aware asset batch**

```bash
git add \
  skills/ascendc-precision-hunter/assets/schemas/subagent_report.schema.json \
  skills/ascendc-precision-hunter/assets/templates/subagent_prompt.md.j2 \
  skills/ascendc-precision-hunter/assets/templates/session_report.md.j2 \
  skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: add falcon and hound prompt roles"
```

---

### Task 4: Teach `report_merge.py` to Produce Round Outcomes Instead of a Single Winner

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`
- Modify: `skills/ascendc-precision-hunter/scripts/report_merge.py`
- Modify: `skills/ascendc-precision-hunter/assets/templates/session_report.md.j2`

- [ ] **Step 1: Write failing merge tests for scout summary, reclassification, and next-round gating**

```python
def test_report_merge_emits_round_outcome_with_scout_summary_and_next_round_gate(tmp_path: Path) -> None:
    payload = {
        "session": {"op_name": "demo_op"},
        "symptom_kind": "no_output",
        "reports": [
            {
                "agent_role": "scout_falcon",
                "round_index": 1,
                "hypothesis_id": "",
                "verdict": "inconclusive",
                "summary": "first live region is partial-zero, not all-zero",
                "patch_summary": "",
                "files_changed": [],
                "attempts": [],
                "round_recommendation": "reclassify",
            },
            {
                "agent_role": "vanguard_hound",
                "round_index": 1,
                "hypothesis_id": "H2",
                "verdict": "candidate_fixed",
                "summary": "tail patch changed output but verify still fails",
                "patch_summary": "guard tail write",
                "files_changed": ["kernel.cpp"],
                "attempts": [{
                    "attempt_index": 1,
                    "summary": "guard tail write",
                    "run_log_ref": "out/run.log",
                    "diff_ref": "out/diff.patch",
                    "verdict": "candidate_fixed",
                }],
                "round_recommendation": "refute_hypothesis",
            },
        ],
    }
    reports_path = tmp_path / "reports.json"
    reports_path.write_text(json.dumps(payload), encoding="utf-8")
    merged = json.loads(run_ok(REPORT_MERGE, "--reports", str(reports_path)).stdout)

    assert merged["scout_summary"] == "first live region is partial-zero, not all-zero"
    assert merged["symptom_reclassification"] == "reclassify"
    assert merged["round_outcome"] == "reclassify"
    assert merged["next_round_gate"] == "restart_from_classify"
```

- [ ] **Step 2: Run the merge test slice and verify failure**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "round_outcome_with_scout_summary_and_next_round_gate"
```

Expected: FAIL because `report_merge.py` currently only picks a best hypothesis and does not emit round-oriented fields.

- [ ] **Step 3: Rewrite `report_merge.py` around scout/hound partitions**

Implement the merge in this shape.

```python
def merge_reports(payload: dict[str, Any]) -> dict[str, Any]:
    reports = normalize_reports(payload.get("reports", []))
    scouts = [report for report in reports if report.get("agent_role") == "scout_falcon"]
    hounds = [report for report in reports if report.get("agent_role") == "vanguard_hound"]

    scout_summary = summarize_scouts(scouts)
    reclassify_requested = any(report.get("round_recommendation") == "reclassify" for report in scouts)
    best_hound = choose_best_report(hounds)

    if reclassify_requested:
        round_outcome = "reclassify"
        next_round_gate = "restart_from_classify"
    elif best_hound.get("verdict") == "confirmed_fixed":
        round_outcome = "fixed"
        next_round_gate = "ready_to_close"
    elif best_hound.get("verdict") == "refuted":
        round_outcome = "refuted"
        next_round_gate = "open_next_round_with_new_evidence"
    else:
        round_outcome = "inconclusive"
        next_round_gate = "open_next_round_with_new_evidence"

    return {
        "session": payload.get("session", {}),
        "symptom_kind": payload.get("symptom_kind", ""),
        "scout_summary": scout_summary,
        "symptom_reclassification": "reclassify" if reclassify_requested else "continue_current_symptom",
        "attempted_patches": build_attempted_patches(hounds),
        "verify_results": build_verify_results(hounds),
        "round_outcome": round_outcome,
        "next_round_gate": next_round_gate,
        "best_report": best_hound,
        "reports": reports,
    }
```

- [ ] **Step 4: Re-run the merge test slice**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "round_outcome_with_scout_summary_and_next_round_gate"
```

Expected: PASS

- [ ] **Step 5: Commit the round-report batch**

```bash
git add \
  skills/ascendc-precision-hunter/scripts/report_merge.py \
  skills/ascendc-precision-hunter/assets/templates/session_report.md.j2 \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: merge precision hunter reports by round outcome"
```

---

### Task 5: Run the Full Skill Gate and Polish Any Contract Drift

**Files:**
- Modify as needed based on failures:
  - `skills/ascendc-precision-hunter/SKILL.md`
  - `skills/ascendc-precision-hunter/references/*.md`
  - `skills/ascendc-precision-hunter/assets/schemas/*.json`
  - `skills/ascendc-precision-hunter/assets/templates/*.j2`
  - `skills/ascendc-precision-hunter/scripts/*.py`
  - `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Run the full precision-hunter unit gate**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected: PASS

- [ ] **Step 2: Run a syntax sanity check on the Python helpers**

Run:

```bash
python3 -m py_compile \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py \
  skills/ascendc-precision-hunter/scripts/report_merge.py \
  skills/ascendc-precision-hunter/scripts/recheck_runner.py \
  skills/ascendc-precision-hunter/scripts/workspace_helper.py
```

Expected: no output

- [ ] **Step 3: Fix any final naming or schema drift exposed by the full test run**

If the final gate exposes mismatches, fix them inline. These are the only acceptable field names after the refactor:

```text
Scout Burst
斥候：猎鹰
前锋：猎犬
round_outcome
next_round_action
scout_summary
symptom_reclassification
next_round_gate
agent_role=scout_falcon|vanguard_hound
```

- [ ] **Step 4: Re-run the full gate after cleanup**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py && \
python3 -m py_compile \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py \
  skills/ascendc-precision-hunter/scripts/report_merge.py
```

Expected:

```text
<all tests passed>
<no py_compile output>
```

- [ ] **Step 5: Commit the completed round-state-machine implementation**

```bash
git add \
  skills/ascendc-precision-hunter \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: implement precision hunter round state machine"
```

---

## Self-Review Checklist

### Spec coverage

- Round state machine lifecycle: covered by Task 1 docs + Task 4 merge logic
- `Scout Burst` / `斥候：猎鹰`: covered by Task 1 docs + Task 3 prompt/schema
- `前锋：猎犬`: covered by Task 1 docs + Task 3 prompt/schema
- `3-5` mutually exclusive hypotheses and two-wave pursuit: covered by Task 1 docs + Task 2 execution limits
- Round state fields and reclassification history: covered by Task 2
- Round-oriented session report: covered by Task 3 and Task 4
- Mandatory verify / no root-cause-only closeout: covered by Task 1 docs + Task 4 round outcome logic

### Placeholder scan

- No `TODO`, `TBD`, or “similar to Task N” placeholders remain.
- All tasks name concrete files, commands, and expected failures or passes.

### Type consistency

- Role names stay fixed as `scout_falcon` and `vanguard_hound`.
- Session merge fields stay fixed as `scout_summary`, `symptom_reclassification`, `round_outcome`, `next_round_gate`.
- Execution-limit fields stay fixed as `scouts_per_round`, `initial_vanguards_per_hypothesis`, `max_vanguards_per_hypothesis`.
