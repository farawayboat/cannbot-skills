# Workflow

This skill runs as a rigid master/subagent loop. In normal execution it is `multi-agent mode`, not a checklist-only diagnostic pass.

## Skill Source Check

Before the round loop starts, record:

- `runtime skill source`
- `canonical skill source`, if one exists
- `drift status`

Use one of: `in-sync`, `drifted-but-compatible`, `drifted-risky`, or `not-applicable`.
If drift is present, state whether it is `drifted-but-compatible` or `drifted-risky`.
"Loaded skill" is not sufficient; the active runtime source must be visible before the master claims strict compliance with the current project skill.

## Mode Gate

1. Check whether the runtime can both dispatch subagents and isolate one workspace per hypothesis.
2. If yes, and the user has not forbidden it, enter `multi-agent mode`.
3. If the runtime requires explicit user authorization before delegation, stop and ask. Authorization-pending is not `single-agent mode`.
4. Enter `single-agent mode` only when delegation or isolation is unavailable, denied, or blocked after the gate is checked.

If the loop never reaches workspace preparation, dispatch, and `attempt + verify`, the run is not `multi-agent mode`.

## Subagent Contract Check

Before dispatch, confirm that each official subagent for the round is contract-bound to the hunter role, prompt, workspace, and report schema.
That contract check must cover the hunter role, hypothesis payload, hunter-compatible prompt payload, isolated workspace, report path/schema, and three-attempt limit before any official subagent is released.
External specialists may assist only when wrapped as a contract-compatible adapter; otherwise they are outside the official hunter subagent set for the round.

## Multi-Agent Mode Loop

1. Restore or initialize `state.json`.
2. Record the `runtime skill source`, the `canonical skill source` when present, and the `drift status`.
3. Record the session mode in `state.json.mode`, then classify the symptom into `numeric_mismatch`, `aic_error`, `hang_timeout`, `no_output`, or `mixed`.
4. Read relevant memory. The master agent follows the `memory` skill protocol: `Grep memory/` first, then read `memory/CATALOG.md` when the topic is broad, then open concrete candidate notes.
5. Record the memory hits actually used in `state.json.memory_hits_used`.
6. Run one `Scout Burst` from the active scenario note before building hypotheses or dispatching subagents. The burst must capture the first evidence that makes the current symptom kind concrete.
7. If the scout evidence contradicts the current symptom kind, reclassify the symptom, record why the prior classification was refuted, and return to step 3 before any dispatch.
8. Run the `Overlay Trigger Check` after `Scout Burst` and before finalizing hypotheses.
   - check scout evidence for cross-cutting overlays
   - activate `addressing-offset overlay` when boundary-shaped or shifted-region evidence appears
   - require at least one `ADDR-*` hypothesis only when that overlay is active
   - if multiple overlays are active, keep one primary overlay and avoid duplicate same-family hypotheses
9. Build `3-5` mutually distinct hypotheses and organize dispatch as a `two-wave pursuit`.
   In practice, build 3-5 hypotheses only after the scout burst and any required overlay trigger check.
10. Prepare one isolated workspace per hypothesis.
11. Render one prompt per hypothesis with `scripts/render_subagent_prompt.py`, including the ordered observation plan, the hard attempt limit, the recalled memory context selected by the master, and the `斥候：猎鹰` or `前锋：猎犬` role.
12. Run the `Subagent Contract Check` and confirm the selected official subagents satisfy the hunter role, hypothesis payload, prompt, workspace, report path/schema, and attempt-limit contract before dispatch.
13. Dispatch the first wave of `前锋：猎犬` with a hard three-attempt limit and require `attempt + verify` closure for every active hypothesis.
14. Collect structured reports, merge them with `scripts/report_merge.py`, and use the merged verdict ordering `confirmed_fixed > confirmed_unblocked > candidate_fixed > inconclusive > refuted`.
15. Record the round ledger with `scout_burst.summary`, `wave1_result`, `wave2_result`, `round_outcome`, and `next_round_action`.
16. Dispatch the second wave only for surviving hypotheses, then recheck in a clean workspace before claiming `confirmed_fixed` or `confirmed_unblocked`.
17. Run `scripts/closeout_lint.py` before any final closeout-grade claim.
18. Write the final result back to `memory`, including counter-examples when a path fails and the refuted guidance that should survive into the session report.

