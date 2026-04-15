# Regbase Development Workflow Playbook

Use this playbook when a task has already entered the `ascend950 / regbase` branch and you need a stable end-to-end working style from scoping to delivery.

## Operating Goal

Keep the task small, stage-gated, and evidence-driven so regbase work does not drift into hallucinated APIs, premature fusion claims, or blind rewrite loops.

## Phase 1: Scope The Task

1. Confirm the task still belongs to direct-invoke single-project work.
2. Confirm the default path is `ascend950 / regbase`; keep `ascend910b / membase` only as compatibility context.
3. Decide whether the task is:
   - greenfield regbase development
   - verified reference-driven fusion
   - repair or debug work on an existing regbase path
4. Create a short task list early and keep it current while the task moves across stages.

## Phase 2: Load The Minimum Useful Context

Read in this order:

1. [Knowledge Index](../index.md)
2. [Patterns Index](../patterns/index.md) for structure and dataflow decisions
3. [API Index](../api/index.md) for allowed interfaces and sync rules
4. [Pitfalls Index](../pitfalls/index.md) for precision or branch-confusion risks
5. [Review Index](../../review/index.md) before review or sign-off

Only enter [Reference Ops](../../reference-ops/index.md) or [Template Index](../../../templates/index.md) after a verified reference-reuse path has been established.

## Phase 3: Produce A Designable Task

Before writing or revising implementation guidance, make sure the task has:

- a clear operator goal and math intent
- input, output, dtype, and shape assumptions
- a target platform and branch statement
- a known testing expectation
- a note on whether a reusable reference is verified, weak, or absent

If any of these are unclear, stop and narrow the task before implementation work expands.

## Phase 4: Move Through The Core Delivery Loop

### 4.1 Design

- Use [[design_to_impl_playbook]] when converting a settled design into implementation work.
- Prefer one stable kernel shape and one clear dataflow before adding variants.
- Keep precision-sensitive paths visible early instead of discovering them during final testing.

### 4.2 Implementation

- Start with the smallest branch that proves the design.
- Keep implementation choices inside verified API and pattern boundaries.
- Avoid broad rewrites when a local delta would preserve branch semantics.

### 4.3 Testing

- Verify compile, run, and precision in separate steps.
- Use minimal cases first, then widen only when the first path is stable.
- If precision fails, switch to [[precision_debug_playbook]] instead of guessing.

### 4.4 Review

- Run [Review Checklist](../../review/review-checklist.md) before claiming completion.
- For fusion tasks, also run [Fusion Review Checklist](../../review/fusion-review-checklist.md).
- If review finds structural issues, route into [[review_and_fix_playbook]].

## Phase 5: Escalation Rules

Stop and rescope when any of the following happens:

- the task no longer fits direct-invoke single-project scope
- the branch assumption changes away from `ascend950 / regbase`
- implementation needs APIs or patterns that are not verified in the current knowledge set
- fusion reuse is being claimed without a verified catalog match

## Deliverables By Stage

| Stage | Minimum output |
|---|---|
| Scope | task framing, branch statement, success criteria |
| Design | stable dataflow and implementation shape |
| Implementation | bounded code or guidance delta |
| Testing | compile, run, precision evidence |
| Review | checklist-based verdict and next action |
| Repair | targeted fix plan with regression guard |

## Common Failure Modes

- Reading too much broad context before scoping the exact question
- Treating membase habits as if they were regbase defaults
- Jumping into fusion adaptation before verifying reference strength
- Replacing focused fixes with large speculative rewrites

## Related Documents

- [[index]]
- [[design_to_impl_playbook]]
- [[precision_debug_playbook]]
- [[fusion_task_playbook]]
- [[review_and_fix_playbook]]
- [[../patterns/index]]
- [[../pitfalls/index]]
- [[../../review/index]]
