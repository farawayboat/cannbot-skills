# Subagent Contract

## Hunter Execution Requirement

This contract describes the expected hunter execution shape.
For each active hypothesis, the master assigns exactly:

- one hypothesis payload
- one isolated workspace
- one report path
- one subagent

If a hypothesis has no dispatched subagent, the run is incomplete.
If the official hunter subagent contract cannot be satisfied, record the limitation and avoid claiming a full hunter execution.

`Scout Burst` output is owned by `斥候：猎鹰`. Hypothesis pursuit is owned by `前锋：猎犬`.

## Official Hunter Subagents

An official hunter subagent must have:

- a hunter-defined role
- a hypothesis payload
- a hunter-compatible prompt payload
- an isolated workspace
- a report path
- a hunter-compatible structured report
- a maximum of three attempts

External specialists may assist only when wrapped as a contract-compatible adapter.
An external specialist that is not contract-bound to the hunter role, hypothesis payload, prompt, workspace, report path, report expectations, and three-attempt limit should not be treated as an official hunter subagent.

## Roles

- `斥候：猎鹰` captures symptom-specific scout evidence, validates or refutes the current symptom kind, and recommends reclassification when the burst contradicts the active note.
- `前锋：猎犬` owns a single hypothesis, drives `attempt + verify`, and keeps the hypothesis moving toward `fixed`, `refuted`, `reclassified`, or `escalated`.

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
Every `前锋：猎犬` attempt must close the loop with `attempt + verify`; an unverified attempt is incomplete.
If a hypothesis is refuted, keep the disconfirming evidence in the final report instead of deleting it during closeout.
The master merges child reports with `scripts/report_merge.py`, so preserving `summary`, `next_step`, and refuting evidence is part of the contract, not optional polish.
