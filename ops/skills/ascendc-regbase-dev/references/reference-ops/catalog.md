# Reference Operator Catalog

This catalog is a curated scaffold extracted from the legacy `operator_catalog.json`. It is maintained as a human-reviewed reference list rather than a generated runtime asset.

This catalog may not yet contain any verified reference operators. If no verified entry is available, treat this as a placeholder and fall back to the normal direct-invoke workflow.

## Purpose

Reference operators are only used when a direct-invoke task already has a verified match that can be reused. The catalog keeps the selection process local to the skill and avoids drifting into unrelated guidance.

## How to use

1. Identify a verified source operator only if one is explicitly listed.
2. Confirm the platform matches the target default:
   - `ascend950 / regbase`
   - or the supported fallback `ascend910b / membase`
3. Record the source note or case path before implementation.
4. If no verified reference operator is present or close enough, use the normal direct-invoke workflow instead.

## Catalog entries

Add one row per verified reference operator when one exists:

| Reference | Platform | Use case | Notes |
|---|---|---|---|
| `TODO` | `ascend950 / regbase` | regbase-first elementwise or norm fusion | scaffold only; no verified entry yet |
| `TODO` | `ascend910b / membase` | membase-compatible fallback case | scaffold only; no verified entry yet |

See also:

- [Fusion selection rules](./fusion-selection.md)
- [Case notes](./case-notes/README.md)
