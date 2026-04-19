# Runtime Modes

## Default Rule

This skill defaults to `multi-agent mode`.
In Codex, if subagent dispatch and workspace isolation are available and the user has not forbidden them, the master must use them.

## Authorization Rule

If the current runtime or policy requires explicit user approval before dispatching subagents, the master must ask first.
Do not silently switch to `single-agent mode` just because approval is needed.
Until the user answers, the session is waiting for `multi-agent mode` authorization, not `single-agent mode`.

## Multi-Agent Mode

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

If verify is blocked or cannot be completed, the run stays explicitly provisional or partial rather than sounding like a normal happy-path closeout.
In `multi-agent mode`, execution-path ambiguity alone does not justify waiting for the user when a discoverable default execution path already exists in the repository, prior notes, or runtime context.

## Single-Agent Mode

Enter `single-agent mode` only when:

- the runtime cannot dispatch subagents
- the runtime cannot provide isolated workspaces
- policy forbids delegation
- the user explicitly forbids subagents
- required authorization was requested and denied

Required disclosure:

- say `single-agent mode` explicitly
- say why `multi-agent mode` is unavailable
- say which `multi-agent mode` artifacts are missing
- label all findings `provisional` or `partial`
- say what is needed to resume `multi-agent mode`

Forbidden claims in `single-agent mode`:

- "the skill was fully executed"
- `confirmed_fixed`
- `confirmed_unblocked`
- any statement implying merged child-report evidence exists when it does not

Use narrative labels such as `provisional candidate` or `partial diagnosis` instead of formal closeout verdicts when the run is single-agent.
