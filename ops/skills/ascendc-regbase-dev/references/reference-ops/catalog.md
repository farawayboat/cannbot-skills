# Reference Operator Catalog

This catalog is a curated markdown subset extracted from the legacy `operator_catalog.json`. It is maintained as a human-reviewed reference list rather than a generated runtime asset.

This catalog indexes the team-owned reference operators that can seed fusion work.

## Purpose

Reference operators are the first choice when a direct-invoke task is really a fusion adaptation rather than a brand-new math path. The catalog keeps the selection process local to the team and avoids drifting into unrelated shared guidance.

## How to use

1. Identify the closest verified source operator.
2. Confirm the platform matches the target default:
   - `ascend950 / regbase`
   - or the supported fallback `ascend910b / membase`
3. Record the source note or case path before implementation.
4. If no reference operator is close enough, use the normal direct-invoke workflow instead.

## Catalog entries

Add one row per verified reference operator:

| Reference | Platform | Use case | Notes |
|---|---|---|---|
| `TODO` | `ascend950 / regbase` | regbase-first elementwise or norm fusion | add after verification |
| `TODO` | `ascend910b / membase` | membase-compatible fallback case | add after verification |

See also:

- [Fusion selection rules](./fusion-selection.md)
- [Case notes](./case-notes/README.md)
