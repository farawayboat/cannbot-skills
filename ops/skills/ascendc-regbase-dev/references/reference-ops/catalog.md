# Reference Operator Catalog

This catalog is a curated scaffold extracted from the legacy `operator_catalog.json`. It is maintained as a human-reviewed reference list rather than a generated runtime asset.

This catalog may not yet contain any verified reference operators. If no verified entry is available, treat this as a placeholder and stay on the regbase branch with a manual/greenfield regbase design rather than claiming reusable reference coverage.

## Purpose

Reference operators are only used when a direct-invoke task already has a verified match that can be reused. The catalog keeps the selection process local to the skill and avoids drifting into unrelated guidance. If no verified match exists, the branch does not change; only the reuse assumption changes.

Compatibility note:

- `ascend910b / membase` may still appear as an upstream compatibility context.
- Detailed membase implementation guidance does not live in this regbase catalog.
- For membase compatibility checks, use `/ascendc-direct-invoke-template` for the default direct-invoke skeleton path and `/ascendc-api-best-practices` for API constraints.

## How to use

1. Identify a verified source operator only if one is explicitly listed.
2. Confirm the platform matches the routed target branch and target context.
3. Record the source note or case path before implementation.
4. If no verified reference operator is present or close enough, stay in the regbase branch and continue with manual/greenfield regbase design.

## Catalog entries

Add one row per verified reference operator when one exists:

| Reference | Platform | Use case | Notes |
|---|---|---|---|
| `TODO` | `ascend950 / regbase` | regbase-first elementwise or norm fusion | scaffold only; no verified entry yet |

See also:

- [Fusion selection rules](./fusion-selection.md)
- [Case notes](./case-notes/README.md)
