# Fusion Selection Rules

Use a reference operator only when the math, data flow, and platform match a verified pattern that is explicitly listed in the catalog. If no verified match is available, stay on the regbase branch and continue with manual/greenfield regbase design.

## Selection criteria

Choose a reference only when all of the following are true:

- the target task is still direct-invoke single-project work
- the platform matches the branch you are targeting
- the data flow is close enough to reuse the reference structure
- the precision risk is understood and can be handled with the team precision guide
- the catalog contains a verified match; otherwise do not force a fusion reuse path

## Decision order

1. Check whether [Reference Operator Catalog](./catalog.md) contains a verified match.
2. If a verified match exists and is strong, adapt the pattern and record the delta in `case-notes/`.
3. If no verified match exists or the match is weak, stay in the regbase branch and continue with manual/greenfield regbase design.
4. If the task crosses into non-direct-invoke scope, stop and re-scope it.

## What to record

For each fusion selection, write down:

- verified source reference operator, if one exists
- target operator
- platform
- what was reused
- what was rewritten because no verified reusable match existed
- any precision or API risk

See also:

- [Reference operator catalog](./catalog.md)
