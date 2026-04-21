# AscendC Precision Hunter Multi-Agent Only Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove `single-agent mode` from `ascendc-precision-hunter`, enforce `multi-agent mode` as the only legal execution form, and replace degraded execution with a hard `preflight blocked` stop that produces no hunter verdict.

**Architecture:** Tighten the hunter protocol in four layers: docs (`SKILL.md`, workflow, runtime modes, subagent contract), state/schema (`state.schema.json`, `state_cli.py`), closeout/reporting (`closeout_lint.py`, `report_merge.py` if needed), and tests. The resulting system should reject any old `single-agent` state file, refuse closeout when preflight is blocked, and remove all official documentation paths that imply hunter can still run in a degraded mode.

**Tech Stack:** Markdown skill docs, JSON Schema, Python CLI helpers, pytest in `tests/unit/skills/test_precision_hunter.py`

---

### Task 1: Flip the Documentation Contract to Multi-Agent Only

**Files:**
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
- Modify: `skills/ascendc-precision-hunter/references/runtime-modes.md`
- Modify: `skills/ascendc-precision-hunter/references/subagent-contract.md`
- Test: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing doc-contract tests**

Append tests like:

```python
def test_precision_hunter_docs_are_multi_agent_only() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    runtime_modes = (SKILL_ROOT / "references" / "runtime-modes.md").read_text(encoding="utf-8")

    assert "`single-agent mode`" not in skill
    assert "`single-agent mode`" not in workflow
    assert "`single-agent mode`" not in runtime_modes
    assert "`preflight blocked`" in skill
    assert "`preflight blocked`" in workflow
    assert "`preflight blocked`" in runtime_modes
```

Add a second test to lock the new rule:

```python
def test_precision_hunter_docs_require_hard_stop_when_multi_agent_unavailable() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    contract = (SKILL_ROOT / "references" / "subagent-contract.md").read_text(encoding="utf-8")

    assert "do not silently downgrade" in skill.lower()
    assert "stop before the round loop starts" in workflow.lower()
    assert "if the contract cannot be satisfied, do not enter hunter" in contract.lower()
```

- [ ] **Step 2: Run the targeted tests to verify they fail**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "multi_agent_only or preflight_blocked"
```

Expected: FAIL because the docs still mention `single-agent mode`.

- [ ] **Step 3: Rewrite `SKILL.md`**

Replace the mode sections so they read like this:

```markdown
## Runtime Gate

Decide the runtime path before starting the loop:

1. If the environment can dispatch official hunter subagents and isolate per-hypothesis workspaces, and the required authorization is already satisfied, run `multi-agent mode`.
2. If the runtime requires explicit authorization and it has not been granted yet, stop in `preflight blocked`. Do not initialize hunter state and do not claim hunter execution.
3. If subagent dispatch, workspace isolation, or the official subagent contract cannot be satisfied, stop in `preflight blocked`.

`preflight blocked` is not a hunter mode. It is a hard stop that may report only the blocker, the missing capability, and the action needed to unblock execution.
```

Also remove the entire `single-agent mode` section and update `Execution Self-Check` so it no longer accepts degraded execution.

- [ ] **Step 4: Rewrite `workflow.md`**

Change the top of the workflow to:

```markdown
## Preflight Gate

1. Check whether the runtime can dispatch official hunter subagents.
2. Check whether the runtime can provide one isolated workspace per active hypothesis.
3. Check whether required delegation authorization is already satisfied.
4. Check whether the official subagent contract can be satisfied.
5. If any check fails, stop in `preflight blocked`. Do not initialize the hunter round loop, do not dispatch, and do not produce a hunter closeout.
```

Delete any `single-agent mode` section and replace it with a short `Preflight Blocked` section that only describes blocker reporting.

- [ ] **Step 5: Rewrite `runtime-modes.md` and tighten `subagent-contract.md`**

`runtime-modes.md` should be reduced to:

```markdown
# Runtime Modes

## Only Legal Runtime Mode

This skill has one legal execution form: `multi-agent mode`.

## Preflight Blocked

If delegation, workspace isolation, authorization, or the official subagent contract is unavailable, the run is `preflight blocked` and must stop before hunter execution begins.
```

`subagent-contract.md` should explicitly state:

```markdown
If the official hunter subagent contract cannot be satisfied, do not enter hunter execution.
```

- [ ] **Step 6: Run the targeted tests to verify they pass**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "multi_agent_only or preflight_blocked"
```

Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/workflow.md \
  skills/ascendc-precision-hunter/references/runtime-modes.md \
  skills/ascendc-precision-hunter/references/subagent-contract.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "docs: make precision hunter multi-agent only"
