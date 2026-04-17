# Recheck Rules

The master agent decides the final outcome only after an independent recheck.
The recheck stage is part of `multi-agent mode` closeout. A clean recheck without the preceding master/subagent loop does not upgrade a `single-agent mode` run into `multi-agent mode`.

## Outcome Levels

- `confirmed_fixed`: the runtime symptom is gone in a clean workspace and the unseen verification case passes
- `confirmed_unblocked`: the runtime symptom is gone in a clean workspace, but no verify command exists for the case
- `candidate_fixed`: the merged child reports identify a plausible fix, but the master recheck was not completed

## Recheck Requirements

- Use a clean workspace
- Apply the candidate patch, not the subagent cache
- Run build before run
- Require the expected output files to exist after run; missing outputs count as recheck failure
- Recheck against the mandatory case set:
  - the minimal failing case
  - at least one unseen case
  - a regression subset
- Run verify when available
- Reject any result that depends only on the subagent report

## Outcome Scope

- `confirmed_unblocked` is only valid for runtime-anomaly symptoms: `AIC error`, `hang`, `timeout`, or `no-output`
- Numeric issues must use `confirmed_fixed` or `candidate_fixed` depending on whether the unseen case and verify step pass
- Numeric issues must not be labeled `confirmed_unblocked`
- `confirmed_fixed` requires build, run, required outputs, and verify to pass
- `confirmed_unblocked` requires build, run, and required outputs to pass, with no verify command available
- `confirmed_fixed` and `confirmed_unblocked` are `multi-agent mode` closeout outcomes only

## Stop Rule

If a new round does not add new evidence, stop and escalate instead of looping on the same guess.
