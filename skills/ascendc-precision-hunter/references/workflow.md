# Workflow

This skill runs as a master/subagent loop.

1. Restore or initialize `state.json`.
2. Classify the symptom into `numeric_mismatch`, `aic_error`, `hang_timeout`, `no_output`, or `mixed`.
3. Build up to three mutually distinct hypotheses.
4. Prepare one isolated workspace per hypothesis.
5. Dispatch one subagent per hypothesis with a hard three-attempt limit.
6. Collect structured reports and decide which hypothesis deserves master recheck.
7. Recheck in a clean workspace before claiming `confirmed_fixed` or `confirmed_unblocked`.
8. Write the final result back to `memory`, including counter-examples when a path fails.

The master agent owns the session state. Subagents only work inside their assigned workspace and never read or mutate shared state.