```

---

### Task 2: Remove `single-agent` From State Schema and CLI

**Files:**
- Modify: `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
- Modify: `skills/ascendc-precision-hunter/scripts/state_cli.py`
- Test: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Add failing schema and CLI tests**

Append tests like:

```python
def test_precision_hunter_state_schema_allows_only_multi_agent() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "state.schema.json").read_text(encoding="utf-8"))
    assert schema["properties"]["mode"]["enum"] == ["multi-agent"]


def test_precision_hunter_state_cli_rejects_legacy_single_agent_mode(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "session": {
                    "id": "s1",
                    "op_name": "demo_op",
                    "started_at": "2026-04-21T00:00:00Z",
                    "updated_at": "2026-04-21T00:00:00Z",
                    "status": "running",
                },
                "mode": "single-agent",
                "symptom_kind": "numeric_mismatch",
                "rounds": [],
                "execution_limits": {
                    "hypotheses_per_round": 3,
                    "attempts_per_hypothesis": 3,
                    "scouts_per_round": 3,
                    "initial_vanguards_per_hypothesis": 2,
                    "max_vanguards_per_hypothesis": 4,
                    "next_round_requires_new_evidence": True,
                },
            }
        ),
        encoding="utf-8",
    )

    result = subprocess.run(
        [sys.executable, str(SKILL_ROOT / "scripts" / "state_cli.py"), "show", "--state-path", str(state_path)],
        text=True,
        capture_output=True,
    )

    assert result.returncode != 0
    assert "single-agent" in result.stderr
```

- [ ] **Step 2: Run targeted tests to verify they fail**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "state_schema_allows_only_multi_agent or state_cli_rejects_legacy_single_agent_mode"
```

Expected: FAIL

- [ ] **Step 3: Tighten the schema**

Change the mode property to:

```json
"mode": {
  "type": "string",
  "enum": ["multi-agent"]
}
```

Do not introduce a `preflight-blocked` mode into the schema.

- [ ] **Step 4: Tighten `state_cli.py`**

Add a hard validation path equivalent to:

```python
if payload.get("mode") == "single-agent":
    raise schema_error("legacy single-agent state is no longer supported; rerun hunter preflight and create a new multi-agent state")
```

Apply this both when initializing and when reading/patching an existing state file so old `single-agent` states always fail immediately.

- [ ] **Step 5: Run targeted tests to verify they pass**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "state_schema_allows_only_multi_agent or state_cli_rejects_legacy_single_agent_mode"
```

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/assets/schemas/state.schema.json \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: reject legacy single-agent hunter state"
```

---

### Task 3: Turn Closeout/Lint Into Hard Multi-Agent Enforcement

**Files:**
- Modify: `skills/ascendc-precision-hunter/scripts/closeout_lint.py`
- Modify: `skills/ascendc-precision-hunter/scripts/report_merge.py` (only if degraded/single-agent wording still exists)
- Test: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Add failing closeout tests**

Add tests like:

```python
def test_closeout_lint_rejects_legacy_single_agent_state(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    merged_path = tmp_path / "merged.json"

    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "mode": "single-agent",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-21T00:00:00Z",
                    "updated_at": "2026-04-21T00:10:00Z",
                    "status": "running",
                },
                "symptom_kind": "numeric_mismatch",
                "memory_hits_used": [],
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
        json.dumps(
            {
                "best_verdict": "candidate_fixed",
                "round_outcome": "fixed",
                "recommended_next_action": "run_master_recheck",
            }
        ),
        encoding="utf-8",
    )

    result = run_cli(CLOSEOUT_LINT, "--state", str(state_path), "--merged-report", str(merged_path))
    assert result.returncode != 0
    assert "legacy single-agent state is no longer supported" in result.stderr


def test_closeout_lint_rejects_preflight_blocked_closeout(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    merged_path = tmp_path / "merged.json"

    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "mode": "multi-agent",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-21T00:00:00Z",
                    "updated_at": "2026-04-21T00:10:00Z",
                    "status": "blocked",
                },
                "symptom_kind": "numeric_mismatch",
                "memory_hits_used": [],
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
        json.dumps(
            {
                "best_verdict": "candidate_fixed",
                "round_outcome": "fixed",
                "recommended_next_action": "ready_to_close",
            }
        ),
        encoding="utf-8",
    )

    result = run_cli(CLOSEOUT_LINT, "--state", str(state_path), "--merged-report", str(merged_path))
    assert result.returncode != 0
    assert "preflight blocked runs cannot close out as hunter" in result.stderr
