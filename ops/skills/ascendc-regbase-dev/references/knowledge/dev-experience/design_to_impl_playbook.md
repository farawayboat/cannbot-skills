# Design To Implementation Playbook

Use this playbook after the design direction is accepted and the next job is to turn that design into stable regbase implementation work without losing branch semantics.

## What A Design Must Already Answer

Do not start implementation work until the design answers these questions:

- What operator path is being built or changed?
- Which platform and branch are authoritative?
- What is the intended kernel dataflow?
- Which dtypes, shapes, and edge conditions matter first?
- What precision risks are already known?
- Is fusion reference reuse verified, weak, or absent?

If the design cannot answer these, return to scoping instead of filling gaps with implementation guesses.

## Handoff Checklist

Before implementation starts, translate the design into these concrete decisions:

1. Primary path: first branch or scenario to make work
2. Core data movement: where data enters, transforms, reduces, and exits
3. API boundary: which APIs are expected to be used and which are off-limits
4. Precision boundary: where fp32 intermediates or extra checks are required
5. Verification boundary: what compile, run, and precision evidence will prove the path

## Implementation Sequence

### Step 1: Reduce The First Slice

- Pick the smallest slice that proves the design.
- Prefer one branch, one key path, or one representative shape before adding variants.
- Keep test expectations close to the chosen slice.

### Step 2: Lock The Constraints

Cross-check the intended path against:

- [API Index](../api/index.md)
- [Patterns Index](../patterns/index.md)
- [Pitfalls Index](../pitfalls/index.md)

For current regbase cards, the most common first reads are:

- [Regbase API Whitelist](../api/regbase_api_whitelist.md)
- [Regbase API Reference](../api/regbase_api_reference.md)
- [Regbase API Sync](../api/regbase_api_sync.md)
- [Regbase Operator Patterns](../patterns/regbase_operator_patterns.md)
- [Precision Guide](../pitfalls/precision_guide.md)

### Step 3: Preserve Design Intent In The Implementation Plan

For each implementation step, record:

- what the step proves
- what assumption it depends on
- how it will be verified
- what must not change while making the step

This keeps the implementation aligned with the design instead of drifting into opportunistic edits.

### Step 4: Verify In Narrow Loops

Use this order:

1. compile viability
2. minimal run success
3. precision sanity
4. broader coverage only after the first path is stable

If the problem is now mainly numeric, switch to [[precision_debug_playbook]].
If the problem is now mainly review findings or regressions, switch to [[review_and_fix_playbook]].

## When To Split The Work

Split the implementation into multiple passes when:

- one pass would mix branch routing, API validation, and precision repair
- the design contains both greenfield regbase work and conditional fusion adaptation
- the first stable branch can be proven independently from later variants

## Stop Conditions

Stop and revisit the design when:

- implementation needs APIs not covered by the current regbase knowledge set
- required dataflow no longer matches the approved design
- the task becomes reference-driven but no verified source can be shown
- precision fixes would change the math contract rather than the implementation detail

## Delivery Pattern

The most reliable delivery pattern is:

1. design a narrow path
2. implement the smallest proof slice
3. validate compile/run/precision
4. review against branch semantics
5. widen only after the first slice is solid

## Related Documents

- [[index]]
- [[dev_workflow_playbook]]
- [[precision_debug_playbook]]
- [[review_and_fix_playbook]]
- [[fusion_task_playbook]]
- [[../api/index]]
- [[../patterns/index]]
- [[../pitfalls/index]]
- [[../api/regbase_api_whitelist]]
- [[../api/regbase_api_reference]]
- [[../api/regbase_api_sync]]
- [[../patterns/regbase_operator_patterns]]
- [[../pitfalls/precision_guide]]
