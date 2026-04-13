# Subagent Contract

## Input

Each subagent receives:

- One hypothesis payload
- One isolated workspace path
- One report path
- A maximum of three attempts

## Output

Each subagent must return a structured report that includes:

- hypothesis id
- attempt summaries
- files changed
- build or run evidence
- final verdict
- patch summary

## Hard Limits

- No access to other workspaces
- No access to `memory` writes
- No nested subagent dispatch
- No infinite retry loop

## Evidence Expectations

Each attempt should leave a traceable diff and a clear explanation of the observation that changed the verdict.