```

- [ ] **Step 2: Run targeted tests to verify they fail**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "closeout_lint_rejects_legacy_single_agent_state or preflight_blocked_closeout"
```

Expected: FAIL

- [ ] **Step 3: Tighten `closeout_lint.py`**

Implement the guard as:

```python
mode = payload.get("mode")
if mode != "multi-agent":
    errors.append("precision-hunter closeout requires multi-agent mode")

if mode == "single-agent":
    errors.append("legacy single-agent state is no longer supported")
```

If the session never entered the round loop or lacks required multi-agent artifacts, surface a hard error instead of downgraded wording.

- [ ] **Step 4: Trim `report_merge.py` if needed**

Search for any wording like:

```python
"single-agent"
"degraded"
"partial diagnosis"
```

If present, replace it with hard wording such as:

```python
"hunter merge requires a valid multi-agent round set"
```

If no such wording exists, leave `report_merge.py` unchanged.

- [ ] **Step 5: Run targeted tests to verify they pass**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "closeout_lint_rejects_legacy_single_agent_state or preflight_blocked_closeout"
```

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/scripts/closeout_lint.py \
  skills/ascendc-precision-hunter/scripts/report_merge.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "fix: block non-multi-agent hunter closeout"
```

---

### Task 4: Rewrite the Full Precision Hunter Test Matrix

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Replace all remaining `single-agent` expectations**

Search for:

```bash
rg -n "single-agent|partial diagnosis|provisional" tests/unit/skills/test_precision_hunter.py
```

For each test that currently asserts degraded behavior, rewrite it to assert one of:

- docs no longer mention `single-agent mode`
- schema rejects legacy `single-agent`
- CLI rejects legacy `single-agent`
- closeout rejects non-multi-agent state
- hunter requires preflight success before execution

- [ ] **Step 2: Add one end-to-end policy test**

Add a test like:

```python
def test_precision_hunter_requires_multi_agent_preflight_before_execution() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")

    assert "preflight blocked" in skill
    assert "preflight blocked" in workflow
    assert "single-agent mode" not in skill
    assert "single-agent mode" not in workflow
```

- [ ] **Step 3: Run the full hunter unit suite**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add tests/unit/skills/test_precision_hunter.py
git commit -m "test: rewrite precision hunter for multi-agent only"
```

---

### Task 5: Full Verification Gate

**Files:**
- Verify only:
  - `skills/ascendc-precision-hunter/SKILL.md`
  - `skills/ascendc-precision-hunter/references/workflow.md`
  - `skills/ascendc-precision-hunter/references/runtime-modes.md`
  - `skills/ascendc-precision-hunter/references/subagent-contract.md`
  - `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
  - `skills/ascendc-precision-hunter/scripts/state_cli.py`
  - `skills/ascendc-precision-hunter/scripts/closeout_lint.py`
  - `skills/ascendc-precision-hunter/scripts/report_merge.py`
  - `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Run the full hunter unit suite**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected: PASS

- [ ] **Step 2: Run syntax verification**

Run:

```bash
python3 -m py_compile \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  skills/ascendc-precision-hunter/scripts/report_merge.py \
  skills/ascendc-precision-hunter/scripts/closeout_lint.py
```

Expected: exit code `0`

- [ ] **Step 3: Confirm no residual `single-agent mode` references remain in the shipped skill**

Run:

```bash
rg -n "`single-agent mode`|single-agent mode|mode\": \"single-agent\"|enum\": \\[\"multi-agent\", \"single-agent\"" \
  skills/ascendc-precision-hunter \
  tests/unit/skills/test_precision_hunter.py
```

Expected: no matches in shipped docs/scripts/schema; any remaining matches should only be inside tests that explicitly construct legacy invalid states.

- [ ] **Step 4: Commit the final integration batch if needed**

```bash
git add \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/workflow.md \
  skills/ascendc-precision-hunter/references/runtime-modes.md \
  skills/ascendc-precision-hunter/references/subagent-contract.md \
  skills/ascendc-precision-hunter/assets/schemas/state.schema.json \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  skills/ascendc-precision-hunter/scripts/closeout_lint.py \
  skills/ascendc-precision-hunter/scripts/report_merge.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: make precision hunter multi-agent only"
```
