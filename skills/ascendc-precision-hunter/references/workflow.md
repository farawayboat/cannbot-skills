# Workflow

This skill runs as a master/subagent loop.

1. Restore or initialize `state.json`.
2. Classify the symptom into `numeric_mismatch`, `aic_error`, `hang_timeout`, `no_output`, or `mixed`.
3. Build up to three mutually distinct hypotheses.
4. Prepare one isolated workspace per hypothesis.
5. Render one prompt per hypothesis with `scripts/render_subagent_prompt.py`, including the ordered observation plan and the hard attempt limit.
6. Dispatch one subagent per hypothesis with a hard three-attempt limit.
7. Collect structured reports, merge them with `scripts/report_merge.py`, and use the merged verdict ordering `confirmed_fixed > confirmed_unblocked > candidate_fixed > inconclusive > refuted`.
8. Recheck in a clean workspace before claiming `confirmed_fixed` or `confirmed_unblocked`.
9. Write the final result back to `memory`, including counter-examples when a path fails and the refuted guidance that should survive into the session report.

The master agent owns the session state. Subagents only work inside their assigned workspace and never read or mutate shared state.
