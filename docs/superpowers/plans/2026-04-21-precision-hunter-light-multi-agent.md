# Precision Hunter Lightweight Multi-Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Simplify `ascendc-precision-hunter` so it only documents and defaults to multi-agent usage without hard-blocking legacy state or over-enforcing mode checks.

**Architecture:** Keep the `multi-agent` requirement at the documentation and default-state level, but remove heavy runtime and lint enforcement. Normalize legacy state to `multi-agent`, and keep closeout checks focused on evidence quality instead of mode policing.

**Tech Stack:** Markdown skill docs, JSON Schema, Python CLI helpers, pytest in `tests/unit/skills/test_precision_hunter.py`

---

### Task 1: Rewrite the Skill Docs as Lightweight Multi-Agent Guidance

**Files:**
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
- Modify: `skills/ascendc-precision-hunter/references/runtime-modes.md`
- Modify: `skills/ascendc-precision-hunter/references/subagent-contract.md`
- Test: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing doc assertions**

Add tests that assert:

```python
def test_precision_hunter_docs_require_multi_agent_without_legacy_mode() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    runtime_modes = (SKILL_ROOT / "references" / "runtime-modes.md").read_text(encoding="utf-8")

    assert "`multi-agent mode`" in skill
    assert "`single-agent mode`" not in skill
    assert "`single-agent mode`" not in workflow
    assert "`single-agent mode`" not in runtime_modes
```

- [ ] **Step 2: Run the targeted tests and confirm they fail**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "docs_require_multi_agent_without_legacy_mode"
```

Expected: FAIL

- [ ] **Step 3: Simplify the docs**

Make these changes:

- `SKILL.md`: keep `multi-agent mode` as the only described mode, but remove strong `preflight blocked` stop semantics
- `workflow.md`: keep the expectation that dispatch and isolated workspaces exist, but do not model failure as a formal hunter result
- `runtime-modes.md`: collapse the file into “hunter is multi-agent” plus brief notes instead of a strong blocking contract
- `subagent-contract.md`: keep official hunter subagent requirements, but avoid hard “do not enter hunter execution” enforcement language

- [ ] **Step 4: Re-run the targeted tests**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "docs_require_multi_agent_without_legacy_mode"
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/workflow.md \
  skills/ascendc-precision-hunter/references/runtime-modes.md \
  skills/ascendc-precision-hunter/references/subagent-contract.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "docs: simplify precision hunter multi-agent guidance"
```

---

### Task 2: Make State Handling Forgiving Again

**Files:**
- Modify: `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
- Modify: `skills/ascendc-precision-hunter/scripts/state_cli.py`
- Test: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing state tests**

Add tests like:

```python
def test_state_cli_show_normalizes_legacy_single_agent_mode_to_multi_agent(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    state_path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "session": {
                    "id": "pl-demo",
                    "op_name": "demo_op",
                    "started_at": "2026-04-21T00:00:00Z",
                    "updated_at": "2026-04-21T00:00:00Z",
                    "status": "running",
                },
                "mode": "single-agent",
                "symptom_kind": "numeric_mismatch",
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

    result = run_state_cli("show", "--state-path", str(state_path))
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["mode"] == "multi-agent"
```

- [ ] **Step 2: Run the targeted tests and confirm they fail**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "normalizes_legacy_single_agent_mode_to_multi_agent"
```

Expected: FAIL

- [ ] **Step 3: Simplify the schema and CLI**

Make these changes:

- keep schema output mode enum as `["multi-agent"]`
- remove `LEGACY_SINGLE_AGENT_ERROR`
- remove hard rejection of `single-agent`
- normalize missing mode and `single-agent` mode to `multi-agent`
- keep `init` writing only `multi-agent`

- [ ] **Step 4: Re-run the targeted tests**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "normalizes_legacy_single_agent_mode_to_multi_agent"
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/assets/schemas/state.schema.json \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: normalize legacy hunter mode to multi-agent"
```

---

### Task 3: Remove Mode Policing From Closeout Lint

**Files:**
- Modify: `skills/ascendc-precision-hunter/scripts/closeout_lint.py`
- Test: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing closeout test updates**

Replace hard-rejection tests with assertions that closeout still fails or passes based on evidence, not legacy mode strings.

Use a test like:

```python
def test_closeout_lint_uses_round_evidence_not_legacy_mode_label(tmp_path: Path) -> None:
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
                "rounds": [
                    {
                        "round_index": 1,
                        "active_symptom_kind": "numeric_mismatch",
                        "initial_symptom_kind": "numeric_mismatch",
                        "round_goal": "localize drift",
                        "scout_burst": {"summary": "first wrong region found"},
                        "reclassification_history": [],
                        "hypothesis_set": [{"id": "H1", "title": "tail drift"}],
                        "wave1_result": "wave1 narrowed the bug",
                        "wave2_result": "wave2 produced candidate patch",
                        "round_outcome": "fixed",
                        "next_round_action": "run_master_recheck",
                    }
                ],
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
    assert result.returncode == 0
```

- [ ] **Step 2: Run the targeted tests and confirm they fail**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "closeout_lint_uses_round_evidence_not_legacy_mode_label"
```

Expected: FAIL

- [ ] **Step 3: Simplify `closeout_lint.py`**

Remove:

- explicit `single-agent` rejection
- explicit `preflight blocked` closeout rejection text

Keep:

- round ledger completeness checks
- clean recheck requirement for `confirmed_*`
- decomposition-first evidence checks

- [ ] **Step 4: Re-run the targeted tests**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "closeout_lint_uses_round_evidence_not_legacy_mode_label"
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/scripts/closeout_lint.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "fix: simplify precision hunter closeout checks"
```

---

### Task 4: Rewrite the Full Hunter Test Matrix for the Lightweight Contract

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Replace heavy mode-enforcement assertions**

Search for:

```bash
rg -n "preflight blocked|legacy single-agent|single-agent mode|provisional|partial diagnosis" tests/unit/skills/test_precision_hunter.py
```

Rewrite those assertions so they match the lighter contract:

- docs require multi-agent
- state defaults to multi-agent
- old state normalizes to multi-agent
- closeout lint checks evidence, not legacy mode labels

- [ ] **Step 2: Run the full hunter unit suite**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add tests/unit/skills/test_precision_hunter.py
git commit -m "test: simplify precision hunter mode expectations"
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
  - `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Run the full unit suite**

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

- [ ] **Step 3: Commit the final integration batch if needed**

```bash
git add \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/workflow.md \
  skills/ascendc-precision-hunter/references/runtime-modes.md \
  skills/ascendc-precision-hunter/references/subagent-contract.md \
  skills/ascendc-precision-hunter/assets/schemas/state.schema.json \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  skills/ascendc-precision-hunter/scripts/closeout_lint.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "refactor: simplify precision hunter multi-agent contract"
```
