# Fusion Task Playbook

Use this playbook when the task may reuse a reference operator or adapt an existing fusion pattern inside the regbase branch.

## Core Rule

Treat fusion reuse as conditional, not default. A fusion path is reusable only when a verified reference operator exists and the target task is close enough to adapt safely.

## Phase 1: Decide Which Fusion Situation You Are In

Classify the task into one of three states:

### State A: Verified Strong Match

All of the following are true:

- [Reference Operator Catalog](../../reference-ops/catalog.md) contains a verified entry
- platform and branch match the target task
- math and dataflow are close enough to reuse structure
- precision risk is understood

### State B: Weak Or Partial Match

Some reference material looks similar, but at least one of the following is true:

- the catalog does not mark it as verified
- math or dataflow differs in a way that changes correctness risk
- the target path would need broad rewrites rather than adaptation

### State C: No Match

No verified candidate exists, or the task is clearly outside the current catalog.

## Phase 2: Choose The Correct Path

### For State A

1. Read [Reference Ops Index](../../reference-ops/index.md).
2. Apply [Fusion Selection Rules](../../reference-ops/fusion-selection.md).
3. Record what is reused and what must be rewritten.
4. Use [Fusion Design Template](../../../templates/regbase-fusion-design-template.md) only after the verified path is confirmed.

### For State B

1. Do not advertise the task as reference-backed.
2. Extract only high-signal ideas from the candidate.
3. Keep the task in the regbase branch as manual or greenfield design.
4. Reframe the task around [Patterns Index](../patterns/index.md) and [Review Index](../../review/index.md).

### For State C

1. Stay on the regbase branch.
2. Design as manual or greenfield work.
3. Do not use the fusion template.
4. Do not claim reusable reference coverage in review or summary text.

## Phase 3: Adapt Without Losing Control

When a verified match exists, adaptation should answer four questions:

- what exact structure is being reused?
- what exact structure is being rewritten?
- where is the main precision risk?
- what evidence will prove this is still a valid regbase path?

If these cannot be stated clearly, the reference is not strong enough to drive the task.

## Phase 4: Review The Fusion Claim

Before sign-off, verify:

- the reference really was verified
- the final task stayed within direct-invoke single-project scope
- the branch remained `ascend950 / regbase`
- review can explain the delta between source and target without hand-waving

Use [Fusion Review Checklist](../../review/fusion-review-checklist.md) for this pass.

## Red Flags

- "It looks close enough" without a verified catalog entry
- using the fusion template before the reference path is proven
- switching from weak reference to full reuse claim mid-task
- preserving a reference claim after implementation has diverged too far

## Exit Outcomes

| Outcome | Meaning |
|---|---|
| Verified adaptation | strong match, bounded delta, template allowed |
| Manual regbase design | weak or absent match, no reuse claim |
| Rescope required | task is no longer a direct-invoke regbase fusion problem |

## Related Documents

- [[index]]
- [[dev_workflow_playbook]]
- [[design_to_impl_playbook]]
- [[review_and_fix_playbook]]
- [[../../reference-ops/index]]
- [[../../reference-ops/catalog]]
- [[../../reference-ops/fusion-selection]]
- [[../../review/fusion-review-checklist]]
- [[../../../templates/regbase-fusion-design-template]]
