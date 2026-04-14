# Task Prompts

## 常规直调

Use this when the user wants a normal direct-invoke operator.

- Default to `ascend950 / regbase`
- Keep `ascend910b / membase` compatible
- Read [development-guide.md](./development-guide.md) first
- Prefer the team knowledge notes before shared skills

## 参考算子融合

Use this when the user starts from a reference operator.

- Read [reference-ops catalog](./references/reference-ops/catalog.md) first
- Then read [fusion selection rules](./references/reference-ops/fusion-selection.md)
- Keep the scope inside direct-invoke single-project work
- Record which team-owned note justified the reference choice

## Review Handoff

Before handoff, check [review-checklist.md](./references/review/review-checklist.md) and keep the reasoning short and factual.
