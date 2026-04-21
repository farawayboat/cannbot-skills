---
name: ascendc-precision-hunter
description: Use when Ascend C operators show precision mismatch, AIC error, hang, timeout, no output, or need PRINTF / DumpTensor / GetValue/SetValue to localize operator-level issues.
---

# AscendC Precision Hunter

Use this skill for multi-hypothesis localization of AscendC precision regressions and operator-level runtime anomalies.
Treat it as a careful hunt: the master follows the trail, the hounds stay on scent, and evidence decides the result.
This skill also uses a root-cause overlay framework so Scout Burst evidence can activate a cross-cutting overlay before hypotheses are finalized.

## Workflow Contract

This is a guided workflow. It is not a checklist-only reference and not a menu of optional techniques.

Default execution is `multi-agent mode`: one master agent orchestrates a `Scout Burst` with `斥候：猎鹰`, then a `3-5` hypothesis pursuit with `前锋：猎犬`, with one isolated workspace and one dispatched subagent per active hypothesis.
Before dispatch, the master completes one symptom-specific scout for the active scenario note. If scout evidence contradicts the current symptom kind, reclassify before building hypotheses or releasing hounds.
If execution stops at symptom classification, hypothesis listing, or observation planning, this skill was only partially used.
Before the round loop starts, disclose the `runtime skill source`, the `canonical skill source` when one exists, and the `drift status` using one of: `in-sync`, `drifted-but-compatible`, `drifted-risky`, or `not-applicable`. "Loaded skill" is not sufficient on its own; the active source must be made visible.
If a canonical skill source exists, the master should state whether the runtime source is in sync with it before claiming strict compliance with the project skill.
Any official subagent in a hunter round should satisfy the full hunter subagent contract: hunter role, hypothesis payload, hunter-compatible prompt payload, isolated workspace, report path, hunter-compatible structured report, and the three-attempt execution limit. External specialists may assist only when wrapped as a contract-compatible adapter; raw ability alone does not make an external specialist an official hunter subagent.

The round structure is:

- `Scout Burst` for evidence capture and symptom validation
- `3-5` mutually distinct hypotheses for the active symptom
- `two-wave pursuit` for hypothesis closure
- `attempt + verify` closure before a hypothesis can be treated as complete
- closeout should not rely on explanation alone without an attempt and verify
- a high-confidence hypothesis should normally advance to `attempt + verify` when the next action is locally executable
- execution-path ambiguity should be resolved locally before asking the user when the repository, prior notes, or runtime context expose a discoverable default path

When whole-op assembly is not ready, the master may switch to `decomposition-first precision hunt` as a strategy inside the existing `multi-agent mode` contract. That strategy uses a `unit graph` to choose a natural boundary: prefer the existing fragment if one exists; otherwise split into `copy-in / compute / copy-out`; recurse only inside complex `compute` units.
When decomposition-first work identifies a fragment that still needs its own reusable direct-invoke scaffold, route that bootstrap work to `ascendc-fragment-direct-invoke` instead of inventing an ad-hoc fragment harness inside the hunt.

## Runtime Note

`multi-agent mode` is the expected execution path.
If the runtime needs explicit user authorization before dispatching subagents, or if dispatch, workspace isolation, or the official hunter subagent contract is unavailable, record a preflight note and proceed only as a clearly limited, non-compliant run.
`preflight blocked` is a note, not a separate mode or closeout state.

## Mode Boundaries

`multi-agent mode` requires all of the following:

- disclosed `runtime skill source`, `canonical skill source` when present, and `drift status` from `in-sync`, `drifted-but-compatible`, `drifted-risky`, or `not-applicable`
- explicit session mode recorded in `state.json.mode`
- symptom classification into `numeric_mismatch`, `aic_error`, `hang_timeout`, `no_output`, or `mixed`
- one master-led memory recall pass using the `memory` skill protocol
- selected memory hits recorded in `state.json.memory_hits_used`
- `3-5` mutually distinct hypotheses
- one round ledger per active round with `scout_burst.summary`, `wave1_result`, and `wave2_result`
- one isolated workspace per hypothesis
- one dispatched official subagent per hypothesis, with the role, hypothesis payload, prompt, workspace, report path/schema, and attempt limit bound to hunter
- `attempt + verify` closure for every active hypothesis, or a stated reason why closure was blocked
- structured child reports merged by the master
- clean-workspace recheck before any `confirmed_*` claim
- final closeout that preserves refuted paths and surviving guidance