The overlay trigger check is part of the root-cause overlay framework, not a replacement for the symptom note.

### Decomposition Gate

If whole-op assembly is not ready, or the whole-op runner cannot yet provide useful evidence, switch to `decomposition-first precision hunt` instead of forcing a blunt whole-op hunt.
Use a `unit graph` to define the search space. Prefer an existing fragment if one is already present. Otherwise split the unit graph into `copy-in / compute / copy-out`, and recurse only inside complex `compute` units.
If the chosen unit boundary still lacks a runnable direct-invoke harness, bootstrap it with `ascendc-fragment-direct-invoke` before dispatching the next hypothesis round.
The master should record the `first failing unit` for the target case before dispatching hounds, and should not advance until the current boundary is well defined.

### Assembly Readiness Gate

Treat the assembly path as ready only when the target case has passed through the relevant key units, no unexplained blocked units remain, and any synthetic stand-in risk is disclosed.
If the gate is not satisfied, keep the hunt in `decomposition-first precision hunt` until the target-case evidence is stable enough for assembly-level closure.

Root-cause-only closeout is forbidden in this loop: a round may not end on explanation or hypothesis selection alone, and every surviving path must reach `attempt + verify` before closeout.
When a likely root cause is strong enough to patch, the master should resolve the discoverable default execution path locally, apply the fix, and verify it rather than stopping for user confirmation.
If verification fails or the symptom shifts, record the new evidence, reclassify when needed, and start the next round with the new evidence instead of ending on the failed root-cause narrative.

## Required Multi-Agent Mode Artifacts

- a session state record with symptom kind and execution limits
- a disclosed `runtime skill source`, `canonical skill source` when present, and `drift status` from `in-sync`, `drifted-but-compatible`, `drifted-risky`, or `not-applicable`
- a session mode recorded in `state.json.mode`
- one master-led memory recall pass that follows the `memory` skill protocol
- selected memory hits recorded in `state.json.memory_hits_used`
- one completed symptom-specific `Scout Burst` observation before dispatch
- one symptom reclassification record when scout evidence overturns the prior kind
- a `3-5` hypothesis set with mutually distinct root-cause theories
- a `Scout Burst` summary that identifies the active symptom before dispatch
- one round ledger entry with `wave1_result` and `wave2_result`
- one successful `Subagent Contract Check` for the selected official subagents before dispatch
- one isolated workspace path per active hypothesis
- one child report per dispatched hypothesis
- one merged round report
- clean recheck evidence before any `confirmed_*` closeout
- a passing `closeout_lint.py` result before final closeout
- closeout notes that preserve refuted guidance and memory updates

## Single-Agent Mode Closeout

Use `single-agent mode` only when the mode gate blocks `multi-agent mode`.
A single-agent run should still:

1. classify the symptom
2. read relevant memory with the `memory` skill protocol when `memory/` is available
3. record the memory hits actually used, or state that no relevant memory was found
4. run one symptom-specific `Scout Burst` before committing to a scenario note when possible
5. reclassify the symptom if the scout evidence contradicts the initial kind
6. build `3-5` mutually distinct hypotheses when possible
7. record the intended workspace and subagent plan
8. state exactly why dispatch did not happen
9. label the output as provisional or partial and note whether `attempt + verify` was blocked
10. stop short of `confirmed_*` claims and full-workflow completion claims

The master agent owns the session state. Subagents only work inside their assigned workspace and never read or mutate shared state.
Execution-path ambiguity is not a stop reason by itself when the repository, prior notes, or runtime context already expose a discoverable default execution path.
