# AIC Error Note

## Symptom Signature

- The operator aborts with an `AIC error`, invalid access, unsupported operation, or a runtime crash during launch or execution.
- The failure usually appears before any meaningful result tensor can be trusted.

## Common Buckets

- invalid shape, tile, or offset calculation
- unsupported dtype, layout, or op combination
- queue or buffer misuse that leads to an out-of-bounds access
- uninitialized input, output, or workspace path

## Default Localization Order

1. Confirm the exact failing op and the first bad stage.
2. Check launch parameters, tiling, and address or offset math.
3. Isolate the first invalid access or unsupported branch.
4. Use [Observation Note](observation-note.md) when control flow or scalar state needs direct tracing.

## Pre-Dispatch Scout

Before multi-agent dispatch, capture the exact failing runtime message, the first bad stage, and the smallest clue about the failing access or unsupported branch.
Do not release hounds on an `aic_error` theory until you know which crash signature you are actually hunting.
If the crash is tail-shaped, boundary-shaped, or tied to a specific block/tile transition, activate the `addressing-offset overlay`.

## Reclassification Triggers

- If the crash disappears and the run now completes with wrong values, reclassify to `numeric_mismatch` or `mixed`.
- If the run no longer crashes but now stalls before completion, reclassify to `hang_timeout`.
- If the run completes and no signal is written at all, reclassify to `no_output` or `mixed`.

## Typical Attempt Shapes

- Try the smallest launch, tiling, branch-selection, or buffer-ownership patch that can isolate the crash site.
- In `attempt + verify`, keep the edit narrow enough that a clean rerun can show whether the crash moved, vanished, or turned into a different symptom.

## Typical Verify Expectations

- Verify should confirm the exact crash signature and first bad stage.
- If the failure survives unchanged, keep the current hypothesis; if the symptom changes, reclassify before the next attempt.

## When to Use Observation Note

Use it when the crash site is still ambiguous after static review, or when you need to print the branch decision that selects the failing path.
