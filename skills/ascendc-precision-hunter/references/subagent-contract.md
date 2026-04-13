# Subagent Contract

## Input

Each subagent receives:

- One hypothesis payload
- One isolated workspace path
- One report path
- A maximum of three attempts
- A rendered prompt whose observation plan is already expanded into an ordered checklist

## Output

Each subagent must return a structured report that includes:

- hypothesis id
- optional hypothesis title
- attempt summaries
- files changed
- build or run evidence, with at least one of the two per attempt
- final verdict using the round merge contract: `confirmed_fixed`, `confirmed_unblocked`, `candidate_fixed`, `inconclusive`, or `refuted`
- patch summary
- `next_step` guidance that the master can preserve even when the hypothesis is later refuted

## Hard Limits

- No access to other workspaces
- No access to `memory` writes
- No nested subagent dispatch
- No infinite retry loop

## Evidence Expectations

Each attempt should leave a traceable diff and a clear explanation of the observation that changed the verdict.
If a build fails before execution, the attempt report may include only `build` evidence for that attempt. If the build succeeds and the run fails, include both build and run evidence when available.
If a hypothesis is refuted, keep the disconfirming evidence in the final report instead of deleting it during closeout.
