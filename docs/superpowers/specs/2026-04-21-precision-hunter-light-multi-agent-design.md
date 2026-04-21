# Precision Hunter Lightweight Multi-Agent Design

## Goal

Keep `ascendc-precision-hunter` explicitly multi-agent by default, but remove unnecessary hard-blocking, legacy-state rejection, and heavy compatibility logic.

## Problem

The current `multi-agent only` revision solved the ambiguity around `single-agent mode`, but it also made the skill too rigid:

- docs treat `preflight blocked` like a first-class execution outcome
- `state_cli.py` hard-rejects legacy `single-agent` state files
- `closeout_lint.py` blocks closeout based on mode-style checks instead of focusing on evidence quality
- tests now lock heavy interception behavior that the user does not want

The user wants a simpler contract:

- remove `single-agent mode`
- require `multi-agent` usage in the docs and default state
- avoid extra blocking logic
- avoid special legacy migration logic
- treat old state as if it were current state instead of rejecting it

## Non-Goals

- Do not reintroduce `single-agent mode`
- Do not redesign the round-state-machine, overlays, or decomposition-first flow
- Do not add a new migration framework
- Do not add new runtime gates or enforcement scripts

## Design

### 1. Documentation Contract

The skill should say only this:

- `ascendc-precision-hunter` is a `multi-agent mode` skill
- hunter is expected to use official multi-agent dispatch
- if the environment cannot do that, the run is simply not a fully compliant hunter execution

The docs should **not** model that situation as a second mode and should **not** spend much space on blocking behavior.

Concretely:

- remove `single-agent mode`
- weaken `preflight blocked` from a formal execution path to a short note
- keep the expectation that hunter uses multi-agent dispatch
- keep useful contract language around official subagents, but avoid heavy “must stop immediately” framing

### 2. State Handling

New state should still default to:

```json
"mode": "multi-agent"
```

But old state should be handled lightly:

- missing `mode` still normalizes to `multi-agent`
- `mode == "single-agent"` also normalizes to `multi-agent`
- no dedicated legacy rejection path
- no migration workflow

This keeps the state model simple:

- the system writes only `multi-agent`
- reads are forgiving
- the code does not carry extra compatibility branches beyond normalization

### 3. Closeout and Linting

`closeout_lint.py` should stop acting like a mode police layer.

It should focus on real hunter quality signals:

- round ledger completeness
- required scout/round artifacts
- recheck evidence for `confirmed_*`
- decomposition-first coverage and assembly readiness when applicable

It should **not**:

- reject closeout merely because a state said `single-agent`
- model `preflight blocked` as a special lint category
- add heavy mode-based gating beyond whatever is already implied by missing evidence

In practice, once old state is normalized to `multi-agent`, most of the extra mode checks become unnecessary.

### 4. Tests

Tests should be simplified to match the lighter behavior:

- docs mention only `multi-agent mode`
- new state defaults to `multi-agent`
- old `single-agent` state is read as `multi-agent`
- `closeout_lint.py` keeps evidence-based checks only

Remove tests that lock:

- hard rejection of legacy `single-agent`
- explicit `preflight blocked` closeout failure semantics
- strong mode-policing behavior that no longer exists

## Expected Outcome

After this change:

- the skill still clearly requires multi-agent usage
- the implementation becomes less brittle
- old state files stop being a special operational problem
- closeout logic goes back to checking evidence quality instead of over-modeling runtime states

## Files In Scope

- `skills/ascendc-precision-hunter/SKILL.md`
- `skills/ascendc-precision-hunter/references/workflow.md`
- `skills/ascendc-precision-hunter/references/runtime-modes.md`
- `skills/ascendc-precision-hunter/references/subagent-contract.md`
- `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
- `skills/ascendc-precision-hunter/scripts/state_cli.py`
- `skills/ascendc-precision-hunter/scripts/closeout_lint.py`
- `tests/unit/skills/test_precision_hunter.py`

## Acceptance Criteria

- docs no longer describe `single-agent mode`
- docs still clearly say hunter is a `multi-agent` skill
- `state_cli.py init` writes `mode: "multi-agent"`
- reading an old `single-agent` state no longer errors
- `closeout_lint.py` no longer contains mode-based legacy rejection logic
- `tests/unit/skills/test_precision_hunter.py` passes after the lighter rules are applied
