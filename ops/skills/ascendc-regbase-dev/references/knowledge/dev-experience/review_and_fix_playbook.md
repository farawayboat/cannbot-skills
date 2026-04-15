# Review And Fix Playbook

Use this playbook when implementation or design review has produced findings and the task now needs a disciplined repair loop instead of ad-hoc changes.

## Repair Goal

Turn findings into targeted fixes that preserve regbase branch semantics, avoid regression, and do not inflate weak evidence into broad completion claims.

## Phase 1: Classify The Finding

Sort each finding into one primary bucket:

- branch or platform semantics
- API misuse or unsupported assumption
- implementation structure mismatch
- precision or numeric stability issue
- fusion claim or reference-strength issue
- review hygiene or missing evidence

Fix in that order. Branch-semantic and correctness issues come before cleanup or convenience edits.

## Phase 2: Rebuild The Local Context

Before editing, reload only the documents needed for the finding:

1. [Review Index](../../review/index.md)
2. [Knowledge Index](../index.md)
3. [Patterns Index](../patterns/index.md) or [API Index](../api/index.md) if the finding is implementation-facing
4. [Pitfalls Index](../pitfalls/index.md) if the finding smells like repair or debug work
5. [Reference Ops Index](../../reference-ops/index.md) only if the finding is about fusion reuse

This prevents repair loops from dragging in unrelated context and expanding the diff.

## Phase 3: Decide The Smallest Valid Fix

For each finding, answer:

- what exact statement or behavior is wrong?
- what is the smallest change that corrects it?
- what must remain unchanged to preserve branch semantics?
- how will the fix be verified?

If the answer requires large rewrites, re-evaluate whether the underlying design is still valid.

## Phase 4: Apply The Fix In Narrow Loops

The preferred repair loop is:

1. change one issue
2. verify the affected path
3. rerun the local checklist
4. move to the next issue

Avoid batching unrelated fixes unless a single root cause clearly explains all of them.

## Phase 5: Special Cases

### Precision-Oriented Findings

Switch into [[precision_debug_playbook]] when:

- the finding is really a numeric mismatch
- the fix is uncertain without locating the first divergence
- the likely repair touches cast timing, reduction order, or sync behavior

### Fusion-Oriented Findings

Switch into [[fusion_task_playbook]] when:

- review questions whether the reference is actually verified
- the adapted task has drifted away from the original source
- template usage may no longer be allowed

## Phase 6: Close The Repair Loop

Before claiming the finding is resolved, confirm:

- the original issue is addressed directly
- no new branch or platform ambiguity was introduced
- manual or greenfield wording is preserved when no verified reference exists
- the relevant review checklist now passes

If a fix changes the task story, update the summary so the user sees the new truth rather than the old assumption.

## What Not To Do

- do not fix review comments by broadening the task scope
- do not silently preserve outdated fusion claims
- do not mix cleanup with correctness fixes if that makes verification unclear
- do not answer a precision finding with cosmetic restructuring

## Related Documents

- [[index]]
- [[dev_workflow_playbook]]
- [[design_to_impl_playbook]]
- [[precision_debug_playbook]]
- [[fusion_task_playbook]]
- [[../../review/index]]
- [[../../review/review-checklist]]
- [[../../review/fusion-review-checklist]]
- [[../pitfalls/index]]
