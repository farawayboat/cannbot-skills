# Subagent Contract

## Full Mode Requirement

This contract is mandatory in `multi-agent mode`.
For each active hypothesis, the master assigns exactly:

- one hypothesis payload
- one isolated workspace
- one report path
- one subagent

If a hypothesis has no dispatched subagent, the session is not `multi-agent mode` and the master must explain why.

## Input

Each subagent receives:

- One hypothesis payload
- One isolated workspace path
- One report path
- A maximum of three attempts
- A rendered prompt whose observation plan is already expanded into an ordered checklist

## Required Output

Each subagent must write a structured report that satisfies `assets/schemas/subagent_report.schema.json`.
Minimum top-level fields:

- `hypothesis_id`
- `verdict`
- `attempts`
- `files_changed`
- `patch_summary`

Each attempt entry must include:

- `attempt_index`
- `summary`
- `diff_ref`
- `verdict`
- at least one of `build_log_ref` or `run_log_ref`

Recommended merge-friendly fields:

- `title`
- `summary`
- `next_step`
- `evidence`

## Hard Limits

- No access to other workspaces
- No access to `memory` writes
- No nested subagent dispatch
- No infinite retry loop

## Evidence Expectations

Each attempt should leave a traceable diff and a clear explanation of the observation that changed the verdict.
If a build fails before execution, the attempt report may include only `build` evidence for that attempt. If the build succeeds and the run fails, include both build and run evidence when available.
If a hypothesis is refuted, keep the disconfirming evidence in the final report instead of deleting it during closeout.
The master merges child reports with `scripts/report_merge.py`, so preserving `summary`, `next_step`, and refuting evidence is part of the contract, not optional polish.
