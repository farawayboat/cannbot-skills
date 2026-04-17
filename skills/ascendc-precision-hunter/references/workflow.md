# Workflow

This skill runs as a rigid master/subagent loop. In normal execution it is `multi-agent mode`, not a checklist-only diagnostic pass.

## Mode Gate

1. Check whether the runtime can both dispatch subagents and isolate one workspace per hypothesis.
2. If yes, and the user has not forbidden it, enter `multi-agent mode`.
3. If the runtime requires explicit user authorization before delegation, stop and ask. Authorization-pending is not `single-agent mode`.
4. Enter `single-agent mode` only when delegation or isolation is unavailable, denied, or blocked after the gate is checked.

If step 8 below never happens, the run is not `multi-agent mode`.

## Multi-Agent Mode Loop

1. Restore or initialize `state.json`.
2. Classify the symptom into `numeric_mismatch`, `aic_error`, `hang_timeout`, `no_output`, or `mixed`.
3. Read relevant memory. The master agent follows the `memory` skill protocol: `Grep memory/` first, then read `memory/CATALOG.md` when the topic is broad, then open concrete candidate notes.
4. Record the memory hits actually used in `state.json.memory_hits_used`.
5. Run one symptom-specific scout from the active scenario note before building hypotheses or dispatching subagents. The scout must capture the first evidence that makes the current symptom kind concrete.
6. If the scout evidence contradicts the current symptom kind, reclassify the symptom, record why the prior classification was refuted, and return to step 2 before any dispatch.
7. Build `1-3` mutually distinct hypotheses.
8. Prepare one isolated workspace per hypothesis.
9. Render one prompt per hypothesis with `scripts/render_subagent_prompt.py`, including the ordered observation plan, the hard attempt limit, and the recalled memory context selected by the master.
10. Dispatch one subagent per hypothesis with a hard three-attempt limit.
11. Collect structured reports, merge them with `scripts/report_merge.py`, and use the merged verdict ordering `confirmed_fixed > confirmed_unblocked > candidate_fixed > inconclusive > refuted`.
12. Recheck in a clean workspace before claiming `confirmed_fixed` or `confirmed_unblocked`.
13. Write the final result back to `memory`, including counter-examples when a path fails and the refuted guidance that should survive into the session report.

## Required Multi-Agent Mode Artifacts

- a session state record with symptom kind and execution limits
- one master-led memory recall pass that follows the `memory` skill protocol
- selected memory hits recorded in `state.json.memory_hits_used`
- one completed symptom-specific scout observation before dispatch
- one symptom reclassification record when scout evidence overturns the prior kind
- a `1-3` hypothesis set with mutually distinct root-cause theories
- one isolated workspace path per active hypothesis
- one child report per dispatched hypothesis
- one merged round report
- clean recheck evidence before any `confirmed_*` closeout
- closeout notes that preserve refuted guidance and memory updates

## Single-Agent Mode Closeout

Use `single-agent mode` only when the mode gate blocks `multi-agent mode`.
A single-agent run should still:

1. classify the symptom
2. read relevant memory with the `memory` skill protocol when `memory/` is available
3. record the memory hits actually used, or state that no relevant memory was found
4. run one symptom-specific scout before committing to a scenario note when possible
5. reclassify the symptom if the scout evidence contradicts the initial kind
6. build `1-3` mutually distinct hypotheses when possible
7. record the intended workspace and subagent plan
8. state exactly why dispatch did not happen
9. label the output as provisional or partial
10. stop short of `confirmed_*` claims and full-workflow completion claims

The master agent owns the session state. Subagents only work inside their assigned workspace and never read or mutate shared state.
