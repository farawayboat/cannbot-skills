# Knowledge Verification Standards

## Purpose

This document defines the standards for knowledge to be included as `verified: true` atomic notes.
Only verified notes are compiled into `compiled/` files for AI consumption.
Unverified material lives in `draft/` and is managed via Obsidian.

## Verification Criteria

Each entry must satisfy at least one:

| Criterion | Evidence Required | Applies To |
|-----------|-------------------|------------|
| SDK Header Match | API name found in `$ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include/` with matching declaration | api notes |
| Real Compilation Evidence | Actual compiler error message or successful build log | pitfall notes |
| Real Precision Case | Specific operator name + precision test result (max_abs_err, cosine_sim) | pitfall notes |
| Official Documentation | Direct quote or paraphrase with CANN doc section reference | hardware notes |

## How It Works

1. Edit/add notes in `notes/` with proper frontmatter (see below)
2. Set `verified: true` only when evidence criteria are met
3. On `git commit`, pre-commit hook runs `compile_knowledge.py`
4. `compiled/` is regenerated from all `verified: true` notes
5. AI agents read `compiled/` files

## Frontmatter Template

```yaml
---
type: api | pitfall | hardware
platform: 950-regbase | 910b-membase | common | 950 | 910b
verified: true | false
tags: [type, verified]
---
```

## Adding New Knowledge

- Real development findings (compilation errors, precision issues) → add to `notes/` with `verified: true`
- Speculative or AI-generated knowledge → add to `draft/` with Obsidian tag `#unverified`
- Never set `verified: true` without evidence

## Tools

- `python scripts/fusion_ops/verify_whitelist.py` — Validate API names against SDK headers
- `python scripts/fusion_ops/compile_knowledge.py` — Compile notes → merged files
- `python scripts/fusion_ops/classify_knowledge.py` — Classify and triage draft files
