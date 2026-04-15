# Development Experience Index

This subtree holds workflow-level regbase playbooks for moving from task framing to implementation, debugging, fusion handling, and review-driven repair.

## Document List

- [Development Workflow Playbook](./dev_workflow_playbook.md)
- [Design To Implementation Playbook](./design_to_impl_playbook.md)
- [Precision Debug Playbook](./precision_debug_playbook.md)
- [Fusion Task Playbook](./fusion_task_playbook.md)
- [Review And Fix Playbook](./review_and_fix_playbook.md)

## By Workflow Phase

- Scope and stage planning: [Development Workflow Playbook](./dev_workflow_playbook.md)
- Accepted design to first stable implementation slice: [Design To Implementation Playbook](./design_to_impl_playbook.md)
- Delivery flow across design, implementation, testing, and review: [Development Workflow Playbook](./dev_workflow_playbook.md)

## By Debugging Phase

- Confirm whether the issue is precision-only: [Precision Debug Playbook](./precision_debug_playbook.md)
- Escalate from quick checks to binary isolation: [Precision Debug Playbook](./precision_debug_playbook.md)
- Hand a numeric finding back into a repair loop: [Review And Fix Playbook](./review_and_fix_playbook.md)

## By Fusion Phase

- Decide whether the task has a strong, weak, or absent reference match: [Fusion Task Playbook](./fusion_task_playbook.md)
- Move from verified reference reuse into adaptation work: [Fusion Task Playbook](./fusion_task_playbook.md)
- Re-check fusion claims during sign-off: [Review And Fix Playbook](./review_and_fix_playbook.md)

## By Review And Fix Phase

- Run a narrow repair loop after findings: [Review And Fix Playbook](./review_and_fix_playbook.md)
- Rebuild the right context before fixing: [Development Workflow Playbook](./dev_workflow_playbook.md)
- Re-route precision findings or fusion findings into specialized loops: [Precision Debug Playbook](./precision_debug_playbook.md), [Fusion Task Playbook](./fusion_task_playbook.md)

## When To Read This

- Read this when the question is about execution flow, repair flow, or handoff discipline rather than raw API lookup.
- Read this when the task needs an operational answer to “what do I do next?” inside the regbase branch.
- Read this when review, debugging, or fusion reuse needs a playbook instead of another theory note.

## Related Documents

- [[../index]]
- [[dev_workflow_playbook]]
- [[design_to_impl_playbook]]
- [[precision_debug_playbook]]
- [[fusion_task_playbook]]
- [[review_and_fix_playbook]]
- [[../../review/index]]
- [[../../reference-ops/index]]
- [[../../../templates/index]]
