# Runtime Modes

## Multi-Agent Mode

`ascendc-precision-hunter` is a `multi-agent mode` skill.
The expected execution path uses official hunter subagents, one isolated workspace per hypothesis, and merged child reports.

To describe a run as `multi-agent mode`, the session should have:

- a declared symptom kind
- one completed symptom-specific `Scout Burst` observation before dispatch
- the symptom reclassified if scout evidence contradicts the current symptom kind
- `3-5` mutually distinct hypotheses
- a two-wave pursuit plan that still requires `attempt + verify` closure for every active hypothesis
- one isolated workspace per hypothesis
- one dispatched subagent per hypothesis
- merged child reports
- clean recheck before any `confirmed_*` closeout

## Preflight Note

If delegation, workspace isolation, authorization, or the official hunter subagent contract is unavailable, record a preflight note and treat the run as limited rather than fully compliant.
`preflight blocked` is a note, not a mode.
