# Regbase Ops Direct Invoke Development Guide

## Scope

- This team stays inside direct-invoke single-project work.
- Default platform is `ascend950 / regbase`.
- `ascend910b / membase` remains supported.
- Team-owned knowledge and reference assets come before shared skills.

## Working Order

1. Read the team knowledge notes first:
   - [950 regbase API reference](./references/knowledge/950_regbase_api_reference.md)
   - [910b membase API reference](./references/knowledge/910b_membase_api_reference.md)
2. For fusion tasks, read the reference-operator assets:
   - [Reference operator catalog](./references/reference-ops/catalog.md)
   - [Fusion selection rules](./references/reference-ops/fusion-selection.md)
3. Use the shared mainline kernel agents only when you need role execution:
   - `ops/agents/ascendc-kernel-architect.md`
   - `ops/agents/ascendc-kernel-developer.md`
   - `ops/agents/ascendc-kernel-reviewer.md`
4. Check the review gate before handoff:
   - [Review checklist](./references/review/review-checklist.md)

## Guardrails

- Do not assume the old `ops-direct-invoke` team layout.
- Do not broaden the scope beyond direct-invoke and reference-driven fusion work.
- Do not replace team-owned references with shared skills when a local note already exists.
