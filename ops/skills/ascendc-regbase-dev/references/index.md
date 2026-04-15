# Ascend C Regbase Knowledge Index

This is the global retrieval entry for `ascendc-regbase-dev`, organized so agents can enter by stage, knowledge type, platform context, or common question.

`reference-ops` and `templates` are conditional subtrees. Do not treat them as default entry points unless the task is already in a verified reference-operator reuse or reference-driven fusion path.

## By Task Stage

- Branch entry and scoping: [[knowledge/index]], [[review/index]]
- Design and walkthrough: [[knowledge/index]], [[knowledge/patterns/index]]
- Implementation: [[knowledge/api/index]], [[knowledge/patterns/index]]
- Review: [[review/index]], [[knowledge/pitfalls/index]]
- Repair and debugging: [[knowledge/pitfalls/index]], [[knowledge/dev-experience/index]]
- Verified reference-operator reuse or reference-driven fusion: [[reference-ops/index]], [[../templates/index]], [[review/index]]

## By Knowledge Type

- Core knowledge hub: [[knowledge/index]]
- API constraints and signatures: [[knowledge/api/index]]
- Regbase implementation patterns: [[knowledge/patterns/index]]
- Pitfalls and precision risks: [[knowledge/pitfalls/index]]
- Workflow and execution support: [[knowledge/dev-experience/index]]
- Verified reference operator reuse only: [[reference-ops/index]]
- Review checklists: [[review/index]]
- Fusion adaptation templates for verified reference-driven work only: [[../templates/index]]

## By Platform Context

- `ascend950 / regbase` primary path: [[knowledge/api/index]], [[knowledge/patterns/index]], [[review/index]]
- `ascend910b / membase` compatibility context: [[knowledge/index]], [[knowledge/pitfalls/index]], [[review/index]]
- Verified reference-driven fusion context: [[reference-ops/index]], [[../templates/index]], [[review/index]]

## Common Questions

- Which APIs are safe to start from in regbase? [[knowledge/api/index]]
- How should I structure a regbase kernel or MicroAPI chain? [[knowledge/patterns/index]]
- Where do precision and numeric stability issues usually come from? [[knowledge/pitfalls/index]]
- When can I reuse a reference operator for fusion? [[reference-ops/index]]
- What should I check before signing off a design or patch? [[review/index]]
- What should I use to record a verified fusion adaptation? [[../templates/index]]

## Related Documents

- [[knowledge/index]]
- [[review/index]]
