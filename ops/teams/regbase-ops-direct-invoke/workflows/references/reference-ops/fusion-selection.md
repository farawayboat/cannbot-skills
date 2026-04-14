# Fusion Selection Rules

Use a reference operator when the math, data flow, and platform are close enough to reuse the verified pattern.

## Selection criteria

Choose a reference only when all of the following are true:

- the target task is still direct-invoke single-project work
- the platform matches the branch you are targeting
- the data flow is close enough to reuse the reference structure
- the precision risk is understood and can be handled with the team precision guide

## Decision order

1. Prefer the closest verified match from [Reference Operator Catalog](./catalog.md).
2. If the match is strong, adapt the pattern and record the delta in `case-notes/`.
3. If the match is weak, fall back to the normal direct-invoke workflow.
4. If the task crosses into non-direct-invoke scope, stop and re-scope it.

## What to record

For each fusion selection, write down:

- source reference operator
- target operator
- platform
- what was reused
- what changed
- any precision or API risk

See also:

- [Reference operator catalog](./catalog.md)
