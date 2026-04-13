# Recheck Rules

The master agent decides the final outcome only after an independent recheck.

## Outcome Levels

- `confirmed_fixed`: the runtime symptom is gone in a clean workspace and the unseen verification case passes
- `confirmed_unblocked`: the runtime symptom is gone in a clean workspace, but no verify command exists for the case
- `candidate_fixed`: the subagent's local fix looks plausible, but the master recheck was not completed

## Recheck Requirements

- Use a clean workspace
- Apply the candidate patch, not the subagent cache
- Run build before run
- Run verify when available
- Reject any result that depends only on the subagent report

## Stop Rule

If a new round does not add new evidence, stop and escalate instead of looping on the same guess.
