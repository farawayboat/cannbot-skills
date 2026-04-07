# Knowledge Verification Standards

## Purpose

This document defines the standards for knowledge to be included in `verified/`.
Only knowledge meeting these standards is consumed by the AI agent system.
Everything else lives in `draft/` and is managed via Obsidian.

## Verification Criteria

Each entry must satisfy at least one:

| Criterion | Evidence Required | Applies To |
|-----------|-------------------|------------|
| SDK Header Match | API name found in `$ASCEND_HOME_PATH/ascend-toolkit/latest/asc/include/` with matching declaration | api_whitelist |
| Real Compilation Evidence | Actual compiler error message or successful build log | pitfalls |
| Real Precision Case | Specific operator name + precision test result (max_abs_err, cosine_sim) | pitfalls |
| Official Documentation | Direct quote or paraphrase with CANN doc section reference | hardware_spec |

## Verification Tools

- `python scripts/fusion_ops/verify_whitelist.py` — Automated API whitelist validation against SDK headers
- `python scripts/fusion_ops/classify_knowledge.py` — Classify and triage knowledge files

## Verification Process

1. Draft knowledge lives in `draft/` with Obsidian tag `#unverified`
2. During verification, tag changes to `#verifying`
3. Run `verify_whitelist.py` for API entries
4. Manual review for pitfalls and hardware specs
5. Verified entries are extracted to `verified/` files
6. Draft entry is tagged `#migrated` with link to verified location

## Adding New Knowledge

- New knowledge from real development (compilation errors, precision issues) goes directly to `verified/` if it meets criteria
- Speculative or AI-generated knowledge goes to `draft/` for later verification
- Never add unverified content to `verified/`

## File Formats

See each verified file's header for its specific format requirements:
- `api_whitelist_*.md` — Each API must have `SDK 来源` field
- `pitfalls.md` — Each entry must have `case` field with real evidence
- `hardware_spec.md` — Each fact must have `来源` citation
