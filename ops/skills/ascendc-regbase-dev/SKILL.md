---
name: ascendc-regbase-dev
description: Use when a task has already been routed into the Ascend C regbase branch and needs regbase-specific API guidance, implementation patterns, pitfalls, development experience, or open-source candidate lookup for ascend950 work. Trigger on explicit regbase design, regbase development, regbase review, or open-source operator comparison in a regbase context. If the operator table does not contain a useful candidate, stay on the regbase path and continue with manual or greenfield regbase design instead of claiming reusable reference code exists.
---

# Ascend C Regbase Development

This skill is the shared knowledge pack for tasks that have already entered the `regbase` branch in the team workflow. It does not decide branch routing by itself. Its job is to provide a reliable regbase-oriented reading path across API constraints, implementation patterns, pitfalls, engineering experience, lightweight open-source candidate lookup, and reusable design templates.

The `reference-ops` subtree is intentionally lightweight. A name match or a basic-type match in the operator table is only a retrieval lead. It is not evidence that the source implementation can be copied, fused, or reused without a fresh regbase-specific design judgment.

## When To Use

Use this skill when:

- the task is already confirmed as `ascend950 / regbase` work
- the user explicitly asks for regbase design, development, review, or debugging guidance
- the agent needs regbase-specific API constraints instead of generic direct-invoke assumptions
- the task needs regbase implementation patterns, pitfalls, or development experience before coding or repair
- the task needs a lightweight open-source operator lookup to identify inspection candidates in a regbase workflow
- the task needs a structured fusion design record after a regbase direction has already been chosen

Do not use this skill as a generic replacement for the default `ops-direct-invoke` path. If the task has not been routed into the regbase branch, follow the team workflow first and only load this skill when the regbase branch is actually in scope.

## Reading Order

1. Read `references/index.md` first for global entry points.
2. Read `references/knowledge/index.md` when you need to choose between API, patterns, pitfalls, or development experience.
3. Read `references/knowledge/api/index.md` for API guardrails, allowed operations, synchronization, and runtime-facing constraints.
4. Read `references/knowledge/patterns/index.md` for regbase implementation structure, tiling, reduction, broadcast, and kernel design patterns.
5. Read `references/knowledge/pitfalls/index.md` when the task involves repair, debugging, precision drift, API misuse, or regbase-vs-membase confusion.
6. Read `references/knowledge/dev-experience/index.md` when the problem is about engineering judgment, route selection, build habits, context recovery, or performance-oriented implementation habits.
7. Read `references/reference-ops/open_source_operator_table.md` only when you need candidate lookup against open-source operators.
8. Read `references/templates/index.md` only when the task needs a written fusion adaptation artifact.

If `references/reference-ops/open_source_operator_table.md` does not yield a useful candidate, remain on the regbase branch and continue with manual or greenfield regbase design. Do not imply that a reusable open-source reference exists when the table only offers weak or superficial matches.

## Asset Map

- `references/index.md`: top-level retrieval map for agentic navigation.
- `references/knowledge/api/`: regbase API reference, whitelist, synchronization notes, and API-adjacent best practices.
- `references/knowledge/patterns/`: regbase operator structure, tiling patterns, reduction patterns, broadcast patterns, and kernel design patterns.
- `references/knowledge/pitfalls/`: common traps, symptom-to-cause lookup, API misuse cases, precision failure modes, and regbase-vs-membase confusion points.
- `references/knowledge/dev-experience/`: distilled engineering experience, route selection heuristics, build habits, performance practices, and high-signal implementation notes.
- `references/reference-ops/open_source_operator_table.md`: lightweight open-source operator table with operator name, basic type, and code path for candidate inspection.
- `references/templates/`: reusable regbase fusion design templates.

## Guardrails

- Treat this skill as a regbase-specific supplement, not as the owner of team-level workflow routing.
- Prefer the indexed reading path. Do not load the entire subtree when one index can route you to the right branch.
- Do not treat a candidate from `open_source_operator_table.md` as proof of direct reusability. The table exists for inspection and comparison, not for automatic reuse decisions.
- Keep platform reasoning explicit. If a note comes from compatibility experience rather than the primary `ascend950 / regbase` path, say so.
- When no strong open-source candidate exists, keep the task in the regbase branch and continue with manual or greenfield design instead of forcing a weak analogy.