a preflight note may be recorded when dispatch, isolation, or authorization is not available.
Only `multi-agent mode` plus clean recheck may close a session as `confirmed_fixed` or `confirmed_unblocked`.

## Runtime Assets

Current shipped helpers:

- `scripts/state_cli.py` for session state lifecycle
- `scripts/workspace_helper.py` for preparing isolated per-hypothesis workspaces
- `scripts/render_subagent_prompt.py` for subagent prompt rendering
- `scripts/report_merge.py` for merging structured child reports
- `scripts/recheck_runner.py` for clean-workspace recheck execution
- `scripts/closeout_lint.py` for closeout-grade gate checks before final `confirmed_*` claims
- `scripts/snapshot_diff.py` for per-workspace diff evidence
- `scripts/memory_bridge.py` for writing outcomes back to `memory`

Memory read follows the shared `memory` skill protocol: `Grep memory/` first, then `memory/CATALOG.md` when the topic is broad, then open the concrete candidate notes. `ascendc-precision-hunter` does not define a separate memory query script.

Workspace isolation may use `scripts/workspace_helper.py` or the runtime's native isolation mechanism, as long as each active hypothesis gets its own isolated workspace.

## Core Rule

The runtime dependency is only `memory`. Do not rely on other precision skills at runtime.

## Allowed Observation Tools

- `PRINTF/printf` for scalar checks and branch tracing
- `DumpTensor` for intermediate tensor inspection
- `GetValue/SetValue` for mirroring small values into debug output
- Binary search commenting, early-return, and checkpoint-style instrumentation

## Execution Self-Check

Before claiming the skill ran, verify:

- the `runtime skill source`, `canonical skill source` when present, and `drift status` were disclosed using `in-sync`, `drifted-but-compatible`, `drifted-risky`, or `not-applicable`
- the symptom was classified
- relevant `memory` was read with the `memory` skill protocol before building hypotheses
- selected memory hits were recorded in `state.json.memory_hits_used`, or the no-hit outcome was stated
- the session mode was recorded in `state.json.mode`
- one symptom-specific scout was completed before dispatch
- the symptom was reclassified if scout evidence contradicted the initial kind
- `3-5` mutually distinct hypotheses were listed
- the active round recorded `scout_burst.summary`, `wave1_result`, and `wave2_result`
- the current mode was explicitly declared
- each official subagent was contract-bound to the hunter role, hypothesis payload, prompt, workspace, report path/schema, and attempt limit, or the contract failure was stated
- each active hypothesis had an isolated workspace prepared
- each active hypothesis had a dispatched subagent, or the missing-dispatch reason was stated
- each active hypothesis completed `attempt + verify`, or the missing-closure reason was stated
- child reports were merged
- any `confirmed_*` claim has a clean recheck
- `scripts/closeout_lint.py` passed before final closeout
- final closeout preserves refuted evidence and next-step guidance

If any of the dispatch, merge, or recheck items is missing, do not present the run as completed `multi-agent mode`.

## References

- [Workflow](references/workflow.md)
- [Runtime Modes](references/runtime-modes.md)
- [Subagent Contract](references/subagent-contract.md)
- [Recheck Rules](references/recheck-rules.md)
- [Memory Schema](references/memory-schema.md)
- [Hypothesis Catalog](references/hypothesis-catalog.md)
- [Observation Note](references/observation-note.md)
- [AIC Error Note](references/aic-error-note.md)
- [Hang Timeout Note](references/hang-timeout-note.md)
- [All Zero Output Note](references/all-zero-output-note.md)
- [Numeric Mismatch Note](references/numeric-mismatch-note.md)
- [Addressing-Offset Note](references/addressing-offset-note.md)
- [Escalation Protocol](references/escalation-protocol.md)
