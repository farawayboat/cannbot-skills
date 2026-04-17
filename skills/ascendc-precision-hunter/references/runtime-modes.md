# Runtime Modes

## Default Rule

This skill defaults to `full mode`.
In Codex, if subagent dispatch and workspace isolation are available and the user has not forbidden them, the master must use them.

## Authorization Rule

If the current runtime or policy requires explicit user approval before dispatching subagents, the master must ask first.
Do not silently switch to `degraded mode` just because approval is needed.
Until the user answers, the session is waiting for `full mode` authorization, not `degraded mode`.

## Full Mode

To declare `full mode`, the session must have:

- a declared symptom kind
- `1-3` mutually distinct hypotheses
- one isolated workspace per hypothesis
- one dispatched subagent per hypothesis
- merged child reports
- clean recheck before any `confirmed_*` closeout

Allowed closeout claims:

- `candidate_fixed` after merged child reports but before clean recheck
- `confirmed_fixed` only after clean recheck with the required verify step
- `confirmed_unblocked` only after clean recheck for runtime-anomaly symptoms with no verify command

## Degraded Mode

Enter `degraded mode` only when:

- the runtime cannot dispatch subagents
- the runtime cannot provide isolated workspaces
- policy forbids delegation
- the user explicitly forbids subagents
- required authorization was requested and denied

Required disclosure:

- say `degraded mode` explicitly
- say why `full mode` is unavailable
- say which `full mode` artifacts are missing
- label all findings `provisional` or `partial`
- say what is needed to resume `full mode`

Forbidden claims in `degraded mode`:

- "the skill was fully executed"
- `confirmed_fixed`
- `confirmed_unblocked`
- any statement implying merged child-report evidence exists when it does not

Use narrative labels such as `provisional candidate` or `partial diagnosis` instead of formal closeout verdicts when the run is degraded.
