# Precision Hunter Protocol Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Harden `ascendc-precision-hunter` so official hunter subagents cannot bypass the hunter contract, and every run discloses its runtime skill source plus canonical-source drift status when a canonical source exists.

**Architecture:** Phase 1 is docs-and-tests only. Tighten the protocol in `SKILL.md`, `workflow.md`, and `subagent-contract.md`, then lock it with `tests/unit/skills/test_precision_hunter.py`. Do not add environment-specific rules, and do not add script-level enforcement yet.

**Tech Stack:** Markdown references in `skills/ascendc-precision-hunter/`, Python tests in `tests/unit/skills/test_precision_hunter.py`

---

### Task 1: Add Failing Tests for Protocol Hardening Wording

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Add the failing tests**

Insert tests with these exact assertions:

```python
def test_precision_hunter_docs_require_skill_source_disclosure() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")

    assert "runtime skill source" in skill
    assert "canonical skill source" in skill
    assert "drift status" in skill
    assert "Skill Source Check" in workflow


def test_precision_hunter_docs_require_contract_bound_official_subagents() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    contract = (SKILL_ROOT / "references" / "subagent-contract.md").read_text(encoding="utf-8")

    assert "official subagent" in skill.lower()
    assert "Subagent Contract Check" in workflow
    assert "contract-compatible adapter" in contract
    assert "cannot be treated as an official hunter subagent" in contract
```

- [ ] **Step 2: Run the targeted test slice and verify it fails**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "skill_source_disclosure or contract_bound_official_subagents"
```

Expected: FAIL because the current docs do not yet mention the new protocol-hardening language.

- [ ] **Step 3: Commit the red test**

```bash
git add tests/unit/skills/test_precision_hunter.py
git commit -m "test: add precision hunter protocol hardening coverage"
```

---

### Task 2: Add Skill Source Disclosure to `SKILL.md` and `workflow.md`

**Files:**
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Update `SKILL.md`**

Add wording equivalent to:

```md
Before the round loop starts, disclose:

- runtime skill source
- canonical skill source (if one exists)
- drift status: `in-sync`, `drifted-but-compatible`, `drifted-risky`, or `not-applicable`

“Loaded skill” is not sufficient on its own; the active source must be made visible.
```

Also add:

```md
If a canonical skill source exists, the master must state whether the runtime source is in sync with it before claiming strict compliance with the project skill.
```

- [ ] **Step 2: Update `workflow.md`**

Insert a new preflight section before `Mode Gate`:

```md
## Skill Source Check

Before entering the round loop, record:
- runtime skill source
- canonical skill source, if one exists
- drift status

If drift is present, state whether it is `drifted-but-compatible` or `drifted-risky`.
```

And update the execution order to include:

```md
1. `Skill Source Check`
2. `Mode Gate`
3. classify symptom
...
```

- [ ] **Step 3: Re-run the targeted test slice**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "skill_source_disclosure or contract_bound_official_subagents"
```

Expected: one test may still fail because the subagent-contract wording has not been added yet, but the source-disclosure assertions should now pass.

- [ ] **Step 4: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/workflow.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "docs: add precision hunter skill source disclosure"
```

---

### Task 3: Tighten Official Subagent Rules in `SKILL.md` and `subagent-contract.md`

**Files:**
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/subagent-contract.md`
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Add the contract-hardening wording**

Add wording equivalent to:

```md
Any official hunter subagent must satisfy the hunter subagent contract.
External specialists may assist only if they are wrapped as a contract-compatible adapter.
Ability alone does not make an external specialist an official hunter subagent.
```

In `subagent-contract.md`, add a dedicated section:

```md
## Official Hunter Subagents

An official hunter subagent must have:
- a hunter-defined role
- a hunter-compatible prompt payload
- an isolated workspace
- a hunter-compatible structured report

External specialists cannot be treated as official hunter subagents unless they are wrapped as a contract-compatible adapter.
```

In `workflow.md`, add:

```md
## Subagent Contract Check

Before dispatch, confirm that each official subagent for the round is contract-bound to the hunter role, prompt, workspace, and report schema.
```

- [ ] **Step 2: Re-run the targeted test slice**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "skill_source_disclosure or contract_bound_official_subagents"
```

Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/workflow.md \
  skills/ascendc-precision-hunter/references/subagent-contract.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "docs: harden precision hunter subagent protocol"
```

---

### Task 4: Run the Full Precision Hunter Gate

**Files:**
- Verify only:
  - `skills/ascendc-precision-hunter/**`
  - `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Run the full unit test gate**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py
```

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
git commit -m "docs: add precision hunter protocol hardening"
```

---

## Integration Note

This plan overlaps with `2026-04-20-precision-hunter-root-cause-overlay-framework.md` in these files:

- `skills/ascendc-precision-hunter/SKILL.md`
- `skills/ascendc-precision-hunter/references/workflow.md`
- `tests/unit/skills/test_precision_hunter.py`

So both plans can be implemented in the same overall round, but they should not be executed as blind parallel tasks on those overlapping files. The safer pattern is:

1. land overlay framework changes first or on a dedicated branch
2. then layer protocol hardening on top
3. run one final full skill gate at the end
