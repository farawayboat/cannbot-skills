# Runtime Modes

## Multi-Agent Mode

This skill has one legal execution form: `multi-agent mode`.
In Codex, if subagent dispatch and workspace isolation are available and the user has not forbidden them, the master must use them.

To declare `multi-agent mode`, the session must have:

- a declared symptom kind
- one completed symptom-specific `Scout Burst` observation before dispatch
- the symptom reclassified if the scout evidence contradicts the current symptom kind
- 3-5 mutually distinct hypotheses
- a two-wave pursuit plan that still requires `attempt + verify` closure for every active hypothesis
- one isolated workspace per hypothesis
- one dispatched subagent per hypothesis
- merged child reports
- clean recheck before any `confirmed_*` closeout

Allowed closeout claims:

- `candidate_fixed` after merged child reports but before clean recheck
- `confirmed_fixed` only after clean recheck with the required verify step
- `confirmed_unblocked` only after clean recheck when the active path is not blocked and the hypothesis has reached `attempt + verify`

If verify is blocked or cannot be completed, the run may end only as `candidate_fixed` or `inconclusive`; it must not sound like a confirmed closeout.
In `multi-agent mode`, execution-path ambiguity alone does not justify waiting for the user when a discoverable default execution path already exists in the repository, prior notes, or runtime context.

## Preflight Blocked

If workspace isolation is unavailable, or `ascendc-remote-exec` is unavailable for the required remote execution path, the run is `preflight blocked` and must stop before hunter execution begins.
`preflight blocked` is not a mode and does not produce hunter verdicts.
Remote `probe / prepare / run / collect / cycle` remains part of `multi-agent mode`, but only when routed through `ascendc-remote-exec`.
